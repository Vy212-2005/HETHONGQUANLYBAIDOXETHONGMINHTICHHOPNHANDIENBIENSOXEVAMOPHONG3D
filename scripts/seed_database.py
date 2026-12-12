"""
scripts/seed_database.py
------------------------------------------------------------------------------
Khởi tạo dữ liệu thực tế cho bãi đỗ xe thông minh GRAND_RIVER_CENTER (Phương án B):
- Đọc tự động tọa độ 592 ô đỗ đã khảo sát từ `assets/models/bay_coordinates_survey.json`
  (Tầng P1: 120 ô tô + 192 xe máy; Tầng P2: 144 ô tô; Tầng P3: 136 ô tô)
  + 4 ô sạc điện EV (`EV-01..EV-04`) từ `GRC_OPTION_B_FINAL_CANDIDATE.blend`
  => Tổng cộng **596 ô đỗ xe khớp chính xác từng milimet với mô hình 3D GRAND_RIVER_CENTER.glb**.
- Quy đổi hệ trục chuẩn Blender (Z-up: cx, cy, z) -> Three.js / glTF (Y-up: x=cx, y=z, z=-cy).
- 6 Camera ALPR thực tế tại Gate A (Nam), Gate B (Tây), Gate C (Đông) + Camera toàn cảnh.
"""

import hashlib
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from sqlalchemy.orm import Session
from app.database.connection import SessionLocal, init_db
from app.database.models import (
    Camera,
    ParkingSlot,
    ParkingZone,
    PricingRule,
    User,
    Vehicle,
)

SURVEY_JSON_PATH = ROOT_DIR / "assets" / "models" / "bay_coordinates_survey.json"


def _hash_password(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _short_slot_code(raw_name: str) -> str:
    """
    Rút gọn tên bay Blender thành mã ô đỗ dễ đọc trên biển báo & Dashboard:
        Bay_P1_Zone_A_Car_01  -> P1-A01
        Bay_P1_Zone_C_Bike_12 -> P1-CM12
        Bay_P2_Zone_D_Car_34  -> P2-D34
    """
    parts = raw_name.split("_")
    # Format: Bay, P1, Zone, A, Car/Bike, 01
    if len(parts) >= 6:
        level = parts[1]
        zone_letter = parts[3]
        vtag = "M" if parts[4].lower() == "bike" else ""
        num = parts[5]
        return f"{level}-{zone_letter}{vtag}{num}"
    return raw_name[:20]


def seed_all(db: Session, reset_existing: bool = False) -> dict:
    """Chèn dữ liệu nền Grand River Center (hỗ trợ reset_existing=True để nạp lại sạch 596 ô)."""
    if reset_existing:
        db.query(ParkingSlot).delete()
        db.query(Camera).delete()
        db.query(ParkingZone).delete()
        db.commit()

    created = {"users": 0, "zones": 0, "slots": 0, "cameras": 0, "pricing": 0, "vehicles": 0}

    # 1. Users
    if db.query(User).count() == 0:
        users = [
            User(username="admin", password_hash=_hash_password("admin123"), full_name="Quản trị hệ thống GRC", role="ADMIN"),
            User(username="gate_operator", password_hash=_hash_password("gate123"), full_name="Nhân viên trực cổng A/B/C", role="OPERATOR"),
        ]
        db.add_all(users)
        created["users"] = len(users)

    # 2. Parking Zones thực tế của GRAND RIVER CENTER (Option B)
    zones_spec = [
        ("EV-VIP", "Khu EV & VIP - Sạc xe điện ngoài trời (Cổng A)", "G", "CAR", 4),
        ("P1-CAR", "Tầng P1 - Bãi Ô tô (Zone A, B, C, D)", "P1", "CAR", 120),
        ("P1-MOTO", "Tầng P1 - Bãi Xe máy (Zone A, B, C, D)", "P1", "MOTORBIKE", 192),
        ("P2-CAR", "Tầng P2 - Bãi Ô tô (Zone A, B, C, D)", "P2", "CAR", 144),
        ("P3-CAR", "Tầng P3 - Bãi Ô tô tầng mái (Zone A, B, C, D)", "P3", "CAR", 136),
    ]
    zone_map = {}
    for code, name, floor, vtype, cap in zones_spec:
        zone = db.query(ParkingZone).filter(ParkingZone.code == code).first()
        if not zone:
            zone = ParkingZone(
                code=code,
                name=name,
                floor_level=floor,
                vehicle_type_allowed=vtype,
                capacity=cap,
            )
            db.add(zone)
            db.flush()
            created["zones"] += 1
        zone_map[code] = zone

    # 3. Parking Slots: Nạp chính xác 596 ô từ bay_coordinates_survey.json + 4 ô EV
    if db.query(ParkingSlot).count() == 0:
        slots = []

        # 3a. 4 ô sạc điện EV phía Nam (tọa độ thực từ GRC_OPTION_B_FINAL_CANDIDATE.blend)
        ev_coords = [
            ("EV-01", 57.55, 0.16, -18.25),
            ("EV-02", 60.65, 0.16, -18.25),
            ("EV-03", 63.75, 0.16, -18.25),
            ("EV-04", 66.85, 0.16, -18.25),
        ]
        for code, x, y, z in ev_coords:
            slots.append(
                ParkingSlot(
                    zone_id=zone_map["EV-VIP"].id,
                    slot_code=code,
                    status="AVAILABLE",
                    pos_x=x,
                    pos_y=y,
                    pos_z=z,
                    rot_y=0.0,
                    is_ev_charger=True,
                )
            )

        # 3b. 592 ô đỗ P1–P3 đọc trực tiếp từ bay_coordinates_survey.json
        if SURVEY_JSON_PATH.exists():
            survey = json.loads(SURVEY_JSON_PATH.read_text(encoding="utf-8"))
            mapping = [
                ("p1_cars", "P1-CAR"),
                ("p1_bikes", "P1-MOTO"),
                ("p2_cars", "P2-CAR"),
                ("p3_cars", "P3-CAR"),
            ]
            seen_codes = {s.slot_code for s in slots}
            for key, zone_code in mapping:
                for item in survey.get(key, []):
                    slot_code = _short_slot_code(item["name"])
                    if slot_code in seen_codes:
                        continue
                    seen_codes.add(slot_code)
                    # Quy đổi chuẩn glTF Y-up: x = cx, y = z_top, z = -cy
                    slots.append(
                        ParkingSlot(
                            zone_id=zone_map[zone_code].id,
                            slot_code=slot_code,
                            status="AVAILABLE",
                            pos_x=round(float(item["cx"]), 3),
                            pos_y=round(float(item["z_top"]), 3),
                            pos_z=round(-float(item["cy"]), 3),
                            rot_y=0.0,
                            is_ev_charger=False,
                        )
                    )

        db.add_all(slots)
        created["slots"] = len(slots)

    # 4. 6 Camera ALPR thực tế tại Gate A, Gate B, Gate C + Camera toàn cảnh
    if db.query(Camera).count() == 0:
        cameras = [
            Camera(camera_code="CAM-A-IN", name="ALPR Gate A - Cổng Vào Nam", role="ENTRY_GATE", zone_id=zone_map["P1-CAR"].id, rtsp_url="0", pos_x=98.74, pos_y=2.65, pos_z=-21.03),
            Camera(camera_code="CAM-A-OUT", name="ALPR Gate A - Cổng Ra Nam", role="EXIT_GATE", zone_id=zone_map["P1-CAR"].id, rtsp_url="1", pos_x=101.26, pos_y=2.65, pos_z=-29.57),
            Camera(camera_code="CAM-B-IN", name="ALPR Gate B - Cổng Vào Tây", role="ENTRY_GATE", zone_id=zone_map["P1-CAR"].id, rtsp_url="", pos_x=16.18, pos_y=2.65, pos_z=-70.76),
            Camera(camera_code="CAM-B-OUT", name="ALPR Gate B - Cổng Ra Tây", role="EXIT_GATE", zone_id=zone_map["P1-CAR"].id, rtsp_url="", pos_x=24.42, pos_y=2.65, pos_z=-79.74),
            Camera(camera_code="CAM-C-IN", name="ALPR Gate C - Cổng Vào Đông (TTTM)", role="ENTRY_GATE", zone_id=zone_map["P1-CAR"].id, rtsp_url="", pos_x=183.82, pos_y=2.65, pos_z=-79.74),
            Camera(camera_code="CAM-C-OUT", name="ALPR Gate C - Cổng Ra Đông (TTTM)", role="EXIT_GATE", zone_id=zone_map["P1-CAR"].id, rtsp_url="", pos_x=175.58, pos_y=2.65, pos_z=-70.76),
            Camera(camera_code="CAM-LOT-P1", name="Camera Toàn Cảnh Bãi P1", role="LOT_OVERVIEW", zone_id=zone_map["P1-CAR"].id, rtsp_url="", pos_x=100.0, pos_y=12.0, pos_z=-75.0),
        ]
        db.add_all(cameras)
        created["cameras"] = len(cameras)

    # 5. Pricing Rules
    if db.query(PricingRule).count() == 0:
        rules = [
            PricingRule(vehicle_type="CAR", free_grace_minutes=15, first_block_minutes=60, first_block_fee=25000, extra_block_minutes=60, extra_block_fee=15000, daily_max_fee=180000, is_active=True),
            PricingRule(vehicle_type="MOTORBIKE", free_grace_minutes=15, first_block_minutes=240, first_block_fee=5000, extra_block_minutes=240, extra_block_fee=3000, daily_max_fee=20000, is_active=True),
            PricingRule(vehicle_type="TRUCK", free_grace_minutes=10, first_block_minutes=60, first_block_fee=40000, extra_block_minutes=60, extra_block_fee=25000, daily_max_fee=300000, is_active=True),
        ]
        db.add_all(rules)
        created["pricing"] = len(rules)

    # 6. Vehicles mẫu (VIP, Vé tháng, Blacklist)
    sample_vehicles = [
        ("30A-888.88", "CAR", "Nguyễn Minh Quân", "0901234567", "VIP"),
        ("51G-666.99", "CAR", "Trần Thị Lan Anh", "0912345678", "MONTHLY"),
        ("29B1-123.45", "MOTORBIKE", "Lê Hoàng Nam", "0988777666", "MONTHLY"),
        ("99X-999.99", "CAR", "Xe cảnh báo vi phạm", "0000000000", "BLACKLIST"),
    ]
    for plate, vtype, owner, phone, membership in sample_vehicles:
        if not db.query(Vehicle).filter(Vehicle.plate_number == plate).first():
            db.add(
                Vehicle(
                    plate_number=plate,
                    vehicle_type=vtype,
                    owner_name=owner,
                    owner_phone=phone,
                    membership_type=membership,
                )
            )
            created["vehicles"] += 1

    db.commit()
    return created


if __name__ == "__main__":
    reset = "--reset" in sys.argv
    init_db()
    with SessionLocal() as session:
        summary = seed_all(session, reset_existing=reset)
        print("[OK] Đã khởi tạo Database GRAND_RIVER_CENTER thành công:", summary)
