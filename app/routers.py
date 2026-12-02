import base64
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ParkingLot, ParkingSlot, Tariff, ParkingRecord
from app.schemas import (
    ParkingLotCreate, SlotStatusUpdate, TariffCreate,
    VehicleEntryRequest, VehicleExitRequest
)
from app.services import (
    get_full_parking_snapshot, process_vehicle_entry, process_vehicle_exit
)
from app.websocket_manager import ws_manager
from alpr_pipeline import VietnamALPR

router = APIRouter(prefix="/api/v1", tags=["Smart Parking v1"])
alpr_engine = VietnamALPR("models/best.pt")

# ==================== NGÀY 10: CRUD APIs ====================

@router.post("/lots", summary="Tạo bãi đỗ xe mới")
def create_parking_lot(payload: ParkingLotCreate, db: Session = Depends(get_db)):
    lot = ParkingLot(**payload.model_dump())
    db.add(lot)
    db.commit()
    db.refresh(lot)
    return lot

@router.get("/lots", summary="Lấy danh sách bãi đỗ xe")
def list_parking_lots(db: Session = Depends(get_db)):
    return db.query(ParkingLot).all()

@router.get("/slots", summary="Lấy danh sách trạng thái toàn bộ ô đỗ")
def list_slots(db: Session = Depends(get_db)):
    return get_full_parking_snapshot(db)

@router.patch("/slots/{slot_id}", summary="Cập nhật trạng thái ô đỗ (EMPTY/OCCUPIED/MAINTENANCE)")
async def update_slot_status(slot_id: int, payload: SlotStatusUpdate, db: Session = Depends(get_db)):
    slot = db.query(ParkingSlot).filter(ParkingSlot.id == slot_id).first()
    if not slot:
        raise HTTPException(status_code=404, detail="Không tìm thấy ô đỗ.")
    slot.status = payload.status
    if payload.status == "EMPTY":
        slot.current_plate = None
    db.commit()

    await ws_manager.broadcast(get_full_parking_snapshot(db))
    return {"message": "Cập nhật trạng thái ô đỗ thành công", "slot_code": slot.slot_code, "status": slot.status}

@router.post("/tariffs", summary="Tạo cấu hình bảng giá mới")
def create_tariff(payload: TariffCreate, db: Session = Depends(get_db)):
    tariff = Tariff(**payload.model_dump(), is_active=True)
    db.add(tariff)
    db.commit()
    db.refresh(tariff)
    return tariff

@router.get("/tariffs", summary="Lấy danh sách bảng giá")
def list_tariffs(db: Session = Depends(get_db)):
    return db.query(Tariff).all()

@router.get("/records", summary="Xem lịch sử xe ra vào bãi")
def list_records(limit: int = 20, db: Session = Depends(get_db)):
    return db.query(ParkingRecord).order_by(ParkingRecord.entry_time.desc()).limit(limit).all()

# ==================== NGÀY 11: BUSINESS LOGIC XE VÀO / RA ====================

@router.post("/parking/entry", summary="Nghiệp vụ Xe Vào Bãi (Gán ô EMPTY & tạo ParkingRecord)")
async def parking_entry(payload: VehicleEntryRequest, db: Session = Depends(get_db)):
    result = process_vehicle_entry(db, payload.license_plate, payload.lot_id, payload.vehicle_type)
    # Broadcast real-time tới toàn bộ client WebSocket (Ngày 12)
    await ws_manager.broadcast(get_full_parking_snapshot(db))
    return result

@router.post("/parking/exit", summary="Nghiệp vụ Xe Ra Bãi (Tính phí theo Tariffs & giải phóng ô)")
async def parking_exit(payload: VehicleExitRequest, db: Session = Depends(get_db)):
    result = process_vehicle_exit(db, payload.license_plate)
    # Broadcast real-time tới toàn bộ client WebSocket (Ngày 12)
    await ws_manager.broadcast(get_full_parking_snapshot(db))
    return result

# ==================== NGÀY 13: ĐÓNG GÓI AI ENDPOINT ====================

@router.post("/alpr/process-frame", summary="Nhận khung hình (Multipart/Base64) -> AI đọc biển số -> Tự động Entry/Exit")
async def process_alpr_frame(
    file: Optional[UploadFile] = File(None),
    image_base64: Optional[str] = Form(None),
    direction: str = Form("entry"),  # "entry" (Xe vào) hoặc "exit" (Xe ra)
    lot_id: int = Form(1),
    db: Session = Depends(get_db),
):
    img_bytes = None
    if file is not None:
        img_bytes = await file.read()
    elif image_base64:
        b64_clean = image_base64.split(",")[-1]
        try:
            img_bytes = base64.b64decode(b64_clean)
        except Exception:
            raise HTTPException(status_code=400, detail="Chuỗi Base64 không hợp lệ.")
    else:
        raise HTTPException(status_code=400, detail="Cần gửi kèm 'file' ảnh hoặc chuỗi 'image_base64'.")

    detections = alpr_engine.predict_bytes(img_bytes)
    if not detections or not detections[0]["plate"]:
        raise HTTPException(status_code=400, detail="AI không nhận diện được biển số xe trong khung hình.")

    detected_plate = detections[0]["plate"]
    confidence = detections[0]["confidence"]

    if direction.lower() == "entry":
        business_result = process_vehicle_entry(db, detected_plate, lot_id=lot_id)
    elif direction.lower() == "exit":
        business_result = process_vehicle_exit(db, detected_plate)
    else:
        raise HTTPException(status_code=400, detail="Tham số 'direction' chỉ nhận 'entry' hoặc 'exit'.")

    snapshot = get_full_parking_snapshot(db)
    await ws_manager.broadcast(snapshot)

    return {
        "ai_detection": {
            "plate_number": detected_plate,
            "confidence": confidence,
            "bbox": detections[0]["bbox"],
        },
        "parking_action": business_result,
        "parking_summary": {
            "available_slots": snapshot["available_slots"],
            "occupied_slots": snapshot["occupied_slots"],
        },
    }