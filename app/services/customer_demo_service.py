"""
app/services/customer_demo_service.py
------------------------------------------------------------------------------
DỊCH VỤ DÀNH CHO KHÁCH GỬI XE (FIND MY CAR) & BỘ 100 BIỂN SỐ MẪU GIỜ CAO ĐIỂM:
    1. Tìm xe theo biển số đầy đủ hoặc 4–5 số cuối (VD: "12345" -> "30A-123.45").
    2. Tính tuyến đường đi bộ ngắn nhất từ 4 sảnh TTTM GRAND RIVER CENTER
       (Sảnh Nam / Bắc / Tây / Đông) dọc theo các đại lộ đi bộ xanh tới đúng ô xe đang đỗ,
       kèm quãng đường (m), thời gian đi bộ và hướng dẫn từng bước.
    3. Bộ 100 phương tiện mẫu chuẩn biển số Việt Nam (Ô tô, Xe máy, Xe máy điện)
       phục vụ công cụ "Mô phỏng giờ cao điểm" (Demo Stress-Test Simulator).
"""

from __future__ import annotations

import math
import re
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session, joinedload

from app.database.models import ParkingSession, ParkingSlot
from app.services.parking_service import calculate_parking_fee
from app.services.payment_service import create_or_refresh_vietqr_intent


MALL_ENTRANCES: Dict[str, Dict[str, Any]] = {
    "SOUTH": {"code": "SOUTH", "name": "Sảnh Chính Nam (Mặt tiền)", "pos": [0.0, 30.2], "apron": [0.0, 36.5]},
    "NORTH": {"code": "NORTH", "name": "Sảnh Bắc (Khu A & B)", "pos": [0.0, -30.2], "apron": [0.0, -36.5]},
    "WEST":  {"code": "WEST",  "name": "Sảnh Tây (Khu Ô tô 1)", "pos": [-45.2, 0.0], "apron": [-51.0, 0.0]},
    "EAST":  {"code": "EAST",  "name": "Sảnh Đông (Khu Ô tô 2)", "pos": [45.2, 0.0], "apron": [51.0, 0.0]},
}


# ==============================================================================
# BỘ 100 BIỂN SỐ XE VIỆT NAM MẪU (40 Ô TÔ + 45 XE MÁY + 15 XE MÁY ĐIỆN)
# ==============================================================================
_CAR_PLATES = [
    "30A-112.45", "30E-245.67", "30F-378.91", "30G-412.08", "30H-529.34",
    "30K-641.22", "30L-718.50", "30M-834.19", "29A-905.61", "29D-156.78",
    "51F-204.58", "51G-319.44", "51H-482.16", "51K-593.70", "51L-627.85",
    "50E-731.92", "51A-846.03", "51D-952.14", "43A-318.92", "43C-427.65",
    "60A-429.15", "60K-518.73", "61A-624.89", "61K-735.12", "65A-819.04",
    "79A-284.56", "72A-391.47", "15A-472.88", "14A-583.29", "36A-694.10",
    "37A-715.63", "75A-826.41", "92A-937.52", "47A-148.95", "49A-259.80",
    "86A-360.74", "88A-471.66", "99A-582.33", "18A-693.27", "20A-704.18",
]

_MOTO_PLATES = [
    "29B1-124.56", "29C1-238.90", "29D1-345.12", "29E1-456.78", "29F1-567.89",
    "29G1-678.01", "29H1-789.23", "29K1-890.45", "29L1-901.67", "29M1-112.34",
    "59P1-215.43", "59T1-462.05", "59S2-573.19", "59X3-684.28", "59V2-795.36",
    "59N1-806.47", "59L2-917.58", "59K1-128.69", "59G1-239.70", "59F1-340.81",
    "43D1-308.72", "43E1-419.83", "43F1-520.94", "43G1-631.05", "43H1-742.16",
    "60B1-419.65", "60C1-528.74", "60F1-637.82", "61B1-746.91", "61C1-855.03",
    "65B1-864.50", "65C1-973.61", "79N1-523.18", "79C1-634.29", "72C1-745.30",
    "15B2-856.41", "14B1-967.52", "36B3-178.63", "37B2-289.74", "75F1-390.85",
    "92D1-401.96", "47B1-512.07", "49B1-623.18", "86B2-734.29", "99B1-845.30",
]

_EMOTO_PLATES = [
    "59MD-102.34", "59MD-214.56", "59MD-326.78", "59MD-438.90", "59MD-540.12",
    "29MD-652.34", "29MD-764.56", "29MD-876.78", "29MD-988.90", "43MD-119.25",
    "60MD-228.36", "61MD-337.47", "65MD-446.58", "79MD-555.69", "15MD-664.70",
]

_COLORS = [
    ("#f1efe7", "Trắng"),
    ("#f47265", "Đỏ"),
    ("#56b4e9", "Xanh dương"),
    ("#334155", "Đen"),
    ("#94a3b8", "Bạc / Xám"),
    ("#52c48c", "Xanh lá"),
    ("#f7c948", "Vàng"),
    ("#f59e56", "Cam"),
]


def get_sample_100_vehicles(limit: int = 100) -> List[Dict[str, Any]]:
    """Trả về danh sách tới 100 phương tiện mẫu chuẩn VN kèm cổng gợi ý & thuộc tính màu/kiểu dáng."""
    items: List[Dict[str, Any]] = []
    car_gates = ["CAM-CAR1-IN", "CAM-CAR2-IN", "CAM-EV-IN"]
    car_styles = [("Sedan", "Toyota Vios"), ("SUV", "VinFast VF8"), ("Hatchback", "Kia Morning"), ("SUV", "Hyundai Tucson")]
    moto_gates = ["CAM-A-IN", "CAM-B-IN", "CAM-C-IN", "CAM-D-IN"]
    moto_styles = [("Xe tay ga", "Honda SH"), ("Xe tay ga", "Honda Vision"), ("Xe số", "Honda Wave"), ("Xe số", "Yamaha Sirius")]

    # Trộn xen kẽ Ô tô, Xe máy và Xe máy điện để mô phỏng giờ cao điểm sinh động ngay từ những xe đầu tiên!
    max_len = max(len(_CAR_PLATES), len(_MOTO_PLATES), len(_EMOTO_PLATES))
    for i in range(max_len):
        if i < len(_CAR_PLATES):
            col_hex, col_name = _COLORS[i % len(_COLORS)]
            style, brand = car_styles[i % len(car_styles)]
            items.append({
                "plate_number": _CAR_PLATES[i],
                "vehicle_type": "CAR",
                "camera_code": car_gates[i % len(car_gates)],
                "vehicle_color": col_hex,
                "vehicle_color_name": col_name,
                "vehicle_body_style": style,
                "vehicle_brand": brand,
            })
        if i < len(_MOTO_PLATES):
            col_hex, col_name = _COLORS[(i + 2) % len(_COLORS)]
            style, brand = moto_styles[i % len(moto_styles)]
            items.append({
                "plate_number": _MOTO_PLATES[i],
                "vehicle_type": "MOTORBIKE",
                "camera_code": moto_gates[i % len(moto_gates)],
                "vehicle_color": col_hex,
                "vehicle_color_name": col_name,
                "vehicle_body_style": style,
                "vehicle_brand": brand,
            })
        if i < len(_EMOTO_PLATES):
            items.append({
                "plate_number": _EMOTO_PLATES[i],
                "vehicle_type": "E_MOTORBIKE",
                "camera_code": "CAM-EVMOTO-IN",
                "vehicle_color": "#22d3ee" if i % 2 == 0 else "#f1efe7",
                "vehicle_color_name": "Xanh dương" if i % 2 == 0 else "Trắng",
                "vehicle_body_style": "Xe máy điện",
                "vehicle_brand": "VinFast Klara / Evo200",
            })

    return items[: max(1, min(100, limit))]


def _nearest_entrance_for_zone(zone_code: str) -> str:
    if zone_code in ("EV-VIP", "EV-MOTO", "ZONE-C", "ZONE-D"):
        return "SOUTH"
    if zone_code in ("ZONE-A", "ZONE-B"):
        return "NORTH"
    if zone_code == "CAR-1":
        return "WEST"
    if zone_code == "CAR-2":
        return "EAST"
    return "SOUTH"


def compute_walking_route_from_mall(slot: ParkingSlot, start_entrance: str = "AUTO") -> Dict[str, Any]:
    """
    Tính đường đi bộ ngắn nhất từ cửa sảnh TTTM -> đại lộ đi bộ xanh -> lối đi nội khu -> đúng ô đỗ.
    Tọa độ 2D [x, z] khớp 1:1 với bản đồ 3D GRAND_RIVER_CENTER!
    """
    zone_code = slot.zone.code
    best_ent = _nearest_entrance_for_zone(zone_code)
    chosen_key = best_ent if (not start_entrance or start_entrance.upper() == "AUTO") else start_entrance.upper()
    if chosen_key not in MALL_ENTRANCES:
        chosen_key = best_ent

    ent = MALL_ENTRANCES[chosen_key]
    target_ent = MALL_ENTRANCES[best_ent]
    x, z = float(slot.pos_x), float(slot.pos_z)

    pts: List[List[float]] = []

    def _add(px: float, pz: float) -> None:
        if pts and math.hypot(pts[-1][0] - px, pts[-1][1] - pz) < 0.4:
            return
        pts.append([round(px, 2), round(pz, 2)])

    # Điểm xuất phát: cửa sảnh TTTM khách đang đứng
    _add(ent["pos"][0], ent["pos"][1])
    _add(ent["apron"][0], ent["apron"][1])

    # Nếu khách đang ở khác sảnh với khu đỗ xe -> đi theo quảng trường bao quanh TTTM tới sảnh gần khu xe nhất
    if chosen_key != best_ent:
        # Đi vòng theo hành lang quảng trường TTTM (X = ±51, Z = ±36.5) để không xuyên qua tòa nhà TTTM!
        sx, sz = ent["apron"]
        tx, tz = target_ent["apron"]
        if (chosen_key in ("SOUTH", "NORTH")) and (best_ent in ("SOUTH", "NORTH")):
            side_x = -51.0 if x < 0 else 51.0
            _add(side_x, sz)
            _add(side_x, tz)
        elif (chosen_key in ("WEST", "EAST")) and (best_ent in ("WEST", "EAST")):
            side_z = -36.5 if z < 0 else 36.5
            _add(sx, side_z)
            _add(tx, side_z)
        else:
            corner_x = sx if chosen_key in ("WEST", "EAST") else tx
            corner_z = sz if chosen_key in ("SOUTH", "NORTH") else tz
            _add(corner_x, corner_z)
        _add(tx, tz)

    # Từ sảnh gần nhất bước qua vạch ngựa vằn -> vào đúng lối đi của ô xe
    directions: List[str] = [f"Bắt đầu từ {ent['name']}."]
    if chosen_key != best_ent:
        directions.append(f"Đi dọc hành lang quảng trường TTTM vòng sang {target_ent['name']}.")

    if zone_code in ("EV-VIP", "EV-MOTO"):
        side_txt = "rẽ phải sang Khu EV-VIP (Tây Sảnh Nam)" if zone_code == "EV-VIP" else "rẽ trái sang Khu Xe máy điện (Đông Sảnh Nam)"
        _add(0.0, 47.0)
        _add(x, 47.0)
        _add(x, z)
        directions.append(f"Băng qua vạch ngựa vằn Sảnh Nam, {side_txt} tới ô {slot.slot_code}.")
    elif zone_code in ("ZONE-C", "ZONE-D"):
        aisle_z = 76.0 if z > 76.0 else 61.5
        _add(0.0, 47.0)
        _add(0.0, aisle_z)
        _add(x, aisle_z)
        _add(x, z)
        side_txt = "rẽ phải vào Khu C (Nam-Tây)" if zone_code == "ZONE-C" else "rẽ trái vào Khu D (Nam-Đông)"
        directions.append(f"Đi thẳng theo đại lộ đi bộ xanh phía Nam, {side_txt} đến đúng ô {slot.slot_code}.")
    elif zone_code in ("ZONE-A", "ZONE-B"):
        aisle_z = -69.0 if z < -70.0 else -47.0
        _add(0.0, -47.0)
        _add(0.0, aisle_z)
        _add(x, aisle_z)
        _add(x, z)
        side_txt = "rẽ trái vào Khu A (Bắc-Tây)" if zone_code == "ZONE-A" else "rẽ phải vào Khu B (Bắc-Đông)"
        directions.append(f"Băng qua vạch ngựa vằn Sảnh Bắc đi theo lối đi bộ xanh, {side_txt} tới ô {slot.slot_code}.")
    elif zone_code == "CAR-1":
        aisle_x = -82.5 if x < -82.5 else -62.5
        _add(-62.5, 0.0)
        _add(aisle_x, 0.0)
        _add(aisle_x, z)
        _add(x, z)
        side_txt = "rẽ phải về nhánh Bắc" if z < 0 else "rẽ trái về nhánh Nam"
        directions.append(f"Băng qua vạch ngựa vằn Sảnh Tây vào Khu Ô tô 1, {side_txt} tới đúng ô {slot.slot_code}.")
    else:
        aisle_x = 82.5 if x > 82.5 else 62.5
        _add(62.5, 0.0)
        _add(aisle_x, 0.0)
        _add(aisle_x, z)
        _add(x, z)
        side_txt = "rẽ trái về nhánh Bắc" if z < 0 else "rẽ phải về nhánh Nam"
        directions.append(f"Băng qua vạch ngựa vằn Sảnh Đông vào Khu Ô tô 2, {side_txt} tới đúng ô {slot.slot_code}.")

    total_dist = 0.0
    for i in range(1, len(pts)):
        total_dist += math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])

    walk_sec = max(10, int(math.ceil(total_dist / 1.25)))
    return {
        "entrance_code": chosen_key,
        "entrance_name": ent["name"],
        "recommended_entrance": best_ent,
        "recommended_entrance_name": target_ent["name"],
        "distance_m": round(total_dist, 1),
        "walk_seconds": walk_sec,
        "walk_minutes_label": f"~{max(1, round(walk_sec / 60))} phút ({round(total_dist)} m)",
        "waypoints": pts,
        "directions": directions,
    }


def find_parked_vehicles(
    db: Session,
    query_text: str,
    entrance: str = "AUTO",
) -> Dict[str, Any]:
    """
    Tra cứu xe đang gửi trong bãi theo biển số đầy đủ, 4–5 số cuối, hoặc mã vé.
    Trả về vị trí chính xác, đường đi bộ ngắn nhất từ sảnh TTTM và mã VietQR thanh toán trước.
    """
    q_clean = re.sub(r"[^A-Z0-9]", "", (query_text or "").upper())
    active_sessions = (
        db.query(ParkingSession)
        .options(
            joinedload(ParkingSession.vehicle),
            joinedload(ParkingSession.slot).joinedload(ParkingSlot.zone),
        )
        .filter(ParkingSession.status == "ACTIVE")
        .order_by(ParkingSession.entry_time.desc())
        .all()
    )

    now = datetime.now()
    matches: List[Dict[str, Any]] = []
    for sess in active_sessions:
        plate_clean = re.sub(r"[^A-Z0-9]", "", sess.plate_snapshot_in.upper())
        ticket_clean = re.sub(r"[^A-Z0-9]", "", sess.ticket_code.upper())
        slot_clean = re.sub(r"[^A-Z0-9]", "", sess.slot.slot_code.upper())
        if q_clean and (q_clean not in plate_clean and q_clean not in ticket_clean and q_clean not in slot_clean):
            continue

        duration_min, fee_vnd = calculate_parking_fee(
            db=db,
            vehicle_type=sess.vehicle.vehicle_type,
            membership_type=sess.vehicle.membership_type,
            entry_time=sess.entry_time,
            exit_time=now,
        )
        route = compute_walking_route_from_mall(sess.slot, start_entrance=entrance)
        vietqr = create_or_refresh_vietqr_intent(
            db=db,
            session_obj=sess,
            fee_amount=int(fee_vnd),
            payment_method="VIETQR",
        )
        matches.append({
            "session_id": sess.id,
            "ticket_code": sess.ticket_code,
            "plate_number": sess.plate_snapshot_in,
            "vehicle_type": sess.vehicle.vehicle_type,
            "membership_type": sess.vehicle.membership_type,
            "slot_id": sess.slot.id,
            "slot_code": sess.slot.slot_code,
            "zone_code": sess.slot.zone.code,
            "zone_name": sess.slot.zone.name,
            "floor_level": sess.slot.zone.floor_level,
            "pos_x": sess.slot.pos_x,
            "pos_z": sess.slot.pos_z,
            "is_ev_charger": sess.slot.is_ev_charger,
            "entry_time": sess.entry_time.isoformat(),
            "duration_minutes": duration_min,
            "fee_amount": fee_vnd,
            "vehicle_color": sess.vehicle_color_in,
            "vehicle_color_name": sess.vehicle_color_name_in,
            "vehicle_body_style": sess.vehicle_body_style_in,
            "vehicle_brand": sess.vehicle_brand_in,
            "entry_image_url": sess.entry_image_path,
            "walking_route": route,
            "vietqr": vietqr,
        })

    return {
        "query": query_text,
        "count": len(matches),
        "entrances": list(MALL_ENTRANCES.values()),
        "results": matches,
    }
