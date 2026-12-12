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

from pathlib import Path
from typing import List, Optional
import cv2
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, joinedload

from app.ai.lpr_engine import lpr_engine
from app.config import BASE_DIR
from app.database.connection import get_db
from app.database.models import (
    LPRRecognitionLog,
    ParkingSession,
    ParkingSlot,
    Vehicle,
)
from app.realtime.ws_manager import ws_manager
from app.schemas.parking import (
    CheckInRequest,
    CheckOutRequest,
    DashboardStatsResponse,
    LPRResultSchema,
    SessionResponse,
    Slot3DResponse,
    SlotStatusUpdate,
    SlotTransformUpdate,
    VehicleUpsertRequest,
)
from app.services.model3d_service import discover_grand_river_model, save_uploaded_model
from app.services.parking_service import (
    ParkingBusinessError,
    _clean_plate_input,
    _session_to_schema,
    get_all_slots_3d,
    get_dashboard_stats,
    process_checkin,
    process_checkout,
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


@router.post("/3d/upload-model", summary="Tải lên file mô hình 3D GRAND_RIVER_CENTER (.glb/.gltf/.obj/.fbx/.stl)")
async def api_upload_model_3d(file: UploadFile = File(...)):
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


@router.put("/slots/{slot_id}/transform", summary="Lưu tọa độ (x, y, z, rot_y) của ô đỗ trên mô hình 3D")
async def api_update_slot_transform(
    slot_id: int,
    payload: SlotTransformUpdate,
    db: Session = Depends(get_db),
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


@router.put("/slots/{slot_id}/status", summary="Đổi trạng thái ô đỗ (bảo trì / đặt trước / trống)")
async def api_update_slot_status(
    slot_id: int,
    payload: SlotStatusUpdate,
    db: Session = Depends(get_db),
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


@router.get("/ai/status", summary="Trạng thái mô hình AI YOLO11s & thiết bị GPU/CPU")
def api_ai_status():
    return lpr_engine.get_status()


@router.get("/demo/sample-images", summary="Danh sách ảnh camera bãi xe thật từ tập Test để Demo nhanh")
def api_list_demo_images(limit: int = 24):
    if not TEST_IMAGES_DIR.exists():
        return {"available": False, "images": []}
    files = sorted([p.name for p in TEST_IMAGES_DIR.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png"}])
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
    target = TEST_IMAGES_DIR / safe_name
    if not target.exists():
        raise HTTPException(status_code=404, detail="Không tìm thấy ảnh mẫu.")
    return FileResponse(str(target))


@router.post("/demo/recognize-sample", response_model=LPRResultSchema, summary="Chạy AI LPR trực tiếp trên 1 ảnh mẫu từ tập Test")
def api_recognize_demo_sample(filename: str = Form(...)):
    safe_name = Path(filename).name
    target = TEST_IMAGES_DIR / safe_name
    if not target.exists():
        raise HTTPException(status_code=404, detail="Không tìm thấy ảnh mẫu.")
    return lpr_engine.recognize_bytes(target.read_bytes(), prefix="demo")


@router.post("/camera/rtsp-recognize", response_model=LPRResultSchema, summary="Chụp 1 khung hình từ nguồn Camera RTSP/USB và chạy AI LPR")
def api_rtsp_recognize(source: str = Form(default="0")):
    src: int | str = int(source) if source.isdigit() else source.strip()
    cap = cv2.VideoCapture(src)
    if not cap.isOpened():
        raise HTTPException(status_code=400, detail=f"Không thể mở nguồn camera '{source}'. Hãy kiểm tra đường dẫn RTSP hoặc quyền Webcam.")
    ok, frame = cap.read()
    cap.release()
    if not ok or frame is None:
        raise HTTPException(status_code=500, detail="Không đọc được khung hình từ camera.")
    enc_ok, buf = cv2.imencode(".jpg", frame)
    if not enc_ok:
        raise HTTPException(status_code=500, detail="Lỗi mã hóa ảnh khung hình camera.")
    return lpr_engine.recognize_bytes(buf.tobytes(), prefix="rtsp")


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
@router.post("/checkin", summary="Check-in xe vào bãi (tạo phiên, gán ô, đồng bộ 3D)")
async def api_checkin(payload: CheckInRequest, db: Session = Depends(get_db)):
    try:
        session_data, ws_event = process_checkin(db, payload)
    except ParkingBusinessError as err:
        raise HTTPException(status_code=err.status_code, detail={"code": err.error_code, "message": err.message})

    await ws_manager.broadcast(ws_event)
    return {"session": session_data, "event": ws_event}


@router.post("/checkin/image", summary="Check-in tự động từ ảnh camera (AI đọc biển -> DB -> 3D)")
async def api_checkin_from_image(
    file: UploadFile = File(...),
    vehicle_type: str = Form(default="CAR"),
    camera_code: str = Form(default="CAM-A-IN"),
    fallback_plate: Optional[str] = Form(default=None),
    db: Session = Depends(get_db),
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
    )
    try:
        session_data, ws_event = process_checkin(db, req)
    except ParkingBusinessError as err:
        raise HTTPException(status_code=err.status_code, detail={"code": err.error_code, "message": err.message, "lpr": lpr_res.model_dump()})

    await ws_manager.broadcast(ws_event)
    return {"lpr": lpr_res, "session": session_data, "event": ws_event}


@router.post("/checkout", summary="Check-out xe ra khỏi bãi (đối chiếu, tính phí, giải phóng 3D)")
async def api_checkout(payload: CheckOutRequest, db: Session = Depends(get_db)):
    try:
        session_data, ws_event = process_checkout(db, payload)
    except ParkingBusinessError as err:
        raise HTTPException(status_code=err.status_code, detail={"code": err.error_code, "message": err.message})

    await ws_manager.broadcast(ws_event)
    return {"session": session_data, "event": ws_event}


@router.post("/checkout/image", summary="Check-out tự động từ ảnh camera cổng ra")
async def api_checkout_from_image(
    file: UploadFile = File(...),
    camera_code: str = Form(default="CAM-A-OUT"),
    payment_method: str = Form(default="VIETQR"),
    fallback_plate: Optional[str] = Form(default=None),
    db: Session = Depends(get_db),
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


@router.get("/lpr/logs", summary="Nhật ký nhận diện AI thô (Audit & Re-training)")
def api_list_lpr_logs(limit: int = 25, db: Session = Depends(get_db)):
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


@router.post("/vehicles", summary="Đăng ký / Cập nhật xe vé tháng, VIP hoặc Blacklist")
def api_upsert_vehicle(payload: VehicleUpsertRequest, db: Session = Depends(get_db)):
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
