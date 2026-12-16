"""
scripts/seed_database.py
------------------------------------------------------------------------------
Khởi tạo dữ liệu bãi đỗ xe thông minh GRAND_RIVER_CENTER — MÔ HÌNH TÂM ĐIỂM TTTM:
- Trung tâm Thương mại GRAND RIVER CENTER nằm chính giữa (0, 0, 0).
- 4 KHU RIÊNG CHO XE MÁY (Khu A -> Khu D = 192 ô Xe máy):
    + ZONE-A (48 ô Xe máy — Khu A Phía Bắc-Tây TTTM)
    + ZONE-B (48 ô Xe máy — Khu B Phía Bắc-Đông TTTM)
    + ZONE-C (48 ô Xe máy — Khu C Phía Nam-Tây TTTM)
    + ZONE-D (48 ô Xe máy — Khu D Phía Nam-Đông TTTM)
- 2 KHU TÁCH BIỆT RIÊNG CHO XE HƠI + KHU EV-VIP (108 ô Ô tô):
    + CAR-1  (48 ô Ô tô — Khu Ô tô 1, Cánh Tây TTTM, tách biệt hoàn toàn khu xe máy)
    + CAR-2  (48 ô Ô tô — Khu Ô tô 2, Cánh Đông TTTM, tách biệt hoàn toàn khu xe máy)
    + EV-VIP (12 ô Ô tô Sạc điện & VIP — Sát Sảnh Chính Nam TTTM)
  => Tổng cộng **300 ô đỗ xe** tách luồng rõ ràng Ô tô / Xe máy, khớp 1:1 với mô hình 3D.
"""

import hashlib
import math
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from sqlalchemy.orm import Session
from app.database.connection import SessionLocal, init_db
from app.database.models import (
    Camera,
    LPRRecognitionLog,
    ParkingSession,
    ParkingSlot,
    ParkingZone,
    PaymentTransaction,
    PricingRule,
    User,
    Vehicle,
)


def _hash_password(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def seed_all(db: Session, reset_existing: bool = False) -> dict:
    """Chèn dữ liệu nền Grand River Center (Khu A–D Xe máy + 2 Khu Ô tô riêng + EV-VIP)."""
    if reset_existing:
        db.query(PaymentTransaction).delete()
        db.query(LPRRecognitionLog).delete()
        db.query(ParkingSession).delete()
        db.query(ParkingSlot).delete()
        db.query(Camera).delete()
        db.query(ParkingZone).delete()
        db.commit()

    created = {"users": 0, "zones": 0, "slots": 0, "cameras": 0, "pricing": 0, "vehicles": 0}

    # 1. Users (2 vai trò RBAC độc lập: OPERATOR Bảo vệ/Thu ngân & CUSTOMER Khách gửi xe)
    default_users = [
        ("gate_operator", "gate123", "Bảo vệ / Thu ngân Cổng ALPR", "OPERATOR"),
        ("customer", "customer123", "Khách gửi xe GRC", "CUSTOMER"),
    ]
    for uname, raw_pw, fname, role in default_users:
        if not db.query(User).filter(User.username == uname).first():
            db.add(User(username=uname, password_hash=_hash_password(raw_pw), full_name=fname, role=role))
            created["users"] += 1

    # 2. 8 Khu vực tách biệt rõ ràng: Khu A–D (Xe máy) + Khu Xe máy điện + 2 Khu Ô tô & EV-VIP (Ô tô)
    zones_spec = [
        ("EV-VIP",  "Khu EV-VIP — Ô tô Sạc điện & VIP (Tây Sảnh Nam)", "EV-VIP", "CAR", 8),
        ("EV-MOTO", "Khu Xe máy điện — Trạm Sạc Xe máy điện (Đông Sảnh Nam)", "EV-MOTO", "E_MOTORBIKE", 20),
        ("CAR-1",   "Khu Ô tô 1 — Bãi Xe hơi Cánh Tây (Tách biệt)", "CAR-1", "CAR", 48),
        ("CAR-2",   "Khu Ô tô 2 — Bãi Xe hơi Cánh Đông (Tách biệt)", "CAR-2", "CAR", 48),
        ("ZONE-A",  "Khu A — Bãi Xe máy Phía Bắc-Tây", "ZONE-A", "MOTORBIKE", 48),
        ("ZONE-B",  "Khu B — Bãi Xe máy Phía Bắc-Đông", "ZONE-B", "MOTORBIKE", 48),
        ("ZONE-C",  "Khu C — Bãi Xe máy Phía Nam-Tây", "ZONE-C", "MOTORBIKE", 48),
        ("ZONE-D",  "Khu D — Bãi Xe máy Phía Nam-Đông", "ZONE-D", "MOTORBIKE", 48),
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

    # 3. Sinh tọa độ chuẩn 300 ô đỗ bao quanh TTTM (tâm TTTM ở 0, 0, 0)
    if db.query(ParkingSlot).count() == 0:
        slots = []
        y_ground = 0.06

        # 3a. Khu EV-VIP (8 ô Ô tô điện — Cánh Tây Sảnh Chính Nam)
        ev_xs = [round(-30.5 + i * 3.3, 2) for i in range(8)]  # -30.5 .. -7.4
        for idx, x in enumerate(ev_xs, start=1):
            slots.append(
                ParkingSlot(
                    zone_id=zone_map["EV-VIP"].id,
                    slot_code=f"EV-{idx:02d}",
                    status="AVAILABLE",
                    pos_x=x,
                    pos_y=y_ground,
                    pos_z=52.5,
                    rot_y=0.0,
                    is_ev_charger=True,
                )
            )

        # 3a2. Khu Xe máy điện (20 ô sạc xe máy điện — Cánh Đông Sảnh Chính Nam, 2 hàng × 10 ô)
        em_xs = [round(8.2 + i * 2.2, 2) for i in range(10)]  # +8.2 .. +28.0
        em_zs = [50.4, 54.6]
        em_idx = 1
        for z in em_zs:
            for x in em_xs:
                slots.append(
                    ParkingSlot(
                        zone_id=zone_map["EV-MOTO"].id,
                        slot_code=f"EM-{em_idx:02d}",
                        status="AVAILABLE",
                        pos_x=x,
                        pos_y=y_ground,
                        pos_z=z,
                        rot_y=0.0,
                        is_ev_charger=True,
                    )
                )
                em_idx += 1

        # 3b. Khu Ô tô 1 — Cánh Tây TTTM (4 cột × 12 ô = 48 ô Ô tô, tách biệt hoàn toàn khu xe máy)
        car_zs = [round(-26.0 + i * 3.4, 2) for i in range(6)] + [round(9.0 + i * 3.4, 2) for i in range(6)]
        car1_xs = [-67.5, -75.0, -90.0, -97.5]
        c1_idx = 1
        for x in car1_xs:
            for z in car_zs:
                slots.append(
                    ParkingSlot(
                        zone_id=zone_map["CAR-1"].id,
                        slot_code=f"O1-{c1_idx:02d}",
                        status="AVAILABLE",
                        pos_x=x,
                        pos_y=y_ground,
                        pos_z=z,
                        rot_y=round(math.pi / 2, 4),
                        is_ev_charger=False,
                    )
                )
                c1_idx += 1

        # 3c. Khu Ô tô 2 — Cánh Đông TTTM (4 cột × 12 ô = 48 ô Ô tô, tách biệt hoàn toàn khu xe máy)
        car2_xs = [67.5, 75.0, 90.0, 97.5]
        c2_idx = 1
        for x in car2_xs:
            for z in car_zs:
                slots.append(
                    ParkingSlot(
                        zone_id=zone_map["CAR-2"].id,
                        slot_code=f"O2-{c2_idx:02d}",
                        status="AVAILABLE",
                        pos_x=x,
                        pos_y=y_ground,
                        pos_z=z,
                        rot_y=round(math.pi / 2, 4),
                        is_ev_charger=False,
                    )
                )
                c2_idx += 1

        # 3d. 4 Khu Xe máy (Khu A, B ở Phía Bắc; Khu C, D ở Phía Nam — mỗi khu 4 hàng × 12 ô = 48 ô)
        left_bike_xs = [round(-32.0 + i * 2.1, 2) for i in range(12)]   # -32.0 .. -8.9
        right_bike_xs = [round(8.9 + i * 2.1, 2) for i in range(12)]    # +8.9 .. +32.0
        north_bike_zs = [-52.5, -60.5, -77.5, -85.5]
        south_bike_zs = [65.5, 71.5, 80.5, 86.5]

        bike_zones_layout = [
            ("ZONE-A", "A", left_bike_xs, north_bike_zs),
            ("ZONE-B", "B", right_bike_xs, north_bike_zs),
            ("ZONE-C", "C", left_bike_xs, south_bike_zs),
            ("ZONE-D", "D", right_bike_xs, south_bike_zs),
        ]
        for zcode, prefix, xs_list, zs_list in bike_zones_layout:
            idx = 1
            for z in zs_list:
                for x in xs_list:
                    slots.append(
                        ParkingSlot(
                            zone_id=zone_map[zcode].id,
                            slot_code=f"{prefix}-{idx:02d}",
                            status="AVAILABLE",
                            pos_x=x,
                            pos_y=y_ground,
                            pos_z=z,
                            rot_y=0.0,
                            is_ev_charger=False,
                        )
                    )
                    idx += 1

        db.add_all(slots)
        created["slots"] = len(slots)

    # 4. 14 Camera ALPR cho đủ 7 Chốt kiểm soát (mỗi khu 1 chốt riêng có 2 làn VÀO / RA) + Camera toàn cảnh
    if db.query(Camera).count() == 0:
        cameras = [
            Camera(camera_code="CAM-CAR1-IN",  name="Chốt Ô tô 1 (Tây) — Làn VÀO", role="ENTRY_GATE", zone_id=zone_map["CAR-1"].id, rtsp_url="", pos_x=-85.2, pos_y=3.0, pos_z=38.5),
            Camera(camera_code="CAM-CAR1-OUT", name="Chốt Ô tô 1 (Tây) — Làn RA",  role="EXIT_GATE",  zone_id=zone_map["CAR-1"].id, rtsp_url="", pos_x=-79.8, pos_y=3.0, pos_z=33.5),
            Camera(camera_code="CAM-CAR2-IN",  name="Chốt Ô tô 2 (Đông) — Làn VÀO",role="ENTRY_GATE", zone_id=zone_map["CAR-2"].id, rtsp_url="", pos_x=79.8,  pos_y=3.0, pos_z=38.5),
            Camera(camera_code="CAM-CAR2-OUT", name="Chốt Ô tô 2 (Đông) — Làn RA", role="EXIT_GATE",  zone_id=zone_map["CAR-2"].id, rtsp_url="", pos_x=85.2,  pos_y=3.0, pos_z=33.5),
            Camera(camera_code="CAM-EV-IN",     name="Chốt Khu EV-VIP — Làn VÀO",         role="ENTRY_GATE", zone_id=zone_map["EV-VIP"].id, rtsp_url="", pos_x=-41.0, pos_y=3.0, pos_z=41.5),
            Camera(camera_code="CAM-EV-OUT",    name="Chốt Khu EV-VIP — Làn RA",          role="EXIT_GATE",  zone_id=zone_map["EV-VIP"].id, rtsp_url="", pos_x=-36.0, pos_y=3.0, pos_z=46.5),
            Camera(camera_code="CAM-EVMOTO-IN", name="Chốt Khu Xe máy điện — Làn VÀO",    role="ENTRY_GATE", zone_id=zone_map["EV-MOTO"].id, rtsp_url="", pos_x=41.0, pos_y=3.0, pos_z=46.5),
            Camera(camera_code="CAM-EVMOTO-OUT",name="Chốt Khu Xe máy điện — Làn RA",     role="EXIT_GATE",  zone_id=zone_map["EV-MOTO"].id, rtsp_url="", pos_x=36.0, pos_y=3.0, pos_z=41.5),
            Camera(camera_code="CAM-A-IN",     name="Chốt Khu A (Xe máy) — Làn VÀO", role="ENTRY_GATE", zone_id=zone_map["ZONE-A"].id, rtsp_url="0", pos_x=-48.0, pos_y=3.0, pos_z=-71.5),
            Camera(camera_code="CAM-A-OUT",    name="Chốt Khu A (Xe máy) — Làn RA",  role="EXIT_GATE",  zone_id=zone_map["ZONE-A"].id, rtsp_url="1", pos_x=-43.0, pos_y=3.0, pos_z=-66.5),
            Camera(camera_code="CAM-B-IN",     name="Chốt Khu B (Xe máy) — Làn VÀO", role="ENTRY_GATE", zone_id=zone_map["ZONE-B"].id, rtsp_url="", pos_x=48.0,  pos_y=3.0, pos_z=-66.5),
            Camera(camera_code="CAM-B-OUT",    name="Chốt Khu B (Xe máy) — Làn RA",  role="EXIT_GATE",  zone_id=zone_map["ZONE-B"].id, rtsp_url="", pos_x=43.0,  pos_y=3.0, pos_z=-71.5),
            Camera(camera_code="CAM-C-IN",     name="Chốt Khu C (Xe máy) — Làn VÀO", role="ENTRY_GATE", zone_id=zone_map["ZONE-C"].id, rtsp_url="", pos_x=-48.0, pos_y=3.0, pos_z=73.5),
            Camera(camera_code="CAM-C-OUT",    name="Chốt Khu C (Xe máy) — Làn RA",  role="EXIT_GATE",  zone_id=zone_map["ZONE-C"].id, rtsp_url="", pos_x=-43.0, pos_y=3.0, pos_z=78.5),
            Camera(camera_code="CAM-D-IN",     name="Chốt Khu D (Xe máy) — Làn VÀO", role="ENTRY_GATE", zone_id=zone_map["ZONE-D"].id, rtsp_url="", pos_x=48.0,  pos_y=3.0, pos_z=78.5),
            Camera(camera_code="CAM-D-OUT",    name="Chốt Khu D (Xe máy) — Làn RA",  role="EXIT_GATE",  zone_id=zone_map["ZONE-D"].id, rtsp_url="", pos_x=43.0,  pos_y=3.0, pos_z=73.5),
            Camera(camera_code="CAM-LOT-HUB",  name="Camera Toàn Cảnh TTTM & 7 Chốt Khu", role="LOT_OVERVIEW", zone_id=zone_map["CAR-1"].id, rtsp_url="", pos_x=0.0, pos_y=28.0, pos_z=0.0),
        ]
        db.add_all(cameras)
        created["cameras"] = len(cameras)

    # 5. Pricing Rules (Ô tô, Xe máy & Xe máy điện)
    pricing_specs = [
        ("CAR", 15, 60, 25000, 60, 15000, 180000),
        ("MOTORBIKE", 15, 240, 5000, 240, 3000, 20000),
        ("E_MOTORBIKE", 15, 240, 6000, 240, 4000, 25000),
    ]
    for vtype, grace, fb_min, fb_fee, eb_min, eb_fee, dmax in pricing_specs:
        if not db.query(PricingRule).filter(PricingRule.vehicle_type == vtype).first():
            db.add(
                PricingRule(
                    vehicle_type=vtype,
                    free_grace_minutes=grace,
                    first_block_minutes=fb_min,
                    first_block_fee=fb_fee,
                    extra_block_minutes=eb_min,
                    extra_block_fee=eb_fee,
                    daily_max_fee=dmax,
                    is_active=True,
                )
            )
            created["pricing"] += 1

    # 6. Vehicles mẫu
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
        print("[OK] Đã khởi tạo Database GRAND_RIVER_CENTER (Khu A-D Xe máy + 2 Khu Ô tô riêng):", summary)
