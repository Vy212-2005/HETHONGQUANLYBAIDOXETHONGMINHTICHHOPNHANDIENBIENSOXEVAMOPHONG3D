"""
app/api/routes.py
------------------------------------------------------------------------------
Toàn bộ các điểm cuối REST API (với Swagger UI tự động tại /docs):
- AI LPR:       POST /api/lpr/recognize
- Check-in:     POST /api/checkin  | POST /api/checkin/image (AI tự động vào bãi)
- Check-out:    POST /api/checkout | POST /api/checkout/image (AI tự động ra bãi)
- Slots & 3D:   GET /api/slots, PUT /api/slots/{id}/transform, PUT /api/slots/{id}/status
- Model 3D:     GET /api/3d/model-info, POST /api/3d/upload-model
- Quản trị:     GET /api/stats, GET /api/sessions, GET /api/lpr/logs, POST /api/vehicles
"""

import json
import threading
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional
import cv2
import numpy as np
from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.orm import Session, joinedload

from app.ai.lpr_engine import lpr_engine
from app.ai.slot_detector import analyze_overhead_slots_from_image
from app.ai.vehicle_vision import compare_face_embeddings, compare_vehicle_attributes
from app.config import BASE_DIR, settings
from app.database.connection import get_db
from app.database.models import (
    LPRRecognitionLog,
    ParkingSession,
    ParkingSlot,
    PaymentTransaction,
    User,
    Vehicle,
)
from app.realtime.ws_manager import ws_manager
from app.schemas.parking import (
    CheckInRequest,
    CheckOutRequest,
    DashboardStatsResponse,
    LoginRequest,
    LPRResultSchema,
    RegisterCustomerRequest,
    SessionResponse,
    SimulateDurationRequest,
    Slot3DResponse,
    SlotStatusUpdate,
    SlotTransformUpdate,
    VehicleUpsertRequest,
    WebhookSimulateRequest,
)
from app.services.auth_service import (
    authenticate_user,
    create_access_token,
    get_current_user,
    hash_password,
    require_roles,
    user_to_public_dict,
)
from app.services.customer_demo_service import (
    find_parked_vehicles,
    get_sample_100_vehicles,
)
from app.services.model3d_service import discover_grand_river_model, save_uploaded_model
from app.services.parking_service import (
    ParkingBusinessError,
    _clean_plate_input,
    _session_to_schema,
    calculate_parking_fee,
    get_all_slots_3d,
    get_dashboard_stats,
    preview_checkout_verification,
    process_checkin,
    process_checkout,
)
from app.services.payment_service import (
    build_transfer_content,
    compact_ticket_code,
    create_or_refresh_vietqr_intent,
    get_payment_gateway_config,
    settle_webhook_payment,
    verify_and_parse_momo_webhook,
    verify_and_parse_payos_webhook,
    verify_and_parse_sepay_webhook,
    verify_and_parse_vnpay_webhook,
)

router = APIRouter(prefix="/api", tags=["Smart Parking API"])


# ==============================================================================
# 1. THỐNG KÊ & MÔ HÌNH 3D GRAND_RIVER_CENTER
# ==============================================================================
@router.get("/stats", response_model=DashboardStatsResponse, summary="Lấy chỉ số KPI thời gian thực")
def api_get_stats(db: Session = Depends(get_db)):
    return get_dashboard_stats(db)


@router.get("/3d/model-info", summary="Kiểm tra trạng thái file mô hình 3D GRAND_RIVER_CENTER")
def api_get_model_info():
    return discover_grand_river_model()


@router.post("/3d/upload-model", summary="[OPERATOR] Tải lên file mô hình 3D GRAND_RIVER_CENTER (.glb/.gltf/.obj/.fbx/.stl)")
async def api_upload_model_3d(
    file: UploadFile = File(...),
    _staff: User = Depends(require_roles("OPERATOR")),
):
    content = await file.read()
    try:
        info = save_uploaded_model(file.filename or "GRAND_RIVER_CENTER.glb", content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    await ws_manager.broadcast({"type": "MODEL_3D_UPDATED", "model_info": info})
    return info


# ==============================================================================
# 2. QUẢN LÝ Ô ĐỖ XE & HIỆU CHỈNH TỌA ĐỘ 3D
# ==============================================================================
@router.get("/slots", response_model=List[Slot3DResponse], summary="Danh sách ô đỗ xe kèm tọa độ 3D")
def api_get_slots(db: Session = Depends(get_db)):
    return get_all_slots_3d(db)


@router.put("/slots/{slot_id}/transform", summary="[OPERATOR] Lưu tọa độ (x, y, z, rot_y) của ô đỗ trên mô hình 3D")
async def api_update_slot_transform(
    slot_id: int,
    payload: SlotTransformUpdate,
    db: Session = Depends(get_db),
    _staff: User = Depends(require_roles("OPERATOR")),
):
    slot = db.query(ParkingSlot).filter(ParkingSlot.id == slot_id).first()
    if not slot:
        raise HTTPException(status_code=404, detail="Không tìm thấy ô đỗ xe.")

    slot.pos_x = round(payload.pos_x, 3)
    slot.pos_y = round(payload.pos_y, 3)
    slot.pos_z = round(payload.pos_z, 3)
    slot.rot_y = round(payload.rot_y, 4)
    db.commit()
    db.refresh(slot)

    event = {
        "type": "SLOT_TRANSFORM_UPDATED",
        "slot_id": slot.id,
        "slot_code": slot.slot_code,
        "pos_x": slot.pos_x,
        "pos_y": slot.pos_y,
        "pos_z": slot.pos_z,
        "rot_y": slot.rot_y,
    }
    await ws_manager.broadcast(event)
    return event


@router.put("/slots/{slot_id}/status", summary="[OPERATOR] Đổi trạng thái ô đỗ (bảo trì / đặt trước / trống)")
async def api_update_slot_status(
    slot_id: int,
    payload: SlotStatusUpdate,
    db: Session = Depends(get_db),
    _staff: User = Depends(require_roles("OPERATOR")),
):
    slot = db.query(ParkingSlot).filter(ParkingSlot.id == slot_id).first()
    if not slot:
        raise HTTPException(status_code=404, detail="Không tìm thấy ô đỗ xe.")

    slot.status = payload.status
    db.commit()
    event = {
        "type": "SLOT_STATUS_UPDATED",
        "slot_id": slot.id,
        "slot_code": slot.slot_code,
        "status": slot.status,
    }
    await ws_manager.broadcast(event)
    return event


# ==============================================================================
# 3. AI NHẬN DIỆN BIỂN SỐ (LPR) + TRẠNG THÁI MODEL + DEMO TEST GALLERY + RTSP
# ==============================================================================
TEST_IMAGES_DIR = BASE_DIR / "data" / "datasets" / "vn_lpr_standardized" / "images" / "test"
CLOUD_DEMO_IMAGES_DIR = BASE_DIR / "assets" / "demo_samples"


def _resolve_demo_images_dir() -> Path:
    if TEST_IMAGES_DIR.exists() and any(TEST_IMAGES_DIR.iterdir()):
        return TEST_IMAGES_DIR
    return CLOUD_DEMO_IMAGES_DIR


@router.get("/ai/status", summary="Trạng thái mô hình AI YOLO11s & thiết bị GPU/CPU")
def api_ai_status():
    return lpr_engine.get_status()


@router.get("/demo/sample-images", summary="Danh sách ảnh camera bãi xe thật từ tập Test để Demo nhanh")
def api_list_demo_images(limit: int = 24):
    demo_dir = _resolve_demo_images_dir()
    if not demo_dir.exists():
        return {"available": False, "images": []}
    files = sorted([p.name for p in demo_dir.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png"}])
    # Chọn đại diện cả ảnh ô tô (1 dòng) và xe máy (2 dòng)
    cars = [f for f in files if "Car" in f][: limit // 2]
    bikes = [f for f in files if "xemay" in f.lower()][: limit // 2]
    chosen = cars + bikes
    if len(chosen) < limit:
        chosen.extend([f for f in files if f not in chosen][: limit - len(chosen)])
    return {
        "available": True,
        "total_test_images": len(files),
        "images": [
            {
                "filename": name,
                "url": f"/api/demo/sample-image/{name}",
                "vehicle_hint": "MOTORBIKE" if "xemay" in name.lower() else "CAR",
            }
            for name in chosen
        ],
    }


@router.get("/demo/sample-image/{filename}", include_in_schema=False)
def api_get_demo_image(filename: str):
    safe_name = Path(filename).name
    target = _resolve_demo_images_dir() / safe_name
    if not target.exists():
        raise HTTPException(status_code=404, detail="Không tìm thấy ảnh mẫu.")
    return FileResponse(str(target))


@router.post("/demo/recognize-sample", response_model=LPRResultSchema, summary="Chạy AI LPR trực tiếp trên 1 ảnh mẫu từ tập Test")
def api_recognize_demo_sample(filename: str = Form(...)):
    safe_name = Path(filename).name
    target = _resolve_demo_images_dir() / safe_name
    if not target.exists():
        raise HTTPException(status_code=404, detail="Không tìm thấy ảnh mẫu.")
    return lpr_engine.recognize_bytes(target.read_bytes(), prefix="demo")


class _BackendCameraHolder:
    """Giữ kết nối OpenCV Webcam/RTSP dùng chung cho luồng xem trực tiếp MJPEG & chụp ảnh AI."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cap: Optional[cv2.VideoCapture] = None
        self._source: Optional[str] = None
        self._last_frame = None
        self._active = False

    def open(self, source: str = "0") -> bool:
        with self._lock:
            if self._cap is not None and self._cap.isOpened() and self._source == source:
                self._active = True
                return True
            self._release_unlocked()
            src: int | str = int(source) if source.isdigit() else source.strip()
            # Trên Windows dùng CAP_DSHOW giúp mở Webcam laptop nhanh và ổn định hơn
            cap = cv2.VideoCapture(src, cv2.CAP_DSHOW) if isinstance(src, int) else cv2.VideoCapture(src)
            if not cap.isOpened():
                cap = cv2.VideoCapture(src)
            if not cap.isOpened():
                return False
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
            self._cap = cap
            self._source = source
            self._active = True
            return True

    def read_jpeg(self) -> Optional[bytes]:
        with self._lock:
            if not self._active or self._cap is None or not self._cap.isOpened():
                return None
            ok, frame = self._cap.read()
            if not ok or frame is None:
                return None
            self._last_frame = frame.copy()
        ok_enc, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 82])
        return buf.tobytes() if ok_enc else None

    def get_snapshot_bytes(self, source: str = "0") -> Optional[bytes]:
        with self._lock:
            if self._active and self._last_frame is not None and self._source == source:
                ok_enc, buf = cv2.imencode(".jpg", self._last_frame, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
                if ok_enc:
                    return buf.tobytes()
        if not self.open(source):
            return None
        return self.read_jpeg()

    def stop(self) -> None:
        with self._lock:
            self._release_unlocked()

    def _release_unlocked(self) -> None:
        self._active = False
        self._last_frame = None
        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:
                pass
            self._cap = None
        self._source = None


_backend_cam = _BackendCameraHolder()


@router.get("/camera/stream", summary="Phát luồng video MJPEG trực tiếp từ Webcam/RTSP qua OpenCV (không cần quyền trình duyệt)")
def api_camera_stream(source: str = "0"):
    if not _backend_cam.open(source):
        raise HTTPException(
            status_code=400,
            detail=f"Không mở được Camera '{source}' qua OpenCV. Hãy kiểm tra laptop có Webcam hoặc không bị ứng dụng khác (Zoom/Teams) chiếm dụng.",
        )

    def _gen() -> Generator[bytes, None, None]:
        while _backend_cam._active:
            jpg = _backend_cam.read_jpeg()
            if jpg is None:
                time.sleep(0.05)
                continue
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
            time.sleep(0.04)

    return StreamingResponse(_gen(), media_type="multipart/x-mixed-replace; boundary=frame")


@router.post("/camera/stop", summary="Tắt luồng OpenCV Webcam trên Backend")
def api_camera_stop():
    _backend_cam.stop()
    return {"stopped": True}


@router.post("/camera/rtsp-recognize", response_model=LPRResultSchema, summary="Chụp 1 khung hình từ nguồn Camera RTSP/USB và chạy AI LPR")
def api_rtsp_recognize(source: str = Form(default="0")):
    img_bytes = _backend_cam.get_snapshot_bytes(source)
    if img_bytes is None:
        raise HTTPException(
            status_code=400,
            detail=f"Không thể mở nguồn camera '{source}'. Hãy kiểm tra Webcam laptop hoặc đường dẫn RTSP.",
        )
    return lpr_engine.recognize_bytes(img_bytes, prefix="cam")


@router.post("/lpr/recognize", response_model=LPRResultSchema, summary="Nhận diện biển số từ ảnh tải lên")
async def api_lpr_recognize(file: UploadFile = File(...)):
    image_bytes = await file.read()
    try:
        return lpr_engine.recognize_bytes(image_bytes, prefix="preview")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# ==============================================================================
# 4. CHECK-IN & CHECK-OUT (THỦ CÔNG HOẶC TỰ ĐỘNG QUA ẢNH CAMERA AI)
# ==============================================================================
@router.post("/checkin", summary="[OPERATOR] Check-in xe vào bãi (tạo phiên, gán ô, đồng bộ 3D)")
async def api_checkin(
    payload: CheckInRequest,
    db: Session = Depends(get_db),
    _staff: User = Depends(require_roles("OPERATOR")),
):
    try:
        session_data, ws_event = process_checkin(db, payload)
    except ParkingBusinessError as err:
        raise HTTPException(status_code=err.status_code, detail={"code": err.error_code, "message": err.message})

    await ws_manager.broadcast(ws_event)
    return {"session": session_data, "event": ws_event}


@router.post("/checkin/image", summary="[OPERATOR] Check-in tự động từ ảnh camera (AI đọc biển -> DB -> 3D)")
async def api_checkin_from_image(
    file: UploadFile = File(...),
    vehicle_type: str = Form(default="CAR"),
    camera_code: str = Form(default="CAM-A-IN"),
    fallback_plate: Optional[str] = Form(default=None),
    db: Session = Depends(get_db),
    _staff: User = Depends(require_roles("OPERATOR")),
):
    image_bytes = await file.read()
    try:
        lpr_res = lpr_engine.recognize_bytes(image_bytes, prefix="in")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    plate_to_use = lpr_res.plate_number or (fallback_plate.strip() if fallback_plate else "")
    if not plate_to_use:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "LPR_UNREADABLE",
                "message": "AI không đọc được ký tự biển số rõ ràng từ ảnh này. Vui lòng chụp rõ hơn hoặc nhập biển số dự phòng.",
                "lpr": lpr_res.model_dump(),
            },
        )

    req = CheckInRequest(
        plate_number=plate_to_use,
        vehicle_type=vehicle_type,
        camera_code=camera_code,
        confidence=lpr_res.confidence if lpr_res.plate_number else 0.5,
        raw_ocr_text=lpr_res.raw_text,
        inference_ms=lpr_res.inference_ms,
        entry_image_path=lpr_res.annotated_image_url,
        engine_used=lpr_res.engine_used,
        vehicle_color=lpr_res.vehicle_color,
        vehicle_color_name=lpr_res.vehicle_color_name,
        vehicle_body_style=lpr_res.vehicle_body_style,
        vehicle_brand=lpr_res.vehicle_brand,
        entry_face_image_path=lpr_res.face_image_url,
        entry_face_embedding_json=lpr_res.face_embedding_json,
    )
    try:
        session_data, ws_event = process_checkin(db, req)
    except ParkingBusinessError as err:
        raise HTTPException(status_code=err.status_code, detail={"code": err.error_code, "message": err.message, "lpr": lpr_res.model_dump()})

    await ws_manager.broadcast(ws_event)
    return {"lpr": lpr_res, "session": session_data, "event": ws_event}


@router.post("/checkout/verify", summary="[OPERATOR] Bước 1 Cổng ra: Kiểm tra tính hợp lệ, đối chiếu vé, tính phí & sinh mã VietQR NAPAS động")
def api_checkout_verify(
    payload: CheckOutRequest,
    db: Session = Depends(get_db),
    _staff: User = Depends(require_roles("OPERATOR")),
):
    try:
        preview = preview_checkout_verification(
            db,
            plate_number=payload.plate_number,
            ticket_code=payload.ticket_code,
        )
    except ParkingBusinessError as err:
        raise HTTPException(status_code=err.status_code, detail={"code": err.error_code, "message": err.message})

    session_obj = (
        db.query(ParkingSession)
        .filter(ParkingSession.id == preview["session_id"])
        .first()
    )
    if session_obj:
        preview["vietqr"] = create_or_refresh_vietqr_intent(
            db=db,
            session_obj=session_obj,
            fee_amount=int(preview["fee_amount"]),
            payment_method=payload.payment_method or preview["recommended_payment_method"],
        )
    return preview


@router.post("/checkout", summary="[OPERATOR] Bước 2 Cổng ra: Xác nhận hợp lệ, thanh toán, đối chiếu biển số & mở Barrier")
async def api_checkout(
    payload: CheckOutRequest,
    db: Session = Depends(get_db),
    _staff: User = Depends(require_roles("OPERATOR")),
):
    try:
        session_data, ws_event = process_checkout(db, payload)
    except ParkingBusinessError as err:
        # Nếu phát hiện sai lệch biển số hoặc gian lận biển giả (sai loại xe/màu sơn) -> phát cảnh báo khóa Barrier trên 3D!
        if err.error_code in ("PLATE_MISMATCH", "VEHICLE_FRAUD_MISMATCH"):
            await ws_manager.broadcast({
                "type": "EXIT_SECURITY_ALERT",
                "camera_code": payload.camera_code,
                "ticket_code": payload.ticket_code,
                "plate_out": payload.plate_number,
                "error_code": err.error_code,
                "message": err.message,
                "data_flow_trace": [
                    f"CẢNH BÁO AN NINH CỔNG RA ({payload.camera_code}): {err.error_code}!",
                    err.message,
                    "Lệnh bảo vệ: KHÓA CỨNG BARRIER CỔNG RA — Giữ xe lại chờ nhân viên kiểm tra.",
                ],
            })
        raise HTTPException(status_code=err.status_code, detail={"code": err.error_code, "message": err.message})

    await ws_manager.broadcast(ws_event)
    return {"session": session_data, "event": ws_event}


@router.post("/checkout/verify-image", summary="[OPERATOR] Quét ảnh cổng ra: Đối chiếu kép Biển số + Loại/Màu/Kiểu xe + Khớp khuôn mặt tài xế")
async def api_checkout_verify_image(
    file: UploadFile = File(...),
    ticket_code: str = Form(...),
    db: Session = Depends(get_db),
    _staff: User = Depends(require_roles("OPERATOR")),
):
    sess = (
        db.query(ParkingSession)
        .options(joinedload(ParkingSession.vehicle), joinedload(ParkingSession.slot).joinedload(ParkingSlot.zone))
        .filter(ParkingSession.ticket_code == ticket_code.strip(), ParkingSession.status == "ACTIVE")
        .first()
    )
    if not sess:
        raise HTTPException(status_code=404, detail="Không tìm thấy phiên gửi xe ACTIVE khớp mã vé.")

    image_bytes = await file.read()
    try:
        exit_lpr = lpr_engine.recognize_bytes(image_bytes, prefix="exit_verify")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    plate_out = exit_lpr.plate_number or ""
    plate_match = (not plate_out) or (plate_out.upper() == sess.plate_snapshot_in.upper())

    attr_comp = compare_vehicle_attributes(
        entry_type=sess.vehicle.vehicle_type,
        entry_color_name=sess.vehicle_color_name_in,
        entry_body_style=sess.vehicle_body_style_in,
        exit_type=exit_lpr.detected_vehicle_type,
        exit_color_name=exit_lpr.vehicle_color_name,
        exit_body_style=exit_lpr.vehicle_body_style,
    )

    face_match: Dict[str, Any] = {"available": False, "similarity": None, "percent": None, "verdict": "UNAVAILABLE"}
    if sess.entry_face_embedding_json and exit_lpr.face_embedding_json:
        try:
            face_match = compare_face_embeddings(
                json.loads(sess.entry_face_embedding_json),
                json.loads(exit_lpr.face_embedding_json),
            )
        except Exception:
            pass

    return {
        "ticket_code": sess.ticket_code,
        "plate_in": sess.plate_snapshot_in,
        "plate_out_detected": plate_out,
        "plate_match": plate_match,
        "exit_lpr": exit_lpr.model_dump(),
        "attribute_comparison": attr_comp,
        "face_match": face_match,
        "entry_attributes": {
            "vehicle_type": sess.vehicle.vehicle_type,
            "color_hex": sess.vehicle_color_in,
            "color_name": sess.vehicle_color_name_in,
            "body_style": sess.vehicle_body_style_in,
            "brand": sess.vehicle_brand_in,
            "face_image_url": sess.entry_face_image_path,
        },
    }


@router.post("/checkout/image", summary="[OPERATOR] Check-out tự động từ ảnh camera cổng ra")
async def api_checkout_from_image(
    file: UploadFile = File(...),
    camera_code: str = Form(default="CAM-A-OUT"),
    payment_method: str = Form(default="VIETQR"),
    fallback_plate: Optional[str] = Form(default=None),
    db: Session = Depends(get_db),
    _staff: User = Depends(require_roles("OPERATOR")),
):
    image_bytes = await file.read()
    try:
        lpr_res = lpr_engine.recognize_bytes(image_bytes, prefix="out")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    plate_to_use = lpr_res.plate_number or (fallback_plate.strip() if fallback_plate else "")
    if not plate_to_use:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "LPR_UNREADABLE",
                "message": "AI không đọc được biển số ở cổng ra. Vui lòng nhập biển số dự phòng.",
                "lpr": lpr_res.model_dump(),
            },
        )

    req = CheckOutRequest(
        plate_number=plate_to_use,
        camera_code=camera_code,
        payment_method=payment_method,
        confidence=lpr_res.confidence if lpr_res.plate_number else 0.5,
        raw_ocr_text=lpr_res.raw_text,
        inference_ms=lpr_res.inference_ms,
        exit_image_path=lpr_res.annotated_image_url,
        engine_used=lpr_res.engine_used,
        exit_vehicle_type=lpr_res.detected_vehicle_type,
        exit_color_name=lpr_res.vehicle_color_name,
        exit_body_style=lpr_res.vehicle_body_style,
        exit_face_image_path=lpr_res.face_image_url,
        exit_face_embedding_json=lpr_res.face_embedding_json,
    )
    try:
        session_data, ws_event = process_checkout(db, req)
    except ParkingBusinessError as err:
        raise HTTPException(status_code=err.status_code, detail={"code": err.error_code, "message": err.message, "lpr": lpr_res.model_dump()})

    await ws_manager.broadcast(ws_event)
    return {"lpr": lpr_res, "session": session_data, "event": ws_event}


# ==============================================================================
# 5. TRA CỨU PHIÊN GỬI XE, NHẬT KÝ AI & QUẢN LÝ PHƯƠNG TIỆN
# ==============================================================================
@router.get("/sessions", response_model=List[SessionResponse], summary="Danh sách lượt gửi xe gần nhất")
def api_list_sessions(status: Optional[str] = None, limit: int = 30, db: Session = Depends(get_db)):
    q = db.query(ParkingSession).options(
        joinedload(ParkingSession.vehicle),
        joinedload(ParkingSession.slot).joinedload(ParkingSlot.zone),
    )
    if status:
        q = q.filter(ParkingSession.status == status.upper())
    sessions = q.order_by(ParkingSession.entry_time.desc()).limit(limit).all()
    return [_session_to_schema(s) for s in sessions]


@router.get("/lpr/logs", summary="[OPERATOR] Nhật ký nhận diện AI thô (Audit & Re-training)")
def api_list_lpr_logs(
    limit: int = 25,
    db: Session = Depends(get_db),
    _staff: User = Depends(require_roles("OPERATOR")),
):
    logs = db.query(LPRRecognitionLog).order_by(LPRRecognitionLog.created_at.desc()).limit(limit).all()
    return [
        {
            "id": item.id,
            "raw_ocr_text": item.raw_ocr_text,
            "normalized_plate": item.normalized_plate,
            "confidence": item.confidence,
            "inference_ms": item.inference_ms,
            "engine_used": item.engine_used,
            "image_path": item.image_path,
            "created_at": item.created_at.isoformat(),
        }
        for item in logs
    ]


@router.post("/vehicles", summary="[OPERATOR] Đăng ký / Cập nhật xe vé tháng, VIP hoặc Blacklist")
def api_upsert_vehicle(
    payload: VehicleUpsertRequest,
    db: Session = Depends(get_db),
    _staff: User = Depends(require_roles("OPERATOR")),
):
    plate = _clean_plate_input(payload.plate_number)
    vehicle = db.query(Vehicle).filter(Vehicle.plate_number == plate).first()
    if vehicle:
        vehicle.vehicle_type = payload.vehicle_type
        vehicle.owner_name = payload.owner_name
        vehicle.owner_phone = payload.owner_phone
        vehicle.membership_type = payload.membership_type
    else:
        vehicle = Vehicle(
            plate_number=plate,
            vehicle_type=payload.vehicle_type,
            owner_name=payload.owner_name,
            owner_phone=payload.owner_phone,
            membership_type=payload.membership_type,
        )
        db.add(vehicle)
    db.commit()
    db.refresh(vehicle)
    return {
        "id": vehicle.id,
        "plate_number": vehicle.plate_number,
        "vehicle_type": vehicle.vehicle_type,
        "membership_type": vehicle.membership_type,
        "owner_name": vehicle.owner_name,
    }


# ==============================================================================
# 6. PHÂN TÍCH BẢN ĐỒ NHIỆT 3D (HEATMAP) & TUA LẠI LỊCH SỬ (TIME-LAPSE PLAYBACK)
# ==============================================================================
@router.get("/analytics/heatmap", summary="Dữ liệu cường độ nhiệt (tần suất & thời lượng đỗ) cho 3D Heatmap")
def api_parking_heatmap(db: Session = Depends(get_db)):
    slots = db.query(ParkingSlot).options(joinedload(ParkingSlot.zone)).all()
    sessions = db.query(ParkingSession).all()

    counts = {}
    durations = {}
    now = datetime.now()
    for s in sessions:
        counts[s.slot_id] = counts.get(s.slot_id, 0) + 1
        mins = s.duration_minutes if s.duration_minutes else max(5, int((now - s.entry_time).total_seconds() // 60))
        durations[s.slot_id] = durations.get(s.slot_id, 0) + mins

    max_count = max(counts.values()) if counts else 1
    result = []
    for slot in slots:
        c = counts.get(slot.id, 0)
        d = durations.get(slot.id, 0)
        # Nếu DB mới chưa có nhiều phiên lịch sử, tạo phân bố nhiệt thực tế theo mức độ gần sảnh TTTM + trạng thái đang đỗ
        if c > 0:
            heat = min(1.0, 0.35 + 0.65 * (c / max_count) + (0.2 if slot.status == "OCCUPIED" else 0.0))
        else:
            dist_center = ((slot.pos_x ** 2) + (slot.pos_z ** 2)) ** 0.5
            proximity = max(0.08, min(0.72, 1.0 - dist_center / 135.0))
            heat = 0.92 if slot.status == "OCCUPIED" else round(proximity * (1.15 if slot.is_ev_charger else 0.85), 3)
        result.append({
            "slot_id": slot.id,
            "slot_code": slot.slot_code,
            "zone_code": slot.zone.code,
            "pos_x": slot.pos_x,
            "pos_y": slot.pos_y,
            "pos_z": slot.pos_z,
            "sessions_count": c,
            "total_minutes": d,
            "heat": round(min(1.0, heat), 3),
        })
    return {"slots": result}


@router.get("/sessions/timeline", summary="Dòng thời gian ra/vào trong ngày để tua lại Time-lapse trên mô hình 3D")
def api_sessions_timeline(db: Session = Depends(get_db)):
    sessions = (
        db.query(ParkingSession)
        .options(joinedload(ParkingSession.slot).joinedload(ParkingSlot.zone), joinedload(ParkingSession.vehicle))
        .order_by(ParkingSession.entry_time.asc())
        .all()
    )
    events = []
    for s in sessions:
        entry_min = s.entry_time.hour * 60 + s.entry_time.minute
        exit_min = (s.exit_time.hour * 60 + s.exit_time.minute) if s.exit_time else 1439
        events.append({
            "slot_id": s.slot_id,
            "slot_code": s.slot.slot_code,
            "zone_code": s.slot.zone.code,
            "plate": s.plate_snapshot_in,
            "vehicle_type": s.vehicle.vehicle_type,
            "entry_minute": entry_min,
            "exit_minute": max(entry_min + 10, exit_min),
            "is_real": True,
        })

    # Nếu chưa đủ dữ liệu trong ngày (< 6 phiên), bổ sung mẫu lịch sử trực quan từ 07:00 -> 22:00 để demo Time-lapse ngay!
    if len(events) < 6:
        sample_slots = (
            db.query(ParkingSlot)
            .options(joinedload(ParkingSlot.zone))
            .order_by(ParkingSlot.id.asc())
            .all()
        )
        by_zone = {}
        for sl in sample_slots:
            by_zone.setdefault(sl.zone.code, []).append(sl)

        demo_schedule = [
            ("EV-VIP", 0, "30A-888.88", "CAR", 480, 720),
            ("EV-VIP", 1, "51G-999.99", "CAR", 540, 960),
            ("CAR-1", 0, "30E-245.67", "CAR", 450, 690),
            ("CAR-1", 1, "30F-378.91", "CAR", 510, 840),
            ("CAR-1", 2, "51F-204.58", "CAR", 600, 1020),
            ("CAR-1", 3, "43A-318.92", "CAR", 720, 1140),
            ("CAR-2", 0, "51H-482.16", "CAR", 495, 780),
            ("CAR-2", 1, "60A-429.15", "CAR", 630, 990),
            ("CAR-2", 2, "65A-819.04", "CAR", 780, 1200),
            ("ZONE-A", 0, "29B1-124.56", "MOTORBIKE", 460, 700),
            ("ZONE-A", 1, "29C1-238.90", "MOTORBIKE", 550, 880),
            ("ZONE-B", 0, "59P1-215.43", "MOTORBIKE", 500, 810),
            ("ZONE-B", 1, "59T1-462.05", "MOTORBIKE", 660, 1080),
            ("ZONE-C", 0, "43D1-308.72", "MOTORBIKE", 485, 760),
            ("ZONE-C", 1, "60B1-419.65", "MOTORBIKE", 710, 1110),
            ("ZONE-D", 0, "79N1-523.18", "MOTORBIKE", 530, 900),
            ("ZONE-D", 1, "65B1-864.50", "MOTORBIKE", 750, 1260),
        ]
        for zc, idx, plate, vtype, em, xm in demo_schedule:
            zlist = by_zone.get(zc, [])
            if idx < len(zlist):
                sl = zlist[idx]
                events.append({
                    "slot_id": sl.id,
                    "slot_code": sl.slot_code,
                    "zone_code": zc,
                    "plate": plate,
                    "vehicle_type": vtype,
                    "entry_minute": em,
                    "exit_minute": xm,
                    "is_real": False,
                })

    return {"events": events}


# ==============================================================================
# 7. THANH TOÁN VIETQR ĐỘNG CHUẨN NAPAS 247 & WEBHOOK THẬT (SEPAY/PAYOS/VNPAY/MOMO)
# ==============================================================================
@router.get("/payments/config", summary="Thông tin tài khoản ngân hàng VietQR & danh sách Webhook Endpoint")
def api_payment_config():
    return get_payment_gateway_config()


@router.get("/payments/status/{ticket_code}", summary="Tra cứu trạng thái thanh toán theo mã vé")
def api_payment_status(ticket_code: str, db: Session = Depends(get_db)):
    sess = (
        db.query(ParkingSession)
        .options(joinedload(ParkingSession.payments))
        .filter(ParkingSession.ticket_code == ticket_code.strip())
        .first()
    )
    if not sess:
        raise HTTPException(status_code=404, detail="Không tìm thấy mã vé.")
    latest_pay = sess.payments[-1] if sess.payments else None
    return {
        "ticket_code": sess.ticket_code,
        "session_status": sess.status,
        "fee_amount": sess.fee_amount,
        "payment_status": latest_pay.payment_status if latest_pay else ("FREE" if sess.fee_amount == 0 else "PENDING"),
        "payment_method": latest_pay.payment_method if latest_pay else None,
        "transaction_ref": latest_pay.transaction_ref if latest_pay else None,
        "paid_at": latest_pay.paid_at.isoformat() if latest_pay and latest_pay.paid_at else None,
    }


@router.post("/payments/demo-duration", summary="Demo: Giả lập xe đã gửi N giờ để tính phí & sinh VietQR động")
def api_demo_simulate_duration(payload: SimulateDurationRequest, db: Session = Depends(get_db)):
    sess = (
        db.query(ParkingSession)
        .options(joinedload(ParkingSession.vehicle), joinedload(ParkingSession.slot).joinedload(ParkingSlot.zone))
        .filter(ParkingSession.ticket_code == payload.ticket_code.strip(), ParkingSession.status == "ACTIVE")
        .first()
    )
    if not sess:
        raise HTTPException(status_code=404, detail="Không tìm thấy phiên gửi xe ACTIVE khớp mã vé.")
    sess.entry_time = datetime.now() - timedelta(hours=payload.hours)
    db.commit()
    db.refresh(sess)

    preview = preview_checkout_verification(db, ticket_code=sess.ticket_code)
    preview["vietqr"] = create_or_refresh_vietqr_intent(
        db=db,
        session_obj=sess,
        fee_amount=int(preview["fee_amount"]),
        payment_method="VIETQR",
    )
    return preview


async def _dispatch_settled_webhook(
    db: Session,
    parsed: Dict[str, Any],
    camera_code: Optional[str] = None,
) -> Dict[str, Any]:
    session_data, ws_event = settle_webhook_payment(
        db=db,
        provider=parsed["provider"],
        paid_amount=parsed["paid_amount"],
        external_ref=parsed["external_ref"],
        ticket_code=parsed.get("ticket_code"),
        transfer_content=parsed.get("transfer_content"),
        camera_code=camera_code,
    )
    await ws_manager.broadcast(ws_event)
    return {
        "success": True,
        "provider": parsed["provider"],
        "message": f"Đã xác nhận thanh toán qua {parsed['provider']} & lập tức mở Barrier cổng ra!",
        "session": session_data,
        "event": ws_event,
    }


@router.post("/payments/webhook/sepay", summary="Webhook SePay thật (Biến động số dư ngân hàng -> Tự mở Barrier)")
async def api_webhook_sepay(
    payload: Dict[str, Any],
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    try:
        parsed = verify_and_parse_sepay_webhook(payload, authorization_header=authorization)
        return await _dispatch_settled_webhook(db, parsed, camera_code=payload.get("camera_code"))
    except ParkingBusinessError as err:
        raise HTTPException(status_code=err.status_code, detail={"code": err.error_code, "message": err.message})


@router.post("/payments/webhook/payos", summary="Webhook PayOS thật (VietQR tự động -> Tự mở Barrier)")
async def api_webhook_payos(payload: Dict[str, Any], db: Session = Depends(get_db)):
    try:
        parsed = verify_and_parse_payos_webhook(payload)
        return await _dispatch_settled_webhook(db, parsed, camera_code=payload.get("camera_code"))
    except ParkingBusinessError as err:
        raise HTTPException(status_code=err.status_code, detail={"code": err.error_code, "message": err.message})


@router.api_route("/payments/webhook/vnpay", methods=["GET", "POST"], summary="Webhook / IPN VNPay thật (Tự mở Barrier)")
async def api_webhook_vnpay(request: Request, db: Session = Depends(get_db)):
    params: Dict[str, Any] = dict(request.query_params)
    if request.method == "POST":
        try:
            body = await request.json()
            if isinstance(body, dict):
                params.update(body)
        except Exception:
            pass
    try:
        parsed = verify_and_parse_vnpay_webhook(params)
        res = await _dispatch_settled_webhook(db, parsed, camera_code=params.get("camera_code"))
        res["RspCode"] = "00"
        res["Message"] = "Confirm Success"
        return res
    except ParkingBusinessError as err:
        raise HTTPException(status_code=err.status_code, detail={"code": err.error_code, "message": err.message})


@router.post("/payments/webhook/momo", summary="Webhook / IPN Ví điện tử MoMo thật (Tự mở Barrier)")
async def api_webhook_momo(payload: Dict[str, Any], db: Session = Depends(get_db)):
    try:
        parsed = verify_and_parse_momo_webhook(payload)
        return await _dispatch_settled_webhook(db, parsed, camera_code=payload.get("camera_code"))
    except ParkingBusinessError as err:
        raise HTTPException(status_code=err.status_code, detail={"code": err.error_code, "message": err.message})


@router.post("/payments/webhook/simulate", summary="Demo/Sandbox: Giả lập tín hiệu Webhook thật từ SePay / PayOS / VNPay / MoMo")
async def api_webhook_simulate(payload: WebhookSimulateRequest, db: Session = Depends(get_db)):
    sess = (
        db.query(ParkingSession)
        .options(joinedload(ParkingSession.vehicle), joinedload(ParkingSession.slot).joinedload(ParkingSlot.zone))
        .filter(ParkingSession.ticket_code == payload.ticket_code.strip(), ParkingSession.status == "ACTIVE")
        .first()
    )
    if not sess:
        raise HTTPException(status_code=404, detail={"code": "SESSION_NOT_FOUND", "message": "Không tìm thấy phiên xe ACTIVE để xác nhận thanh toán."})

    _, expected_fee = calculate_parking_fee(
        db=db,
        vehicle_type=sess.vehicle.vehicle_type,
        membership_type=sess.vehicle.membership_type,
        entry_time=sess.entry_time,
        exit_time=datetime.now(),
    )
    pay_amt = int(payload.amount if payload.amount is not None else expected_fee)
    transfer_content = build_transfer_content(sess.ticket_code, sess.plate_snapshot_in)
    ref_code = f"FT{datetime.now().strftime('%y%m%d%H%M%S')}{uuid.uuid4().hex[:4].upper()}"

    try:
        if payload.provider == "SEPAY":
            parsed = {
                "provider": "SEPAY",
                "paid_amount": pay_amt,
                "transfer_content": f"MBVCB.{ref_code}.{transfer_content}",
                "ticket_code": sess.ticket_code,
                "external_ref": ref_code,
            }
        elif payload.provider == "PAYOS":
            parsed = {
                "provider": "PAYOS",
                "paid_amount": pay_amt,
                "transfer_content": transfer_content,
                "ticket_code": sess.ticket_code,
                "external_ref": f"POS{ref_code}",
            }
        elif payload.provider == "VNPAY":
            parsed = {
                "provider": "VNPAY",
                "paid_amount": pay_amt,
                "transfer_content": f"{compact_ticket_code(sess.ticket_code)} THANH TOAN GUI XE",
                "ticket_code": sess.ticket_code,
                "external_ref": f"VNP{ref_code}",
            }
        else:
            parsed = {
                "provider": "MOMO",
                "paid_amount": pay_amt,
                "transfer_content": f"{sess.ticket_code} {sess.plate_snapshot_in}",
                "ticket_code": sess.ticket_code,
                "external_ref": f"MM{ref_code}",
            }
        return await _dispatch_settled_webhook(db, parsed, camera_code=payload.camera_code)
    except ParkingBusinessError as err:
        raise HTTPException(status_code=err.status_code, detail={"code": err.error_code, "message": err.message})


# ==============================================================================
# 8. CAMERA TRÊN TRẦN TỰ PHÁT HIỆN TRẠNG THÁI TỪNG Ô ĐỖ (SLOT OCCUPANCY AI)
# ==============================================================================
@router.post("/ai/slots/scan", summary="[OPERATOR] Camera trần AI: Phân loại ROI EMPTY/OCCUPIED & tự đồng bộ DB + 3D")
async def api_scan_overhead_slots(
    file: UploadFile = File(...),
    slot_rois_json: str = Form(default="{}"),
    zone_code: str = Form(default="ALL"),
    auto_sync: bool = Form(default=True),
    use_yolo: bool = Form(default=True),
    db: Session = Depends(get_db),
    _staff: User = Depends(require_roles("OPERATOR")),
):
    image_bytes = await file.read()
    np_arr = np.frombuffer(image_bytes, dtype=np.uint8)
    image_bgr = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
    if image_bgr is None:
        raise HTTPException(status_code=400, detail="Không thể giải mã khung hình Camera trên trần.")

    try:
        raw_rois = json.loads(slot_rois_json or "{}")
    except Exception:
        raise HTTPException(status_code=400, detail="Định dạng slot_rois_json không hợp lệ.")

    # Nếu tải ảnh bãi xe thật chưa gắn tọa độ ROI -> tự sinh lưới ROI 4x3 chuẩn trên khung ảnh để minh họa phân loại AI
    h, w = image_bgr.shape[:2]
    slot_rois: Dict[str, List[tuple]] = {}
    if isinstance(raw_rois, dict) and raw_rois:
        for code, pts in raw_rois.items():
            if isinstance(pts, list) and len(pts) >= 3:
                slot_rois[str(code)] = [(int(p[0]), int(p[1])) for p in pts]
    else:
        rows, cols = 3, 4
        margin_x, margin_y = int(w * 0.08), int(h * 0.14)
        cell_w = max(20, (w - 2 * margin_x) // cols)
        cell_h = max(20, (h - 2 * margin_y) // rows)
        idx = 1
        for r in range(rows):
            for c in range(cols):
                x1 = margin_x + c * cell_w + 6
                y1 = margin_y + r * cell_h + 6
                x2 = margin_x + (c + 1) * cell_w - 6
                y2 = margin_y + (r + 1) * cell_h - 6
                slot_rois[f"ROI-{idx:02d}"] = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
                idx += 1

    # Lấy trạng thái hiện tại trong DB cho các ô được quét
    slot_rows = db.query(ParkingSlot).filter(ParkingSlot.slot_code.in_(list(slot_rois.keys()))).all()
    slot_by_code = {s.slot_code: s for s in slot_rows}
    db_status_map = {code: s.status for code, s in slot_by_code.items()}

    report = analyze_overhead_slots_from_image(
        image_bgr=image_bgr,
        slot_rois=slot_rois,
        db_status_map=db_status_map,
        use_yolo=use_yolo,
        save_annotated=True,
        zone_label=zone_code,
    )

    synced_changes = []
    if auto_sync and slot_by_code:
        now = datetime.now()
        for item in report["slots"]:
            code = item["slot_code"]
            slot_obj = slot_by_code.get(code)
            if not slot_obj or slot_obj.status not in ("AVAILABLE", "OCCUPIED"):
                continue
            if slot_obj.status != item["ai_status"]:
                old_status = slot_obj.status
                slot_obj.status = item["ai_status"]
                slot_obj.updated_at = now
                synced_changes.append({
                    "slot_id": slot_obj.id,
                    "slot_code": code,
                    "old_status": old_status,
                    "new_status": item["ai_status"],
                })
        if synced_changes:
            db.commit()
            await ws_manager.broadcast({
                "type": "SLOTS_AI_SYNCED",
                "zone_code": zone_code,
                "changed_count": len(synced_changes),
                "changes": synced_changes,
                "annotated_image_url": report["annotated_image_url"],
                "data_flow_trace": [
                    f"Ceiling CCTV AI ({zone_code}): Quét {report['total_scanned']} ô ROI trong {report['inference_ms']}ms",
                    f"Phát hiện: {report['occupied_count']} ô CÓ XE · {report['available_count']} ô TRỐNG",
                    f"Tự động đồng bộ {len(synced_changes)} ô sai lệch -> Database & Bản đồ 3D!",
                ],
            })

    report["auto_sync"] = auto_sync
    report["synced_changes"] = synced_changes
    return report


# ==============================================================================
# 9. ỨNG DỤNG KHÁCH GỬI XE (FIND MY CAR) & BỘ CÔNG CỤ DEMO GIỜ CAO ĐIỂM (100 XE)
# ==============================================================================
@router.get("/public/find-my-car", summary="Khách gửi xe tra cứu vị trí xe (theo biển số / 4-5 số cuối) & tuyến đi bộ ngắn nhất")
def api_find_my_car(q: str = "", entrance: str = "AUTO", db: Session = Depends(get_db)):
    return find_parked_vehicles(db=db, query_text=q, entrance=entrance)


@router.get("/demo/sample-plates", summary="Danh sách 100 biển số xe mẫu Việt Nam (Ô tô, Xe máy, Xe máy điện) cho Stress-Test Giờ cao điểm")
def api_demo_sample_plates(limit: int = 100):
    items = get_sample_100_vehicles(limit=limit)
    return {"total": len(items), "vehicles": items}


@router.post("/demo/clear-active", summary="[OPERATOR] Dọn nhanh toàn bộ xe đang gửi (dùng sau khi chạy Demo Giờ cao điểm)")
async def api_demo_clear_active(
    db: Session = Depends(get_db),
    _staff: User = Depends(require_roles("OPERATOR")),
):
    now = datetime.now()
    active_sessions = db.query(ParkingSession).filter(ParkingSession.status == "ACTIVE").all()
    for s in active_sessions:
        s.status = "CANCELLED"
        s.exit_time = now
    occupied_slots = db.query(ParkingSlot).filter(ParkingSlot.status == "OCCUPIED").all()
    for sl in occupied_slots:
        sl.status = "AVAILABLE"
        sl.updated_at = now
    db.commit()
    await ws_manager.broadcast({
        "type": "SLOTS_CLEARED",
        "cleared_sessions": len(active_sessions),
        "cleared_slots": len(occupied_slots),
        "data_flow_trace": [
            f"Demo Reset: Đã giải phóng {len(occupied_slots)} ô đỗ & đóng {len(active_sessions)} phiên giả lập.",
            "Bãi đỗ xe đã sẵn sàng 100% cho lượt trình diễn tiếp theo!",
        ],
    })
    return {"cleared_sessions": len(active_sessions), "cleared_slots": len(occupied_slots)}


# ==============================================================================
# 10. XÁC THỰC JWT (LOGIN / REGISTER / ME — 2 VAI TRÒ: OPERATOR & CUSTOMER)
# ==============================================================================
@router.post("/auth/login", summary="Đăng nhập bằng Username/Password -> Trả JWT Access Token (HS256) & Quyền RBAC")
def api_auth_login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = authenticate_user(db, payload.username, payload.password)
    token = create_access_token(user)
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in_minutes": settings.JWT_EXPIRE_MINUTES,
        "user": user_to_public_dict(user),
    }


@router.post("/auth/register", summary="Đăng ký tài khoản Khách gửi xe (CUSTOMER) mới")
def api_auth_register(payload: RegisterCustomerRequest, db: Session = Depends(get_db)):
    uname = payload.username.strip().lower()
    if db.query(User).filter(User.username == uname).first():
        raise HTTPException(status_code=409, detail={"code": "USERNAME_EXISTS", "message": f"Tài khoản '{uname}' đã tồn tại."})
    user = User(
        username=uname,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        role="CUSTOMER",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(user)
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in_minutes": settings.JWT_EXPIRE_MINUTES,
        "user": user_to_public_dict(user),
    }


@router.get("/auth/me", summary="Kiểm tra JWT Token hiện tại & danh sách quyền RBAC của người dùng")
def api_auth_me(current_user: User = Depends(get_current_user)):
    return {"user": user_to_public_dict(current_user)}
