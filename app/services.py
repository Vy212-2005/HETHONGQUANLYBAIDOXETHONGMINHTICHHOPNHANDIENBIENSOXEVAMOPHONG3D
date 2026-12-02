import math
from datetime import datetime
from fastapi import HTTPException
from sqlalchemy.orm import Session
from app.models import ParkingLot, ParkingSlot, Vehicle, Tariff, ParkingRecord

def seed_initial_data(db: Session):
    """Khởi tạo dữ liệu mẫu 1 bãi đỗ, 8 ô A1-A8 và 1 biểu phí chuẩn nếu DB trống"""
    if db.query(ParkingLot).count() == 0:
        lot = ParkingLot(name="Bãi đỗ xe Thông minh Khu A", location="Khu vực Trung tâm", total_capacity=8)
        db.add(lot)
        db.flush()

        for i in range(1, 9):
            db.add(ParkingSlot(
                lot_id=lot.id,
                slot_code=f"A{i}",
                status="EMPTY",
                distance_order=i,
            ))

    if db.query(Tariff).count() == 0:
        db.add(Tariff(
            name="Biểu phí Tiêu chuẩn Ô tô",
            vehicle_type="CAR",
            hourly_rate=15000.0,
            free_minutes=0,
            is_active=True,
        ))
    db.commit()

def get_full_parking_snapshot(db: Session) -> dict:
    slots = db.query(ParkingSlot).order_by(ParkingSlot.distance_order.asc()).all()
    total = len(slots)
    occupied = sum(1 for s in slots if s.status == "OCCUPIED")
    available = sum(1 for s in slots if s.status == "EMPTY")
    return {
        "event": "PARKING_STATUS_UPDATE",
        "timestamp": datetime.now().isoformat(),
        "total_slots": total,
        "available_slots": available,
        "occupied_slots": occupied,
        "slots": [
            {
                "id": s.id,
                "slot_code": s.slot_code,
                "status": s.status,
                "is_occupied": s.status == "OCCUPIED",
                "plate_number": s.current_plate,
            }
            for s in slots
        ],
    }

def process_vehicle_entry(db: Session, license_plate: str, lot_id: int = 1, vehicle_type: str = "CAR") -> dict:
    plate = license_plate.strip().upper()
    if not plate:
        raise HTTPException(status_code=400, detail="Biển số xe không hợp lệ.")

    # 1. Kiểm tra xe đã có trong bãi chưa
    active_record = (
        db.query(ParkingRecord)
        .filter(ParkingRecord.license_plate == plate, ParkingRecord.status == "ACTIVE")
        .first()
    )
    if active_record:
        raise HTTPException(status_code=400, detail=f"Xe [{plate}] đang đỗ tại ô {active_record.slot.slot_code}.")

    # 2. Tìm hoặc tạo mới hồ sơ xe trong bảng Vehicles
    vehicle = db.query(Vehicle).filter(Vehicle.license_plate == plate).first()
    if not vehicle:
        vehicle = Vehicle(license_plate=plate, vehicle_type=vehicle_type)
        db.add(vehicle)
        db.flush()

    # 3. Tìm ô đỗ EMPTY gần cổng nhất (distance_order nhỏ nhất)
    free_slot = (
        db.query(ParkingSlot)
        .filter(ParkingSlot.lot_id == lot_id, ParkingSlot.status == "EMPTY")
        .order_by(ParkingSlot.distance_order.asc())
        .first()
    )
    if not free_slot:
        raise HTTPException(status_code=400, detail="Bãi đỗ xe đã hết chỗ trống (FULL).")

    # 4. Tra cứu biểu phí đang kích hoạt trong bảng Tariffs
    tariff = (
        db.query(Tariff)
        .filter(Tariff.is_active == True)
        .order_by(Tariff.id.desc())
        .first()
    )
    if not tariff:
        raise HTTPException(status_code=500, detail="Chưa cấu hình biểu phí (Tariffs) trong hệ thống.")

    # 5. Cập nhật trạng thái ô đỗ & tạo ParkingRecord
    now = datetime.now()
    free_slot.status = "OCCUPIED"
    free_slot.current_plate = plate

    record = ParkingRecord(
        vehicle_id=vehicle.id,
        slot_id=free_slot.id,
        tariff_id=tariff.id,
        license_plate=plate,
        entry_time=now,
        status="ACTIVE",
    )
    db.add(record)
    db.commit()

    return {
        "message": "Check-in thành công",
        "record_id": record.id,
        "license_plate": plate,
        "assigned_slot": free_slot.slot_code,
        "is_monthly_ticket": vehicle.is_monthly_ticket,
        "entry_time": now.isoformat(),
    }

def process_vehicle_exit(db: Session, license_plate: str) -> dict:
    plate = license_plate.strip().upper()

    # 1. Tìm bản ghi xe đang gửi (dùng cột license_plate đã đánh Index)
    record = (
        db.query(ParkingRecord)
        .filter(ParkingRecord.license_plate == plate, ParkingRecord.status == "ACTIVE")
        .first()
    )
    if not record:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy xe [{plate}] đang gửi trong bãi.")

    # 2. Tính thời gian đỗ và tra cứu giá từ bảng Tariffs
    now = datetime.now()
    total_seconds = max(0, (now - record.entry_time).total_seconds())
    duration_minutes = max(1, math.ceil(total_seconds / 60))

    if record.vehicle.is_monthly_ticket or duration_minutes <= record.tariff.free_minutes:
        total_fee = 0.0
    else:
        billable_hours = max(1, math.ceil(duration_minutes / 60))
        total_fee = billable_hours * record.tariff.hourly_rate

    # 3. Giải phóng ô đỗ về EMPTY và chốt ParkingRecord
    released_slot_code = record.slot.slot_code
    record.slot.status = "EMPTY"
    record.slot.current_plate = None

    record.exit_time = now
    record.duration_minutes = duration_minutes
    record.total_fee = total_fee
    record.status = "COMPLETED"

    db.commit()

    return {
        "message": "Check-out thành công",
        "record_id": record.id,
        "license_plate": plate,
        "released_slot": released_slot_code,
        "duration_minutes": duration_minutes,
        "hourly_rate": record.tariff.hourly_rate,
        "total_fee": total_fee,
        "exit_time": now.isoformat(),
    }