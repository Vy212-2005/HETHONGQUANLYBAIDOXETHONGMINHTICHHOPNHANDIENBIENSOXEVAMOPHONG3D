"""
app/services/payment_service.py
------------------------------------------------------------------------------
DỊCH VỤ THANH TOÁN VIETQR ĐỘNG CHUẨN NAPAS 247 & TÍCH HỢP WEBHOOK THẬT
Hỗ trợ 4 cổng thanh toán phổ biến tại Việt Nam:
    1. SePay  (Biến động số dư tài khoản ngân hàng thực thời gian thực)
    2. PayOS  (Cổng VietQR tự động chuẩn Casso / PayOS)
    3. VNPay  (Cổng thanh toán VNPay QR / IPN)
    4. MoMo   (Ví điện tử MoMo IPN)

Chuẩn dữ liệu QR:
    - Sinh chuỗi EMVCo / NAPAS 247 (AID A000000727, mã dịch vụ QRIBFTTA, tiền tệ 704 VND,
      số tiền chính xác Tag 54, nội dung chuyển khoản chứa mã vé Tag 62.08, mã kiểm lỗi CRC-16/CCITT-FALSE Tag 63).
    - Hỗ trợ đồng thời ảnh QuickLink VietQR chính thức & render QR trực tiếp từ chuỗi EMVCo (chạy cả khi mất mạng).
"""

from __future__ import annotations

import hashlib
import hmac
import re
import unicodedata
import uuid
from datetime import datetime
from typing import Any, Dict, Optional, Tuple
from urllib.parse import quote, urlencode

from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.database.models import (
    Camera,
    LPRRecognitionLog,
    ParkingSession,
    ParkingSlot,
    PaymentTransaction,
)
from app.services.parking_service import (
    ParkingBusinessError,
    _session_to_schema,
    calculate_parking_fee,
)


# Danh mục BIN ngân hàng Việt Nam chuẩn NAPAS phổ biến
NAPAS_BANK_DIRECTORY: Dict[str, Dict[str, str]] = {
    "970422": {"short": "MB", "name": "MB Bank (Ngân hàng Quân Đội)"},
    "970436": {"short": "VCB", "name": "Vietcombank"},
    "970407": {"short": "TCB", "name": "Techcombank"},
    "970418": {"short": "BIDV", "name": "BIDV"},
    "970415": {"short": "ICB", "name": "VietinBank"},
    "970416": {"short": "ACB", "name": "ACB"},
    "970423": {"short": "TPB", "name": "TPBank"},
    "970432": {"short": "VPB", "name": "VPBank"},
    "970405": {"short": "VBA", "name": "Agribank"},
    "970403": {"short": "STB", "name": "Sacombank"},
    "970441": {"short": "VIB", "name": "VIB"},
    "970437": {"short": "HDB", "name": "HDBank"},
    "970448": {"short": "OCB", "name": "OCB"},
    "970443": {"short": "SHB", "name": "SHB"},
}

SUPPORTED_WEBHOOK_PROVIDERS = ("SEPAY", "PAYOS", "VNPAY", "MOMO")


def _tlv(tag: str, value: str) -> str:
    """Đóng gói trường dữ liệu Tag-Length-Value chuẩn EMVCo QR."""
    return f"{tag}{len(value):02d}{value}"


def crc16_ccitt_false(payload: str) -> str:
    """
    Tính mã kiểm lỗi CRC-16/CCITT-FALSE (Poly 0x1021, Init 0xFFFF) chuẩn EMVCo / NAPAS 247.
    """
    crc = 0xFFFF
    for byte in payload.encode("utf-8"):
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return f"{crc:04X}"


def _ascii_clean(text: str, max_len: int = 50) -> str:
    """Loại bỏ dấu tiếng Việt & ký tự đặc biệt để mọi app ngân hàng & Webhook đọc chuẩn 100%."""
    nfkd = unicodedata.normalize("NFKD", text or "")
    stripped = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    stripped = stripped.replace("Đ", "D").replace("đ", "d")
    cleaned = re.sub(r"[^A-Za-z0-9 ]+", "", stripped).upper()
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:max_len]


def compact_ticket_code(ticket_code: str) -> str:
    """
    Chuyển mã vé 'GRC-20261213-155400-ABCD' -> 'GRC20261213155400ABCD'
    (bỏ dấu gạch ngang vì nhiều ngân hàng tự xóa dấu '-' trong nội dung chuyển khoản).
    """
    return re.sub(r"[^A-Za-z0-9]+", "", (ticket_code or "").upper())


def build_transfer_content(ticket_code: str, plate_number: str) -> str:
    """Sinh nội dung chuyển khoản chuẩn chứa mã vé duy nhất + biển số."""
    code = compact_ticket_code(ticket_code)
    plate_clean = re.sub(r"[^A-Za-z0-9]+", "", (plate_number or "").upper())
    return _ascii_clean(f"{code} {plate_clean}", max_len=45)


def extract_ticket_candidates(text: str) -> list[str]:
    """
    Trích xuất mã vé GRC từ nội dung chuyển khoản ngân hàng / ví điện tử.
    Hỗ trợ cả dạng có dấu gạch 'GRC-20261213-155400-ABCD' và dạng liền 'GRC20261213155400ABCD'.
    """
    if not text:
        return []
    upper = text.upper()
    found: list[str] = []
    # Dạng đầy đủ có gạch ngang: GRC-YYYYMMDD-HHMMSS-XXXX
    for m in re.findall(r"GRC-\d{8}-\d{6}-[A-Z0-9]{4}", upper):
        if m not in found:
            found.append(m)
    # Dạng viết liền không gạch: GRCYYYYMMDDHHMMSSXXXX
    for m in re.findall(r"GRC\d{14}[A-Z0-9]{4}", upper):
        hyphenated = f"GRC-{m[3:11]}-{m[11:17]}-{m[17:21]}"
        if hyphenated not in found:
            found.append(hyphenated)
        if m not in found:
            found.append(m)
    return found


def build_vietqr_emv_payload(
    bank_bin: str,
    account_no: str,
    amount: int,
    description: str,
) -> str:
    """
    Sinh chuỗi VietQR động chuẩn EMVCo / NAPAS 247 (Chuyển nhanh 24/7 đến số tài khoản).
    App ngân hàng Việt Nam quét chuỗi này sẽ tự điền đúng Ngân hàng, STK, Số tiền & Nội dung.
    """
    clean_bin = re.sub(r"\D+", "", bank_bin)[:6] or "970422"
    clean_acc = re.sub(r"\s+", "", account_no)
    clean_desc = _ascii_clean(description, max_len=50)

    beneficiary = _tlv("00", clean_bin) + _tlv("01", clean_acc)
    merchant_acct_info = (
        _tlv("00", "A000000727")  # NAPAS AID chính thức
        + _tlv("01", beneficiary)
        + _tlv("02", "QRIBFTTA")  # Chuyển nhanh NAPAS 247 đến Tài khoản
    )

    parts = [
        _tlv("00", "01"),                         # Payload Format Indicator
        _tlv("01", "12" if amount > 0 else "11"), # 12 = Dynamic QR (1 lần), 11 = Static QR
        _tlv("38", merchant_acct_info),           # Merchant Account Information (VietQR)
        _tlv("53", "704"),                        # Currency Code: 704 = VND
    ]
    if amount > 0:
        parts.append(_tlv("54", str(int(amount))))
    parts.append(_tlv("58", "VN"))                # Country Code
    if clean_desc:
        parts.append(_tlv("62", _tlv("08", clean_desc)))  # Purpose / Transfer Description

    body = "".join(parts) + "6304"
    checksum = crc16_ccitt_false(body)
    return body + checksum


def build_vietqr_image_url(
    bank_bin: str,
    account_no: str,
    amount: int,
    description: str,
    account_name: str,
) -> str:
    """Tạo URL ảnh QR chuẩn từ hệ thống QuickLink VietQR (img.vietqr.io)."""
    params = urlencode(
        {
            "amount": max(0, int(amount)),
            "addInfo": _ascii_clean(description, max_len=50),
            "accountName": _ascii_clean(account_name, max_len=50),
        },
        quote_via=quote,
    )
    return f"https://img.vietqr.io/image/{bank_bin}-{account_no}-compact2.png?{params}"


def get_payment_gateway_config() -> Dict[str, Any]:
    """Trả về thông tin tài khoản thụ hưởng & trạng thái kết nối Webhook (ẩn khóa bí mật)."""
    bank_meta = NAPAS_BANK_DIRECTORY.get(
        settings.VIETQR_BANK_BIN,
        {"short": settings.VIETQR_BANK_SHORT_NAME, "name": settings.VIETQR_BANK_SHORT_NAME},
    )
    return {
        "bank_bin": settings.VIETQR_BANK_BIN,
        "bank_short_name": settings.VIETQR_BANK_SHORT_NAME or bank_meta["short"],
        "bank_name": bank_meta["name"],
        "account_no": settings.VIETQR_ACCOUNT_NO,
        "account_name": settings.VIETQR_ACCOUNT_NAME,
        "providers": {
            "SEPAY": {
                "webhook_url": "/api/payments/webhook/sepay",
                "auth_configured": bool(settings.SEPAY_WEBHOOK_API_KEY),
            },
            "PAYOS": {
                "webhook_url": "/api/payments/webhook/payos",
                "auth_configured": bool(settings.PAYOS_CHECKSUM_KEY),
            },
            "VNPAY": {
                "webhook_url": "/api/payments/webhook/vnpay",
                "auth_configured": bool(settings.VNPAY_HASH_SECRET),
            },
            "MOMO": {
                "webhook_url": "/api/payments/webhook/momo",
                "auth_configured": bool(settings.MOMO_SECRET_KEY),
            },
        },
    }


def create_or_refresh_vietqr_intent(
    db: Session,
    session_obj: ParkingSession,
    fee_amount: int,
    payment_method: str = "VIETQR",
) -> Dict[str, Any]:
    """
    Khởi tạo (hoặc cập nhật) yêu cầu thanh toán VietQR động (PENDING) gắn với phiên gửi xe.
    Trả về đầy đủ chuỗi EMVCo NAPAS 247, ảnh QuickLink, nội dung CK và URL Webhook.
    """
    transfer_code = compact_ticket_code(session_obj.ticket_code)
    transfer_content = build_transfer_content(session_obj.ticket_code, session_obj.plate_snapshot_in)
    emv_payload = build_vietqr_emv_payload(
        bank_bin=settings.VIETQR_BANK_BIN,
        account_no=settings.VIETQR_ACCOUNT_NO,
        amount=fee_amount,
        description=transfer_content,
    )
    qr_image_url = build_vietqr_image_url(
        bank_bin=settings.VIETQR_BANK_BIN,
        account_no=settings.VIETQR_ACCOUNT_NO,
        amount=fee_amount,
        description=transfer_content,
        account_name=settings.VIETQR_ACCOUNT_NAME,
    )

    tx_ref = f"VQR-{transfer_code}"
    payment_status = "FREE" if fee_amount <= 0 else "PENDING"

    if fee_amount > 0:
        existing_paid = (
            db.query(PaymentTransaction)
            .filter(
                PaymentTransaction.session_id == session_obj.id,
                PaymentTransaction.payment_status == "PAID",
            )
            .first()
        )
        if existing_paid:
            payment_status = "PAID"
            tx_ref = existing_paid.transaction_ref
        else:
            pending_tx = (
                db.query(PaymentTransaction)
                .filter(
                    PaymentTransaction.session_id == session_obj.id,
                    PaymentTransaction.payment_status == "PENDING",
                )
                .first()
            )
            if pending_tx:
                pending_tx.amount = fee_amount
                pending_tx.payment_method = payment_method
                tx_ref = pending_tx.transaction_ref
            else:
                pending_tx = PaymentTransaction(
                    session_id=session_obj.id,
                    amount=fee_amount,
                    payment_method=payment_method,
                    payment_status="PENDING",
                    transaction_ref=tx_ref,
                    paid_at=datetime.now(),
                )
                db.add(pending_tx)
            db.commit()

    bank_meta = NAPAS_BANK_DIRECTORY.get(
        settings.VIETQR_BANK_BIN,
        {"short": settings.VIETQR_BANK_SHORT_NAME, "name": settings.VIETQR_BANK_SHORT_NAME},
    )
    return {
        "standard": "NAPAS_247_EMVCO_VIETQR",
        "bank_bin": settings.VIETQR_BANK_BIN,
        "bank_short_name": settings.VIETQR_BANK_SHORT_NAME or bank_meta["short"],
        "bank_name": bank_meta["name"],
        "account_no": settings.VIETQR_ACCOUNT_NO,
        "account_name": settings.VIETQR_ACCOUNT_NAME,
        "amount": int(fee_amount),
        "currency": "VND",
        "ticket_code": session_obj.ticket_code,
        "transfer_code": transfer_code,
        "transfer_content": transfer_content,
        "transaction_ref": tx_ref,
        "payment_status": payment_status,
        "emv_qr_payload": emv_payload,
        "qr_image_url": qr_image_url,
        "webhook_endpoints": {
            "SEPAY": "/api/payments/webhook/sepay",
            "PAYOS": "/api/payments/webhook/payos",
            "VNPAY": "/api/payments/webhook/vnpay",
            "MOMO": "/api/payments/webhook/momo",
        },
    }


def _find_active_session_by_reference(
    db: Session,
    ticket_code: Optional[str] = None,
    transfer_content: Optional[str] = None,
) -> Optional[ParkingSession]:
    """Tìm phiên gửi xe ACTIVE khớp mã vé trực tiếp hoặc trích xuất từ nội dung chuyển khoản."""
    candidates: list[str] = []
    if ticket_code:
        candidates.append(ticket_code.strip().upper())
        candidates.extend(extract_ticket_candidates(ticket_code))
    if transfer_content:
        candidates.extend(extract_ticket_candidates(transfer_content))

    base_q = (
        db.query(ParkingSession)
        .options(
            joinedload(ParkingSession.vehicle),
            joinedload(ParkingSession.slot).joinedload(ParkingSlot.zone),
        )
        .filter(ParkingSession.status == "ACTIVE")
    )

    # Ưu tiên khớp chính xác ticket_code
    for cand in candidates:
        sess = base_q.filter(ParkingSession.ticket_code == cand).first()
        if sess:
            return sess

    # Khớp theo dạng compact (bỏ dấu gạch ngang) trên các phiên đang ACTIVE
    compact_cands = {compact_ticket_code(c) for c in candidates if c}
    if compact_cands:
        for sess in base_q.all():
            if compact_ticket_code(sess.ticket_code) in compact_cands:
                return sess
    return None


def _default_exit_camera_for_zone(zone_code: str) -> str:
    mapping = {
        "CAR-1": "CAM-CAR1-OUT",
        "CAR-2": "CAM-CAR2-OUT",
        "EV-VIP": "CAM-EV-OUT",
        "EV-MOTO": "CAM-EVMOTO-OUT",
        "ZONE-A": "CAM-A-OUT",
        "ZONE-B": "CAM-B-OUT",
        "ZONE-C": "CAM-C-OUT",
        "ZONE-D": "CAM-D-OUT",
    }
    return mapping.get(zone_code, "CAM-CAR1-OUT")


def settle_webhook_payment(
    db: Session,
    provider: str,
    paid_amount: int,
    external_ref: str,
    ticket_code: Optional[str] = None,
    transfer_content: Optional[str] = None,
    camera_code: Optional[str] = None,
) -> Tuple[Any, Dict[str, Any]]:
    """
    HÀM ĐỐI SOÁT & MỞ BARRIER TỰ ĐỘNG KHI NHẬN WEBHOOK THANH TOÁN THẬT:
        1. Tìm phiên ACTIVE khớp mã vé trong nội dung chuyển khoản / orderId.
        2. Kiểm tra chống gian lận chuyển thiếu tiền (paid_amount >= expected_fee).
        3. Chốt `payment_transactions` -> PAID (lưu mã giao dịch ngân hàng/ví thật).
        4. Đóng `parking_sessions` -> COMPLETED, giải phóng `parking_slots` -> AVAILABLE.
        5. Sinh sự kiện WebSocket `VEHICLE_CHECKOUT` (auto_checkout=True) để lập tức mở Barrier 3D!
    """
    provider_upper = provider.upper()
    session_obj = _find_active_session_by_reference(
        db=db,
        ticket_code=ticket_code,
        transfer_content=transfer_content,
    )
    if not session_obj:
        raise ParkingBusinessError(
            f"Webhook {provider_upper}: Không tìm thấy phiên gửi xe đang ACTIVE khớp mã vé trong nội dung '{transfer_content or ticket_code}'.",
            status_code=404,
            error_code="PAYMENT_SESSION_NOT_FOUND",
        )

    now = datetime.now()
    duration_minutes, expected_fee = calculate_parking_fee(
        db=db,
        vehicle_type=session_obj.vehicle.vehicle_type,
        membership_type=session_obj.vehicle.membership_type,
        entry_time=session_obj.entry_time,
        exit_time=now,
    )

    if paid_amount < expected_fee:
        raise ParkingBusinessError(
            f"CẢNH BÁO THANH TOÁN THIẾU ({provider_upper}): Nhận {paid_amount:,}đ < Phí yêu cầu {expected_fee:,}đ! Giữ nguyên khóa Barrier.",
            status_code=400,
            error_code="UNDERPAID_AMOUNT",
        )

    exit_cam_code = camera_code or _default_exit_camera_for_zone(session_obj.slot.zone.code)
    camera = db.query(Camera).filter(Camera.camera_code == exit_cam_code).first()

    safe_ref = f"{provider_upper}-{re.sub(r'[^A-Za-z0-9_-]+', '', external_ref or '')[:32]}"
    if len(safe_ref) <= len(provider_upper) + 1:
        safe_ref = f"{provider_upper}-{now.strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6].upper()}"

    # Đảm bảo mã giao dịch duy nhất trong bảng payment_transactions
    if db.query(PaymentTransaction).filter(PaymentTransaction.transaction_ref == safe_ref).first():
        safe_ref = f"{safe_ref[:48]}-{uuid.uuid4().hex[:4].upper()}"

    pending_tx = (
        db.query(PaymentTransaction)
        .filter(
            PaymentTransaction.session_id == session_obj.id,
            PaymentTransaction.payment_status == "PENDING",
        )
        .first()
    )
    if pending_tx:
        pending_tx.amount = int(paid_amount)
        pending_tx.payment_method = provider_upper
        pending_tx.payment_status = "PAID"
        pending_tx.transaction_ref = safe_ref
        pending_tx.paid_at = now
    else:
        db.add(
            PaymentTransaction(
                session_id=session_obj.id,
                amount=int(paid_amount),
                payment_method=provider_upper,
                payment_status="PAID",
                transaction_ref=safe_ref,
                paid_at=now,
            )
        )

    plate_out = session_obj.plate_snapshot_in
    session_obj.exit_camera_id = camera.id if camera else None
    session_obj.plate_snapshot_out = plate_out
    session_obj.exit_confidence = 1.0
    session_obj.exit_time = now
    session_obj.duration_minutes = duration_minutes
    session_obj.fee_amount = int(expected_fee)
    session_obj.status = "COMPLETED"

    slot = session_obj.slot
    slot.status = "AVAILABLE"
    slot.updated_at = now

    db.add(
        LPRRecognitionLog(
            camera_id=camera.id if camera else None,
            session_id=session_obj.id,
            raw_ocr_text=plate_out,
            normalized_plate=plate_out,
            confidence=1.0,
            inference_ms=0.0,
            engine_used=f"WEBHOOK_{provider_upper}",
        )
    )
    db.commit()
    db.refresh(session_obj)

    ws_event = {
        "type": "VEHICLE_CHECKOUT",
        "auto_checkout": True,
        "payment_confirmed": True,
        "payment_provider": provider_upper,
        "timestamp": now.isoformat(),
        "ticket_code": session_obj.ticket_code,
        "plate_number": plate_out,
        "camera_code": exit_cam_code,
        "duration_minutes": duration_minutes,
        "fee_amount": int(expected_fee),
        "paid_amount": int(paid_amount),
        "payment_method": provider_upper,
        "transaction_ref": safe_ref,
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
            f"Webhook {provider_upper} Received: +{paid_amount:,} VNĐ · Ref {safe_ref}",
            f"Ticket Match: {session_obj.ticket_code} · Biển số {plate_out} (Khớp 100%)",
            f"Payment DB: PENDING -> PAID ({provider_upper})",
            f"Slot Released: {slot.slot_code} -> AVAILABLE",
            f"WebSocket Auto-Gate -> Xác nhận ĐÃ THANH TOÁN & Lập tức MỞ BARRIER ({exit_cam_code})!",
        ],
    }

    return _session_to_schema(session_obj), ws_event


# ==============================================================================
# XÁC THỰC CHỮ KÝ & PHÂN TÍCH PAYLOAD WEBHOOK CHUẨN CỦA 4 CỔNG THANH TOÁN VN
# ==============================================================================

def verify_and_parse_sepay_webhook(
    payload: Dict[str, Any],
    authorization_header: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Chuẩn SePay Webhook (https://docs.sepay.vn/tich-hop-webhooks.html):
    Header: Authorization: Apikey <SEPAY_WEBHOOK_API_KEY>
    Body: { "transferType": "in", "transferAmount": 40000, "content": "GRC2026...", "referenceCode": "FT24..." }
    """
    if settings.SEPAY_WEBHOOK_API_KEY:
        expected = f"Apikey {settings.SEPAY_WEBHOOK_API_KEY}"
        if (authorization_header or "").strip() != expected:
            raise ParkingBusinessError(
                "SePay Webhook: Sai hoặc thiếu header Authorization Apikey.",
                status_code=401,
                error_code="INVALID_WEBHOOK_AUTH",
            )

    transfer_type = str(payload.get("transferType", "in")).lower()
    if transfer_type != "in":
        raise ParkingBusinessError("SePay Webhook: Bỏ qua giao dịch tiền ra (out).", status_code=400, error_code="IGNORED_OUTGOING")

    amount = int(payload.get("transferAmount") or payload.get("amount") or 0)
    content = str(payload.get("content") or payload.get("description") or "")
    ref = str(payload.get("referenceCode") or payload.get("id") or "")
    return {
        "provider": "SEPAY",
        "paid_amount": amount,
        "transfer_content": content,
        "ticket_code": payload.get("code"),
        "external_ref": ref,
    }


def compute_payos_signature(data_obj: Dict[str, Any], checksum_key: str) -> str:
    """Tính chữ ký HMAC-SHA256 chuẩn PayOS trên đối tượng `data` sắp xếp theo khóa alphabet."""
    sorted_items = sorted(data_obj.items(), key=lambda kv: kv[0])
    raw = "&".join(f"{k}={'' if v is None else v}" for k, v in sorted_items)
    return hmac.new(checksum_key.encode("utf-8"), raw.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_and_parse_payos_webhook(payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Chuẩn PayOS Webhook (https://payos.vn/docs/api/):
    Body: { "code": "00", "success": true, "data": { "amount": 40000, "description": "GRC...", "reference": "..." }, "signature": "..." }
    """
    data_obj = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    if settings.PAYOS_CHECKSUM_KEY:
        provided_sig = str(payload.get("signature") or "").lower()
        expected_sig = compute_payos_signature(data_obj, settings.PAYOS_CHECKSUM_KEY).lower()
        if not provided_sig or not hmac.compare_digest(provided_sig, expected_sig):
            raise ParkingBusinessError(
                "PayOS Webhook: Chữ ký HMAC-SHA256 không hợp lệ.",
                status_code=401,
                error_code="INVALID_WEBHOOK_SIGNATURE",
            )

    code = str(payload.get("code", "00"))
    if code != "00":
        raise ParkingBusinessError(f"PayOS Webhook: Giao dịch không thành công (code={code}).", status_code=400, error_code="PAYMENT_FAILED")

    amount = int(data_obj.get("amount") or 0)
    desc = str(data_obj.get("description") or "")
    ref = str(data_obj.get("reference") or data_obj.get("orderCode") or "")
    return {
        "provider": "PAYOS",
        "paid_amount": amount,
        "transfer_content": desc,
        "ticket_code": str(data_obj.get("ticket_code") or ""),
        "external_ref": ref,
    }


def compute_vnpay_secure_hash(params: Dict[str, Any], hash_secret: str) -> str:
    """Tính chữ ký HMAC-SHA512 chuẩn VNPay IPN."""
    filtered = sorted(
        (k, str(v))
        for k, v in params.items()
        if k not in ("vnp_SecureHash", "vnp_SecureHashType") and v not in (None, "")
    )
    query_str = urlencode(filtered)
    return hmac.new(hash_secret.encode("utf-8"), query_str.encode("utf-8"), hashlib.sha512).hexdigest()


def verify_and_parse_vnpay_webhook(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Chuẩn VNPay IPN:
    Params: vnp_ResponseCode="00", vnp_Amount=4000000 (nhân 100), vnp_TxnRef="GRC...", vnp_OrderInfo="...", vnp_TransactionNo="..."
    """
    if settings.VNPAY_HASH_SECRET:
        provided_hash = str(params.get("vnp_SecureHash") or "").lower()
        expected_hash = compute_vnpay_secure_hash(params, settings.VNPAY_HASH_SECRET).lower()
        if not provided_hash or not hmac.compare_digest(provided_hash, expected_hash):
            raise ParkingBusinessError(
                "VNPay IPN: Chữ ký HMAC-SHA512 (vnp_SecureHash) không hợp lệ.",
                status_code=401,
                error_code="INVALID_WEBHOOK_SIGNATURE",
            )

    rsp_code = str(params.get("vnp_ResponseCode", "00"))
    if rsp_code != "00":
        raise ParkingBusinessError(f"VNPay IPN: Giao dịch thất bại (vnp_ResponseCode={rsp_code}).", status_code=400, error_code="PAYMENT_FAILED")

    raw_amt = int(params.get("vnp_Amount") or 0)
    # VNPay luôn truyền vnp_Amount = số tiền VNĐ * 100
    paid_vnd = raw_amt // 100 if raw_amt >= 100 else raw_amt
    order_info = str(params.get("vnp_OrderInfo") or "")
    txn_ref = str(params.get("vnp_TxnRef") or "")
    trans_no = str(params.get("vnp_TransactionNo") or txn_ref)
    return {
        "provider": "VNPAY",
        "paid_amount": paid_vnd,
        "transfer_content": f"{txn_ref} {order_info}".strip(),
        "ticket_code": txn_ref if txn_ref.startswith("GRC") else None,
        "external_ref": trans_no,
    }


def compute_momo_signature(payload: Dict[str, Any], secret_key: str) -> str:
    """Tính chữ ký HMAC-SHA256 chuẩn MoMo IPN v2."""
    raw = (
        f"accessKey={payload.get('accessKey', '')}"
        f"&amount={payload.get('amount', '')}"
        f"&extraData={payload.get('extraData', '')}"
        f"&message={payload.get('message', '')}"
        f"&orderId={payload.get('orderId', '')}"
        f"&orderInfo={payload.get('orderInfo', '')}"
        f"&orderType={payload.get('orderType', '')}"
        f"&partnerCode={payload.get('partnerCode', '')}"
        f"&payType={payload.get('payType', '')}"
        f"&requestId={payload.get('requestId', '')}"
        f"&responseTime={payload.get('responseTime', '')}"
        f"&resultCode={payload.get('resultCode', '')}"
        f"&transId={payload.get('transId', '')}"
    )
    return hmac.new(secret_key.encode("utf-8"), raw.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_and_parse_momo_webhook(payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Chuẩn MoMo IPN v2:
    Body: { "resultCode": 0, "amount": 40000, "orderId": "GRC-...", "orderInfo": "...", "transId": "4123456" }
    """
    if settings.MOMO_SECRET_KEY:
        provided_sig = str(payload.get("signature") or "").lower()
        expected_sig = compute_momo_signature(payload, settings.MOMO_SECRET_KEY).lower()
        if not provided_sig or not hmac.compare_digest(provided_sig, expected_sig):
            raise ParkingBusinessError(
                "MoMo IPN: Chữ ký HMAC-SHA256 không hợp lệ.",
                status_code=401,
                error_code="INVALID_WEBHOOK_SIGNATURE",
            )

    result_code = int(payload.get("resultCode", 0))
    if result_code != 0:
        raise ParkingBusinessError(f"MoMo IPN: Giao dịch không thành công (resultCode={result_code}).", status_code=400, error_code="PAYMENT_FAILED")

    amount = int(payload.get("amount") or 0)
    order_id = str(payload.get("orderId") or "")
    order_info = str(payload.get("orderInfo") or "")
    trans_id = str(payload.get("transId") or order_id)
    return {
        "provider": "MOMO",
        "paid_amount": amount,
        "transfer_content": f"{order_id} {order_info}".strip(),
        "ticket_code": order_id if order_id.startswith("GRC") else None,
        "external_ref": trans_id,
    }
