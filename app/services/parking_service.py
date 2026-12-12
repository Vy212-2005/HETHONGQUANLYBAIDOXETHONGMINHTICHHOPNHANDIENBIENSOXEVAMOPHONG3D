"""
app/services/parking_service.py
------------------------------------------------------------------------------
TẦNG NGHIỆP VỤ TRUNG TÂM (BUSINESS LOGIC LAYER).
Mọi thay đổi dữ liệu đều đi qua đây để đảm bảo toàn vẹn giao dịch (ACID Transaction)
và trả về sự kiện chuẩn để phát tán ngay lập tức sang mô phỏng 3D qua WebSocket.
"""

from __future__ import annotations

import math
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.ai.lpr_engine import normalize_vn_plate
from app.database.models import (
    Camera,
    LPRRecognitionLog,
    ParkingSession,
    ParkingSlot,
    ParkingZone,
    PaymentTransaction,
    PricingRule,
    Vehicle,
)
from app.schemas.parking import (
    CheckInRequest,
    CheckOutRequest,
    DashboardStatsResponse,
    SessionResponse,
    Slot3DResponse,
)


class ParkingBusinessError(Exception):
    """Ngoại lệ nghiệp vụ bãi xe (được tầng API chuyển thành HTTP 400/403/404/409)."""

    def __init__(self, message: str, status_code: int = 400, error_code: str = "BUSINESS_ERROR"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code


def _clean_plate_input(plate: str) -> str:
    """Chuẩn hóa nhẹ biển số nhập tay hoặc từ AI để tránh sai khác dấu cách/chữ thường."""
    normalized, is_vn = normalize_vn_plate(plate)
    if is_vn:
        return normalized
    return plate.strip().upper().replace(" ", "")


def calculate_parking_fee(
    db: Session,
    vehicle_type: str,
    membership_type: str,
    entry_time: datetime,
    exit_time: datetime,
) -> Tuple[int, int]:
    """
    Tính thời lượng gửi (phút) và tiền phí gửi xe (VNĐ) theo bảng `pricing_rules`.

    LOGIC TÍNH PHÍ:
        1. Nếu xe là vé tháng (MONTHLY) hoặc VIP -> Miễn phí từng lượt (0 VNĐ).
        2. Nếu thời gian gửi <= free_grace_minutes (VD: 15 phút) -> Miễn phí (0 VNĐ).
        3. Nếu <= first_block_minutes -> Tính first_block_fee.
        4. Vượt block đầu -> Cộng lũy tiến từng extra_block, áp dụng trần daily_max_fee / ngày.
    """
    duration_seconds = max(0.0, (exit_time - entry_time).total_seconds())
    duration_minutes = max(1, math.ceil(duration_seconds / 60.0))

    if membership_type in ("MONTHLY", "VIP"):
        return duration_minutes, 0

    rule = (
        db.query(PricingRule)
        .filter(PricingRule.vehicle_type == vehicle_type, PricingRule.is_active.is_(True))
        .first()
    )
    if not rule:
        # Dự phòng nếu chưa cấu hình bảng giá
        return duration_minutes, 20000

    if duration_minutes <= rule.free_grace_minutes:
        return duration_minutes, 0

    # Chia theo ngày (24h = 1440 phút) để áp dụng trần giá ngày hợp lý
    full_days = duration_minutes // 1440
    rem_minutes = duration_minutes % 1440

    rem_fee = 0
    if rem_minutes > 0:
        if rem_minutes <= rule.first_block_minutes:
            rem_fee = rule.first_block_fee
        else:
            extra_mins = rem_minutes - rule.first_block_minutes
            extra_blocks = math.ceil(extra_mins / max(1, rule.extra_block_minutes))
            rem_fee = rule.first_block_fee + extra_blocks * rule.extra_block_fee
        rem_fee = min(rem_fee, rule.daily_max_fee)

    total_fee = full_days * rule.daily_max_fee + rem_fee
    return duration_minutes, int(total_fee)


def _session_to_schema(session: ParkingSession) -> SessionResponse:
    return SessionResponse(
        id=session.id,
        ticket_code=session.ticket_code,
        plate_snapshot_in=session.plate_snapshot_in,
        plate_snapshot_out=session.plate_snapshot_out,
        slot_code=session.slot.slot_code,
        zone_code=session.slot.zone.code,
        vehicle_type=session.vehicle.vehicle_type,
        membership_type=session.vehicle.membership_type,
        entry_time=session.entry_time,
        exit_time=session.exit_time,
        duration_minutes=session.duration_minutes,
        fee_amount=session.fee_amount,
        status=session.status,
        entry_confidence=session.entry_confidence,
        entry_image_url=session.entry_image_path,
        exit_image_url=session.exit_image_path,
    )


def get_all_slots_3d(db: Session) -> List[Slot3DResponse]:
    """Lấy toàn bộ ô đỗ kèm tọa độ 3D và thông tin xe đang đỗ (nếu có) để dựng cảnh 3D."""
    slots = (
        db.query(ParkingSlot)
        .options(joinedload(ParkingSlot.zone))
        .order_by(ParkingSlot.slot_code.asc())
        .all()
    )
    active_sessions = (
        db.query(ParkingSession)
        .options(joinedload(ParkingSession.vehicle))
        .filter(ParkingSession.status == "ACTIVE")
        .all()
    )
    active_by_slot = {s.slot_id: s for s in active_sessions}

    result: List[Slot3DResponse] = []
    for slot in slots:
        sess = active_by_slot.get(slot.id)
        result.append(
            Slot3DResponse(
                id=slot.id,
                slot_code=slot.slot_code,
                zone_code=slot.zone.code,
                zone_name=slot.zone.name,
                floor_level=slot.zone.floor_level,
                vehicle_type_allowed=slot.zone.vehicle_type_allowed,
                status=slot.status,
                pos_x=slot.pos_x,
                pos_y=slot.pos_y,
                pos_z=slot.pos_z,
                rot_y=slot.rot_y,
                is_ev_charger=slot.is_ev_charger,
                active_plate=sess.plate_snapshot_in if sess else None,
                active_ticket=sess.ticket_code if sess else None,
                active_vehicle_type=sess.vehicle.vehicle_type if sess else None,
                entry_time=sess.entry_time if sess else None,
            )
        )
    return result


def process_checkin(db: Session, payload: CheckInRequest) -> Tuple[SessionResponse, Dict[str, Any]]:
    """
    LUỒNG DỮ LIỆU CHECK-IN (XE VÀO BÃI):
        [BƯỚC 1] Chuẩn hóa biển số & tìm Camera cổng vào.
        [BƯỚC 2] Tìm hoặc tạo mới bản ghi trong bảng `vehicles`. Kiểm tra BLACKLIST.
        [BƯỚC 3] Kiểm tra xe có đang gửi trong bãi (phiên ACTIVE) không -> tránh trùng lặp.
        [BƯỚC 4] Tìm ô đỗ AVAILABLE tối ưu (ưu tiên khu VIP cho xe VIP, khớp loại xe).
        [BƯỚC 5] Cập nhật `parking_slots` -> OCCUPIED, tạo `parking_sessions` & `lpr_recognition_logs`.
        [BƯỚC 6] Commit DB và tạo gói tin sự kiện WebSocket để cập nhật 3D Digital Twin.
    """
    plate = _clean_plate_input(payload.plate_number)
    camera = db.query(Camera).filter(Camera.camera_code == payload.camera_code).first()

    # [BƯỚC 2] Tra cứu hoặc tạo mới phương tiện
    vehicle = db.query(Vehicle).filter(Vehicle.plate_number == plate).first()
    if not vehicle:
        vehicle = Vehicle(
            plate_number=plate,
            vehicle_type=payload.vehicle_type,
            membership_type="GUEST",
        )
        db.add(vehicle)
        db.flush()

    # Chặn ngay nếu xe nằm trong danh sách đen (BLACKLIST)
    if vehicle.membership_type == "BLACKLIST":
        db.add(
            LPRRecognitionLog(
                camera_id=camera.id if camera else None,
                raw_ocr_text=payload.raw_ocr_text or payload.plate_number,
                normalized_plate=plate,
                confidence=payload.confidence,
                inference_ms=payload.inference_ms,
                image_path=payload.entry_image_path,
                engine_used=payload.engine_used,
            )
        )
        db.commit()
        raise ParkingBusinessError(
            f"CẢNH BÁO AN NINH: Xe biển số {plate} thuộc danh sách BLACKLIST! Từ chối mở cổng.",
            status_code=403,
            error_code="BLACKLIST_VEHICLE",
        )

    # [BƯỚC 3] Chống tạo 2 phiên ACTIVE cho cùng 1 xe
    existing_active = (
        db.query(ParkingSession)
        .options(joinedload(ParkingSession.slot))
        .filter(ParkingSession.vehicle_id == vehicle.id, ParkingSession.status == "ACTIVE")
        .first()
    )
    if existing_active:
        raise ParkingBusinessError(
            f"Xe {plate} hiện đang đỗ tại ô {existing_active.slot.slot_code} (Mã vé: {existing_active.ticket_code}).",
            status_code=409,
            error_code="ALREADY_PARKED",
        )

    # [BƯỚC 4] Chọn ô đỗ trống tối ưu
    selected_slot: Optional[ParkingSlot] = None
    if payload.preferred_slot_code:
        candidate = (
            db.query(ParkingSlot)
            .options(joinedload(ParkingSlot.zone))
            .filter(ParkingSlot.slot_code == payload.preferred_slot_code.upper())
            .first()
        )
        if not candidate:
            raise ParkingBusinessError(f"Không tồn tại ô đỗ {payload.preferred_slot_code}.", status_code=404)
        if candidate.status != "AVAILABLE":
            raise ParkingBusinessError(f"Ô đỗ {candidate.slot_code} hiện không trống ({candidate.status}).", status_code=409)
        selected_slot = candidate
    else:
        # Ưu tiên khu EV-VIP cho thành viên VIP
        if vehicle.membership_type == "VIP" and vehicle.vehicle_type == "CAR":
            selected_slot = (
                db.query(ParkingSlot)
                .join(ParkingZone)
                .options(joinedload(ParkingSlot.zone))
                .filter(ParkingZone.code.in_(["EV-VIP", "B1-VIP"]), ParkingSlot.status == "AVAILABLE")
                .order_by(ParkingSlot.slot_code.asc())
                .first()
            )
        # Nếu không phải VIP hoặc khu EV-VIP đã hết, chọn ô trống khớp loại xe (ưu tiên tầng thấp P1 -> P2 -> P3)
        if not selected_slot:
            selected_slot = (
                db.query(ParkingSlot)
                .join(ParkingZone)
                .options(joinedload(ParkingSlot.zone))
                .filter(
                    ParkingZone.vehicle_type_allowed == vehicle.vehicle_type,
                    ParkingZone.code != "EV-VIP",
                    ParkingSlot.status == "AVAILABLE",
                )
                .order_by(ParkingSlot.pos_y.asc(), ParkingSlot.slot_code.asc())
                .first()
            )

    if not selected_slot:
        raise ParkingBusinessError(
            f"Bãi đỗ xe đã hết chỗ trống cho loại phương tiện {vehicle.vehicle_type}!",
            status_code=409,
            error_code="PARKING_FULL",
        )

    # [BƯỚC 5] Ghi dữ liệu vào 3 bảng liên kết trong cùng 1 transaction
    now = datetime.now()
    ticket_code = f"GRC-{now.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4].upper()}"

    selected_slot.status = "OCCUPIED"
    selected_slot.updated_at = now

    session_obj = ParkingSession(
        ticket_code=ticket_code,
        vehicle_id=vehicle.id,
        slot_id=selected_slot.id,
        entry_camera_id=camera.id if camera else None,
        plate_snapshot_in=plate,
        entry_image_path=payload.entry_image_path,
        entry_confidence=payload.confidence,
        entry_time=now,
        status="ACTIVE",
    )
    db.add(session_obj)
    db.flush()

    db.add(
        LPRRecognitionLog(
            camera_id=camera.id if camera else None,
            session_id=session_obj.id,
            raw_ocr_text=payload.raw_ocr_text or payload.plate_number,
            normalized_plate=plate,
            confidence=payload.confidence,
            inference_ms=payload.inference_ms,
            image_path=payload.entry_image_path,
            engine_used=payload.engine_used,
        )
    )
    db.commit()
    db.refresh(session_obj)

    # [BƯỚC 6] Đóng gói sự kiện realtime cho mô phỏng 3D GRAND_RIVER_CENTER
    ws_event = {
        "type": "VEHICLE_CHECKIN",
        "timestamp": now.isoformat(),
        "ticket_code": ticket_code,
        "plate_number": plate,
        "vehicle_type": vehicle.vehicle_type,
        "membership_type": vehicle.membership_type,
        "camera_code": payload.camera_code,
        "slot": {
            "id": selected_slot.id,
            "slot_code": selected_slot.slot_code,
            "zone_code": selected_slot.zone.code,
            "floor_level": selected_slot.zone.floor_level,
            "status": selected_slot.status,
            "pos_x": selected_slot.pos_x,
            "pos_y": selected_slot.pos_y,
            "pos_z": selected_slot.pos_z,
            "rot_y": selected_slot.rot_y,
        },
        "data_flow_trace": [
            f"1. Input ({payload.engine_used}): {plate} (conf={payload.confidence:.2f})",
            f"2. Vehicle DB: #{vehicle.id} ({vehicle.membership_type})",
            f"3. Slot Allocator: {selected_slot.slot_code} ({selected_slot.pos_x:.1f}, {selected_slot.pos_y:.1f}, {selected_slot.pos_z:.1f})",
            f"4. Session Created: {ticket_code}",
            "5. WebSocket Push -> 3D Digital Twin (Mở Barrier & Xe vào ô)",
        ],
    }

    return _session_to_schema(session_obj), ws_event


def process_checkout(db: Session, payload: CheckOutRequest) -> Tuple[SessionResponse, Dict[str, Any]]:
    """
    LUỒNG DỮ LIỆU CHECK-OUT (XE RA KHỎI BÃI):
        [BƯỚC 1] Tìm phiên ACTIVE theo mã vé hoặc biển số xe.
        [BƯỚC 2] Đối chiếu biển số lúc ra khớp với biển số lúc vào.
        [BƯỚC 3] Tính thời lượng gửi và tiền phí theo bảng `pricing_rules`.
        [BƯỚC 4] Tạo bản ghi thanh toán `payment_transactions` (PAID).
        [BƯỚC 5] Giải phóng ô đỗ (`parking_slots` -> AVAILABLE), đóng phiên (`COMPLETED`).
        [BƯỚC 6] Commit DB và gửi sự kiện WebSocket giải phóng xe 3D + mở Barrier cổng ra.
    """
    if not payload.plate_number and not payload.ticket_code:
        raise ParkingBusinessError("Cần cung cấp biển số xe hoặc mã vé để Check-out.", status_code=400)

    camera = db.query(Camera).filter(Camera.camera_code == payload.camera_code).first()

    query = (
        db.query(ParkingSession)
        .options(
            joinedload(ParkingSession.vehicle),
            joinedload(ParkingSession.slot).joinedload(ParkingSlot.zone),
        )
        .filter(ParkingSession.status == "ACTIVE")
    )

    clean_plate = _clean_plate_input(payload.plate_number) if payload.plate_number else None
    if payload.ticket_code:
        session_obj = query.filter(ParkingSession.ticket_code == payload.ticket_code.strip()).first()
    else:
        session_obj = query.filter(ParkingSession.plate_snapshot_in == clean_plate).first()

    if not session_obj:
        target = payload.ticket_code or clean_plate
        raise ParkingBusinessError(
            f"Không tìm thấy xe đang gửi trong bãi khớp với '{target}'.",
            status_code=404,
            error_code="SESSION_NOT_FOUND",
        )

    # [BƯỚC 2] Đối chiếu an ninh biển số vào vs ra nếu có cả mã vé lẫn biển số
    plate_out = clean_plate or session_obj.plate_snapshot_in
    if clean_plate and clean_plate != session_obj.plate_snapshot_in:
        raise ParkingBusinessError(
            f"CẢNH BÁO SAI LỆCH BIỂN SỐ! Lúc vào: {session_obj.plate_snapshot_in} ≠ Lúc ra: {clean_plate}.",
            status_code=409,
            error_code="PLATE_MISMATCH",
        )

    # [BƯỚC 3] Tính phí gửi xe
    now = datetime.now()
    duration_minutes, fee_amount = calculate_parking_fee(
        db=db,
        vehicle_type=session_obj.vehicle.vehicle_type,
        membership_type=session_obj.vehicle.membership_type,
        entry_time=session_obj.entry_time,
        exit_time=now,
    )

    # [BƯỚC 4 & 5] Ghi thanh toán, giải phóng ô đỗ và hoàn tất phiên
    pay_method = "MONTHLY_PASS" if session_obj.vehicle.membership_type in ("MONTHLY", "VIP") else payload.payment_method
    tx_ref = f"PAY-{now.strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6].upper()}"

    payment = PaymentTransaction(
        session_id=session_obj.id,
        amount=fee_amount,
        payment_method=pay_method,
        payment_status="PAID",
        transaction_ref=tx_ref,
        paid_at=now,
    )
    db.add(payment)

    session_obj.exit_camera_id = camera.id if camera else None
    session_obj.plate_snapshot_out = plate_out
    session_obj.exit_image_path = payload.exit_image_path
    session_obj.exit_confidence = payload.confidence
    session_obj.exit_time = now
    session_obj.duration_minutes = duration_minutes
    session_obj.fee_amount = fee_amount
    session_obj.status = "COMPLETED"

    slot = session_obj.slot
    slot.status = "AVAILABLE"
    slot.updated_at = now

    db.add(
        LPRRecognitionLog(
            camera_id=camera.id if camera else None,
            session_id=session_obj.id,
            raw_ocr_text=payload.raw_ocr_text or plate_out,
            normalized_plate=plate_out,
            confidence=payload.confidence,
            inference_ms=payload.inference_ms,
            image_path=payload.exit_image_path,
            engine_used=payload.engine_used,
        )
    )
    db.commit()
    db.refresh(session_obj)

    ws_event = {
        "type": "VEHICLE_CHECKOUT",
        "timestamp": now.isoformat(),
        "ticket_code": session_obj.ticket_code,
        "plate_number": plate_out,
        "camera_code": payload.camera_code,
        "duration_minutes": duration_minutes,
        "fee_amount": fee_amount,
        "payment_method": pay_method,
        "transaction_ref": tx_ref,
        "slot": {
            "id": slot.id,
            "slot_code": slot.slot_code,
            "zone_code": slot.zone.code,
            "floor_level": slot.zone.floor_level,
            "status": slot.status,
            "pos_x": slot.pos_x,
            "pos_y": slot.pos_y,
            "pos_z": slot.pos_z,
            "rot_y": slot.rot_y,
        },
        "data_flow_trace": [
            f"1. Exit Verify: {plate_out} khớp phiên {session_obj.ticket_code}",
            f"2. Fee Engine: {duration_minutes} phút -> {fee_amount:,} VNĐ ({pay_method})",
            f"3. Payment DB: {tx_ref} (PAID)",
            f"4. Slot Released: {slot.slot_code} -> AVAILABLE",
            "5. WebSocket Push -> 3D Digital Twin (Xe rời ô & Mở Barrier cổng ra)",
        ],
    }

    return _session_to_schema(session_obj), ws_event


def get_dashboard_stats(db: Session) -> DashboardStatsResponse:
    """Tổng hợp số liệu KPI thời gian thực từ Database."""
    total_slots = db.query(ParkingSlot).count()
    available_slots = db.query(ParkingSlot).filter(ParkingSlot.status == "AVAILABLE").count()
    occupied_slots = db.query(ParkingSlot).filter(ParkingSlot.status == "OCCUPIED").count()
    reserved_slots = db.query(ParkingSlot).filter(ParkingSlot.status == "RESERVED").count()
    maintenance_slots = db.query(ParkingSlot).filter(ParkingSlot.status == "MAINTENANCE").count()

    occupancy_rate = round((occupied_slots / total_slots) * 100.0, 1) if total_slots > 0 else 0.0
    active_sessions = db.query(ParkingSession).filter(ParkingSession.status == "ACTIVE").count()

    today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    today_checkins = db.query(ParkingSession).filter(ParkingSession.entry_time >= today_start).count()
    today_checkouts = (
        db.query(ParkingSession)
        .filter(ParkingSession.status == "COMPLETED", ParkingSession.exit_time >= today_start)
        .count()
    )
    today_revenue = (
        db.query(func.coalesce(func.sum(PaymentTransaction.amount), 0))
        .filter(PaymentTransaction.payment_status == "PAID", PaymentTransaction.paid_at >= today_start)
        .scalar()
        or 0
    )

    avg_conf = db.query(func.coalesce(func.avg(LPRRecognitionLog.confidence), 0.0)).scalar() or 0.0
    avg_ms = db.query(func.coalesce(func.avg(LPRRecognitionLog.inference_ms), 0.0)).scalar() or 0.0

    return DashboardStatsResponse(
        total_slots=total_slots,
        available_slots=available_slots,
        occupied_slots=occupied_slots,
        reserved_slots=reserved_slots,
        maintenance_slots=maintenance_slots,
        occupancy_rate_percent=occupancy_rate,
        active_sessions_count=active_sessions,
        today_checkins=today_checkins,
        today_checkouts=today_checkouts,
        today_revenue_vnd=int(today_revenue),
        avg_lpr_confidence=round(float(avg_conf), 3),
        avg_lpr_inference_ms=round(float(avg_ms), 1),
    )
