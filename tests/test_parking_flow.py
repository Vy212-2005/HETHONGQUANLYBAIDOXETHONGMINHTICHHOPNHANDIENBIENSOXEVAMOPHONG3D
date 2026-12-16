"""
tests/test_parking_flow.py
------------------------------------------------------------------------------
Bộ kiểm thử tự động xác minh toàn bộ luồng dữ liệu End-to-End:
    1. Chuẩn hóa biển số xe Việt Nam (Ô tô 1/2 dòng, xe máy, sửa lỗi OCR O->0, I->1)
    2. Phát hiện ô đỗ trống/có xe theo ROI Polygon (CNRPark/PKLot)
    3. Công thức tính phí gửi xe (miễn phí 15p đầu, lũy tiến theo giờ, vé tháng/VIP = 0đ)
    4. Luồng Check-in -> Phân bổ ô (VIP ưu tiên khu B1-VIP) -> Chặn trùng xe -> Chặn BLACKLIST
    5. Luồng Check-out -> Đối chiếu biển số -> PaymentTransaction -> Giải phóng ô -> LPR Audit Log
    6. Dịch vụ dò tìm mô hình 3D GRAND_RIVER_CENTER & cập nhật tọa độ ô đỗ 3D
"""

from datetime import datetime, timedelta
import cv2
import numpy as np
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai.lpr_engine import normalize_vn_plate
from app.ai.slot_detector import analyze_overhead_slots_from_image, evaluate_slot_occupancy
from app.ai.vehicle_vision import (
    classify_vehicle_attributes,
    compare_face_embeddings,
    compare_vehicle_attributes,
    extract_driver_face_snapshot,
)
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from app.api.routes import (
    api_ai_status,
    api_auth_login,
    api_auth_register,
    api_checkout_verify,
    api_demo_sample_plates,
    api_find_my_car,
    api_get_model_info,
    api_get_slots,
    api_get_stats,
    api_list_demo_images,
    api_parking_heatmap,
    api_payment_status,
    api_sessions_timeline,
)
from app.config import settings
from app.database.connection import Base
from app.database.models import LPRRecognitionLog, ParkingSession, ParkingSlot, PaymentTransaction, User
from app.schemas.parking import (
    CheckInRequest,
    CheckOutRequest,
    LoginRequest,
    RegisterCustomerRequest,
)
from app.services.auth_service import decode_access_token, get_current_user, require_roles
from app.services.parking_service import (
    ParkingBusinessError,
    calculate_parking_fee,
    get_dashboard_stats,
    preview_checkout_verification,
    process_checkin,
    process_checkout,
)
from app.services.payment_service import (
    build_transfer_content,
    build_vietqr_emv_payload,
    compact_ticket_code,
    compute_momo_signature,
    compute_payos_signature,
    compute_vnpay_secure_hash,
    crc16_ccitt_false,
    extract_ticket_candidates,
    settle_webhook_payment,
    verify_and_parse_momo_webhook,
    verify_and_parse_payos_webhook,
    verify_and_parse_sepay_webhook,
    verify_and_parse_vnpay_webhook,
)
from scripts.seed_database import seed_all


TEST_ENGINE = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=TEST_ENGINE)


@pytest.fixture
def db_session():
    Base.metadata.drop_all(bind=TEST_ENGINE)
    Base.metadata.create_all(bind=TEST_ENGINE)
    db = TestSessionLocal()
    seed_all(db)
    try:
        yield db
    finally:
        db.close()


def test_vn_plate_normalization():
    plate, ok = normalize_vn_plate("30A 12345")
    assert ok is True
    assert plate == "30A-123.45"

    # Sửa lỗi OCR phổ biến: I->1 ở đầu, O->0 ở đuôi
    plate2, ok2 = normalize_vn_plate("5IG 8888O")
    assert ok2 is True
    assert plate2 == "51G-888.80"

    # Biển xe máy 2 dòng 9 ký tự
    plate3, ok3 = normalize_vn_plate("29B1 67890")
    assert ok3 is True
    assert plate3 == "29B1-678.90"


def test_slot_roi_occupancy_detector():
    rois = {
        "A-01": [(0, 0), (100, 0), (100, 100), (0, 100)],
        "A-02": [(120, 0), (220, 0), (220, 100), (120, 100)],
    }
    vehicle_boxes = [(20, 20, 80, 80)]  # Tâm (50, 50) nằm trong A-01
    status_map = evaluate_slot_occupancy(vehicle_boxes, rois)
    assert status_map == {"A-01": "OCCUPIED", "A-02": "AVAILABLE"}


def test_fee_calculation_logic(db_session):
    now = datetime.now()

    # 1. Miễn phí trong 15 phút đầu (grace period)
    mins, fee = calculate_parking_fee(db_session, "CAR", "GUEST", now - timedelta(minutes=10), now)
    assert mins == 10 and fee == 0

    # 2. Gửi 2.5 giờ -> Block đầu (60p = 25k) + 2 block thêm (15k * 2) = 55k
    mins, fee = calculate_parking_fee(db_session, "CAR", "GUEST", now - timedelta(minutes=150), now)
    assert mins == 150 and fee == 55000

    # 3. Xe VIP / Vé tháng luôn miễn phí từng lượt
    _, fee_vip = calculate_parking_fee(db_session, "CAR", "VIP", now - timedelta(hours=5), now)
    assert fee_vip == 0

    # 4. Xe máy điện (E_MOTORBIKE): gửi 2 giờ -> Block đầu (240p = 6.000đ)
    mins_em, fee_em = calculate_parking_fee(db_session, "E_MOTORBIKE", "GUEST", now - timedelta(hours=2), now)
    assert mins_em == 120 and fee_em == 6000


def test_full_checkin_checkout_security_and_audit(db_session):
    # 1. Kiểm tra đủ 316 ô đỗ: 4 Khu Xe máy A-D (192 ô) + 2 Khu Ô tô riêng (96 ô) + 8 EV-VIP + 20 Xe máy điện EV-MOTO
    slots = api_get_slots(db=db_session)
    assert len(slots) == 316

    # 2. Xe VIP (30A-888.88) Check-in -> Phải tự động ưu tiên gán khu EV-VIP (EV-01)
    vip_sess, vip_event = process_checkin(
        db_session,
        CheckInRequest(plate_number="30A-888.88", vehicle_type="CAR", camera_code="CAM-A-IN", confidence=0.96, engine_used="YOLOv8+EasyOCR"),
    )
    assert vip_sess.zone_code == "EV-VIP"
    assert vip_sess.slot_code == "EV-01"
    assert vip_event["type"] == "VEHICLE_CHECKIN"
    assert vip_event["camera_code"] == "CAM-A-IN"
    assert len(vip_event["data_flow_trace"]) == 5

    # 3. Xe VIP đang trong bãi không thể Check-in lần 2 (409 Conflict)
    with pytest.raises(ParkingBusinessError) as dup_err:
        process_checkin(db_session, CheckInRequest(plate_number="30A-888.88", vehicle_type="CAR"))
    assert dup_err.value.status_code == 409

    # 4. Xe BLACKLIST (99X-999.99) bị chặn ngay với mã 403 Forbidden và vẫn ghi LPR Audit Log
    with pytest.raises(ParkingBusinessError) as bl_err:
        process_checkin(db_session, CheckInRequest(plate_number="99X-999.99", vehicle_type="CAR"))
    assert bl_err.value.status_code == 403
    assert bl_err.value.error_code == "BLACKLIST_VEHICLE"

    # 5. Khách vãng lai Ô tô vào Chốt Ô tô 1 (CAM-CAR1-IN) -> Tự động phân bổ vào Khu Ô tô 1 (CAR-1 / O1-01)
    guest_sess, _ = process_checkin(
        db_session,
        CheckInRequest(plate_number="30F-555.66", vehicle_type="CAR", camera_code="CAM-CAR1-IN", confidence=0.93),
    )
    assert guest_sess.zone_code == "CAR-1"
    assert guest_sess.slot_code == "O1-01"

    # 5b. Xe máy vào Chốt Khu B (CAM-B-IN) -> Phải vào đúng Khu Xe máy B (ZONE-B / B-01), tách biệt hoàn toàn khỏi Khu Ô tô!
    moto_sess, _ = process_checkin(
        db_session,
        CheckInRequest(plate_number="29B1-123.45", vehicle_type="MOTORBIKE", camera_code="CAM-B-IN", confidence=0.95),
    )
    assert moto_sess.zone_code == "ZONE-B"
    assert moto_sess.slot_code == "B-01"

    # 5c. Xe máy điện vào Chốt Xe máy điện (CAM-EVMOTO-IN) -> Phải vào đúng Khu Sạc Xe máy điện (EV-MOTO / EM-01)
    emoto_sess, _ = process_checkin(
        db_session,
        CheckInRequest(plate_number="59MD-112.23", vehicle_type="E_MOTORBIKE", camera_code="CAM-EVMOTO-IN", confidence=0.94),
    )
    assert emoto_sess.zone_code == "EV-MOTO"
    assert emoto_sess.slot_code == "EM-01"

    # 6. Giả lập xe đã đỗ 2 giờ -> Bước 1: Kiểm tra xác thực cổng ra (chưa mở Barrier) -> Thử sai biển số (chặn 409) -> Xác nhận đúng
    sess_row = db_session.query(ParkingSession).filter(ParkingSession.id == guest_sess.id).first()
    sess_row.entry_time = datetime.now() - timedelta(minutes=110)
    db_session.commit()

    preview = preview_checkout_verification(db_session, plate_number="30F-555.66")
    assert preview["plate_in"] == "30F-555.66"
    assert preview["fee_amount"] == 40000

    # Nếu biển số cổng ra không khớp với vé lúc vào -> BẮT BUỘC CHẶN (409 PLATE_MISMATCH)
    with pytest.raises(ParkingBusinessError) as mismatch_err:
        process_checkout(
            db_session,
            CheckOutRequest(ticket_code=guest_sess.ticket_code, plate_number="30F-555.99", payment_method="VIETQR"),
        )
    assert mismatch_err.value.status_code == 409
    assert mismatch_err.value.error_code == "PLATE_MISMATCH"

    out_sess, out_event = process_checkout(
        db_session,
        CheckOutRequest(ticket_code=guest_sess.ticket_code, plate_number="30F-555.66", payment_method="VIETQR"),
    )
    assert out_sess.status == "COMPLETED"
    assert out_sess.fee_amount == 40000
    assert out_event["type"] == "VEHICLE_CHECKOUT"
    assert out_event["slot"]["status"] == "AVAILABLE"

    # 7. Kiểm tra tính toàn vẹn khóa ngoại & thống kê KPI trên 316 ô đỗ tách biệt Ô tô / Xe máy / Xe máy điện
    assert db_session.query(PaymentTransaction).count() == 1
    assert db_session.query(LPRRecognitionLog).count() >= 5
    stats = api_get_stats(db=db_session)
    assert stats.total_slots == 316
    assert stats.occupied_slots == 3  # Còn xe VIP (EV-01) + Xe máy (B-01) + Xe máy điện (EM-01) đang đỗ
    assert stats.today_revenue_vnd == 40000

    # 8. Kiểm tra cập nhật tọa độ 3D ô đỗ & mô hình GRAND_RIVER_CENTER.glb đã được tích hợp
    slot_o2 = db_session.query(ParkingSlot).filter(ParkingSlot.slot_code == "O2-01").first()
    slot_o2.pos_x, slot_o2.pos_y, slot_o2.pos_z = 67.5, 0.06, -26.0
    db_session.commit()
    assert get_dashboard_stats(db_session).available_slots == 313

    model_info = api_get_model_info()
    assert model_info["found"] is True
    assert model_info["filename"] == "GRAND_RIVER_CENTER.glb"

    # 9. Kiểm tra trạng thái AI (weights/lpr_best.pt đã được tích hợp) & bộ ảnh Demo Test
    ai_status = api_ai_status()
    assert ai_status["weights_found"] is True
    assert ai_status["weights_file"] == "lpr_best.pt"
    assert ai_status["engine_name"] == "YOLO11s+EasyOCR"

    demo_info = api_list_demo_images(limit=12)
    assert demo_info["available"] is True
    assert demo_info["total_test_images"] == 826
    assert len(demo_info["images"]) == 12

    # 10. Kiểm tra API 3D Heatmap & Time-lapse Playback
    hm = api_parking_heatmap(db=db_session)
    assert len(hm["slots"]) == 316
    tl = api_sessions_timeline(db=db_session)
    assert len(tl["events"]) >= 7


def test_vietqr_napas_emvco_payload_and_crc():
    payload = build_vietqr_emv_payload(
        bank_bin="970422",
        account_no="0987654321",
        amount=40000,
        description="GRC20261213155400ABCD 30A12345",
    )
    assert payload.startswith("000201010212")  # Dynamic QR (tag 01 = 12)
    assert "A000000727" in payload             # NAPAS official AID
    assert "QRIBFTTA" in payload               # NAPAS 247 transfer to account
    assert "5303704" in payload                # Currency VND (704)
    assert "540540000" in payload              # Exact amount 40000
    assert "5802VN" in payload                 # Country VN
    assert "GRC20261213155400ABCD 30A12345" in payload
    # Kiểm chứng CRC-16/CCITT-FALSE cuối chuỗi (Tag 6304 + 4 ký tự hex)
    assert payload[-8:-4] == "6304"
    assert payload[-4:] == crc16_ccitt_false(payload[:-4])

    # Kiểm chứng trích xuất mã vé từ nội dung chuyển khoản ngân hàng thực tế
    cands = extract_ticket_candidates("MBVCB.FT261213.GRC20261213155400ABCD 30A12345.CT tu NGUYEN VAN A")
    assert "GRC-20261213-155400-ABCD" in cands


def test_vietqr_and_webhooks_sepay_payos_vnpay_momo(db_session, monkeypatch):
    # Tạo 4 phiên xe gửi 2 giờ (ô tô = 40.000đ, xe máy = 5.000đ, xe máy điện = 6.000đ)
    cases = [
        ("30K-111.11", "CAR", "CAM-CAR1-IN", 40000),
        ("30K-222.22", "CAR", "CAM-CAR2-IN", 40000),
        ("29B1-333.33", "MOTORBIKE", "CAM-A-IN", 5000),
        ("59MD-444.44", "E_MOTORBIKE", "CAM-EVMOTO-IN", 6000),
    ]
    sessions = []
    for plate, vtype, cam, expected_fee in cases:
        s, _ = process_checkin(db_session, CheckInRequest(plate_number=plate, vehicle_type=vtype, camera_code=cam))
        row = db_session.query(ParkingSession).filter(ParkingSession.id == s.id).first()
        row.entry_time = datetime.now() - timedelta(minutes=110)
        db_session.commit()
        verify = api_checkout_verify(CheckOutRequest(ticket_code=s.ticket_code), db=db_session)
        assert verify["fee_amount"] == expected_fee
        assert verify["vietqr"]["standard"] == "NAPAS_247_EMVCO_VIETQR"
        assert verify["vietqr"]["amount"] == expected_fee
        assert verify["vietqr"]["payment_status"] == "PENDING"
        assert compact_ticket_code(s.ticket_code) in verify["vietqr"]["transfer_content"]
        sessions.append((s, expected_fee))

    # --- 1. SEPAY: Chặn sai API key & chặn chuyển thiếu tiền, sau đó thanh toán đủ -> Tự mở Barrier ---
    s1, fee1 = sessions[0]
    monkeypatch.setattr(settings, "SEPAY_WEBHOOK_API_KEY", "test_sepay_secret")
    with pytest.raises(ParkingBusinessError) as auth_err:
        verify_and_parse_sepay_webhook({"transferType": "in", "transferAmount": fee1, "content": s1.ticket_code}, authorization_header="Apikey wrong")
    assert auth_err.value.status_code == 401

    parsed_under = verify_and_parse_sepay_webhook(
        {"transferType": "in", "transferAmount": 10000, "content": build_transfer_content(s1.ticket_code, s1.plate_snapshot_in), "referenceCode": "FT001"},
        authorization_header="Apikey test_sepay_secret",
    )
    with pytest.raises(ParkingBusinessError) as under_err:
        settle_webhook_payment(db_session, **parsed_under)
    assert under_err.value.error_code == "UNDERPAID_AMOUNT"

    parsed_sepay = verify_and_parse_sepay_webhook(
        {"transferType": "in", "transferAmount": fee1, "content": f"MBVCB.999.{build_transfer_content(s1.ticket_code, s1.plate_snapshot_in)}", "referenceCode": "FT260001"},
        authorization_header="Apikey test_sepay_secret",
    )
    res1, ev1 = settle_webhook_payment(db_session, **parsed_sepay)
    assert res1.status == "COMPLETED"
    assert ev1["type"] == "VEHICLE_CHECKOUT"
    assert ev1["auto_checkout"] is True
    assert ev1["payment_confirmed"] is True
    assert ev1["payment_provider"] == "SEPAY"
    assert api_payment_status(s1.ticket_code, db=db_session)["payment_status"] == "PAID"

    # --- 2. PAYOS: Kiểm chứng chữ ký HMAC-SHA256 & tự động mở Barrier ---
    s2, fee2 = sessions[1]
    monkeypatch.setattr(settings, "PAYOS_CHECKSUM_KEY", "test_payos_checksum")
    payos_data = {"amount": fee2, "description": build_transfer_content(s2.ticket_code, s2.plate_snapshot_in), "orderCode": 2026121302, "reference": "POS260002"}
    payos_sig = compute_payos_signature(payos_data, "test_payos_checksum")
    with pytest.raises(ParkingBusinessError) as bad_sig:
        verify_and_parse_payos_webhook({"code": "00", "data": payos_data, "signature": "deadbeef"})
    assert bad_sig.value.status_code == 401

    parsed_payos = verify_and_parse_payos_webhook({"code": "00", "data": payos_data, "signature": payos_sig})
    res2, ev2 = settle_webhook_payment(db_session, **parsed_payos)
    assert res2.status == "COMPLETED" and ev2["payment_provider"] == "PAYOS"

    # --- 3. VNPAY IPN: Kiểm chứng chữ ký HMAC-SHA512 & vnp_Amount (x100) ---
    s3, fee3 = sessions[2]
    monkeypatch.setattr(settings, "VNPAY_HASH_SECRET", "test_vnpay_secret")
    vnp_params = {
        "vnp_Amount": str(fee3 * 100),
        "vnp_OrderInfo": f"Gui xe {s3.plate_snapshot_in}",
        "vnp_ResponseCode": "00",
        "vnp_TransactionNo": "14567890",
        "vnp_TxnRef": compact_ticket_code(s3.ticket_code),
    }
    vnp_params["vnp_SecureHash"] = compute_vnpay_secure_hash(vnp_params, "test_vnpay_secret")
    parsed_vnp = verify_and_parse_vnpay_webhook(vnp_params)
    res3, ev3 = settle_webhook_payment(db_session, **parsed_vnp)
    assert res3.status == "COMPLETED" and ev3["payment_provider"] == "VNPAY" and ev3["paid_amount"] == fee3

    # --- 4. MOMO IPN: Kiểm chứng chữ ký HMAC-SHA256 & tự mở Barrier cho Xe máy điện ---
    s4, fee4 = sessions[3]
    monkeypatch.setattr(settings, "MOMO_SECRET_KEY", "test_momo_secret")
    momo_payload = {
        "accessKey": "MOMO_ACCESS",
        "amount": fee4,
        "extraData": "",
        "message": "Successful.",
        "orderId": s4.ticket_code,
        "orderInfo": f"Thanh toan sac & gui xe {s4.plate_snapshot_in}",
        "orderType": "momo_wallet",
        "partnerCode": "MOMO",
        "payType": "qr",
        "requestId": "REQ004",
        "responseTime": 1797152000000,
        "resultCode": 0,
        "transId": "41998877",
    }
    momo_payload["signature"] = compute_momo_signature(momo_payload, "test_momo_secret")
    parsed_momo = verify_and_parse_momo_webhook(momo_payload)
    res4, ev4 = settle_webhook_payment(db_session, **parsed_momo)
    assert res4.status == "COMPLETED" and ev4["payment_provider"] == "MOMO"
    assert ev4["slot"]["status"] == "AVAILABLE"
    assert ev4["camera_code"] == "CAM-EVMOTO-OUT"


def test_vehicle_attributes_ai_and_anti_fraud_blocking(db_session):
    # 1. Ảnh thân xe màu đỏ rực (BGR = (40, 45, 220)) -> AI phân loại đúng màu Đỏ & kiểu thân xe
    red_car = np.full((240, 360, 3), (40, 45, 220), dtype=np.uint8)
    attrs = classify_vehicle_attributes(
        red_car,
        plate_bbox=(120, 160, 240, 195),
        plate_number="30A-555.99",
        plate_layout="plate_1line",
        vehicles=[],
    )
    assert attrs["vehicle_type"] == "CAR"
    assert attrs["color_name"] == "Đỏ"
    assert attrs["body_style"] in ("Sedan", "SUV", "Hatchback")
    assert attrs["brand"]

    # 2. Đối chiếu kép thuộc tính: Khớp loại + màu -> LOW; sai màu hoặc sai loại -> HIGH (fraud_alert=True)
    ok_cmp = compare_vehicle_attributes("CAR", "Đỏ", "Sedan", "CAR", "Đỏ", "Sedan")
    assert ok_cmp["is_match"] is True and ok_cmp["fraud_alert"] is False

    fraud_cmp = compare_vehicle_attributes("CAR", "Đỏ", "Sedan", "MOTORBIKE", "Xanh dương", "Xe số")
    assert fraud_cmp["fraud_alert"] is True
    assert fraud_cmp["risk_level"] == "HIGH"
    assert len(fraud_cmp["mismatches"]) >= 2

    # 3. Check-in kèm thuộc tính xe -> Thử Check-out cùng biển số nhưng xe khác màu/loại -> BẮT BUỘC CHẶN 409!
    s, _ = process_checkin(
        db_session,
        CheckInRequest(
            plate_number="30A-555.99",
            vehicle_type="CAR",
            camera_code="CAM-CAR1-IN",
            vehicle_color="#f47265",
            vehicle_color_name="Đỏ",
            vehicle_body_style="Sedan",
            vehicle_brand="Toyota",
        ),
    )
    preview = preview_checkout_verification(db_session, ticket_code=s.ticket_code)
    assert preview["vehicle_color_name_in"] == "Đỏ"
    assert preview["vehicle_body_style_in"] == "Sedan"

    with pytest.raises(ParkingBusinessError) as fraud_err:
        process_checkout(
            db_session,
            CheckOutRequest(
                ticket_code=s.ticket_code,
                plate_number="30A-555.99",
                exit_vehicle_type="MOTORBIKE",
                exit_color_name="Xanh dương",
                exit_body_style="Xe số",
            ),
        )
    assert fraud_err.value.status_code == 409
    assert fraud_err.value.error_code == "VEHICLE_FRAUD_MISMATCH"


def test_driver_face_snapshot_and_embedding_matching():
    # Vẽ 2 ảnh khuôn mặt tài xế gần giống nhau (khác sáng nhẹ) và 1 ảnh người khác hoàn toàn
    def _draw_face(skin_bgr, shirt_bgr, hat_bgr, shift_x=0):
        img = np.full((220, 220, 3), (45, 50, 60), dtype=np.uint8)
        cv2.rectangle(img, (40 + shift_x, 145), (180 + shift_x, 220), shirt_bgr, -1)
        cv2.circle(img, (110 + shift_x, 95), 42, skin_bgr, -1)
        cv2.ellipse(img, (110 + shift_x, 62), (46, 26), 0, 180, 360, hat_bgr, -1)
        cv2.circle(img, (94 + shift_x, 92), 5, (20, 20, 20), -1)
        cv2.circle(img, (126 + shift_x, 92), 5, (20, 20, 20), -1)
        cv2.line(img, (96 + shift_x, 114), (124 + shift_x, 114), (60, 40, 120), 3)
        return img

    face_in = _draw_face((196, 223, 255), (220, 90, 50), (30, 30, 30), shift_x=0)
    face_out_same = _draw_face((186, 214, 246), (210, 84, 46), (35, 35, 35), shift_x=2)
    face_out_diff = np.zeros((220, 220, 3), dtype=np.uint8)
    cv2.rectangle(face_out_diff, (10, 10), (210, 210), (30, 200, 40), 12)
    cv2.line(face_out_diff, (0, 220), (220, 0), (240, 240, 30), 16)

    snap_in = extract_driver_face_snapshot(face_in, persons=[{"bbox": (20, 15, 200, 220)}], prefix="test_in")
    snap_same = extract_driver_face_snapshot(face_out_same, persons=[{"bbox": (20, 15, 200, 220)}], prefix="test_same")
    snap_diff = extract_driver_face_snapshot(face_out_diff, persons=[{"bbox": (20, 15, 200, 220)}], prefix="test_diff")

    assert snap_in["face_image_url"].startswith("/captures/")
    assert len(snap_in["face_embedding"]) == 128

    match_same = compare_face_embeddings(snap_in["face_embedding"], snap_same["face_embedding"])
    match_diff = compare_face_embeddings(snap_in["face_embedding"], snap_diff["face_embedding"])
    assert match_same["available"] is True
    assert match_same["similarity"] >= 0.85
    assert match_same["verdict"] == "MATCH"
    assert match_diff["similarity"] < match_same["similarity"]


def test_overhead_ceiling_slot_occupancy_ai():
    # Dựng ảnh mô phỏng Camera trần nhìn xuống 4 ô đỗ: 2 ô trống (O1-01, O1-02) và 2 ô có xe (O1-03, O1-04)
    img = np.full((320, 640, 3), (125, 132, 128), dtype=np.uint8)
    rois = {
        "O1-01": [(40, 70), (160, 70), (160, 250), (40, 250)],
        "O1-02": [(185, 70), (305, 70), (305, 250), (185, 250)],
        "O1-03": [(330, 70), (450, 70), (450, 250), (330, 250)],
        "O1-04": [(475, 70), (595, 70), (595, 250), (475, 250)],
    }
    # Vẽ vạch sơn trắng ranh giới 4 ô
    for poly in rois.values():
        cv2.polylines(img, [np.array(poly, dtype=np.int32)], True, (245, 245, 245), 2)

    # Vẽ 2 chiếc ô tô chi tiết (thân xe, kính lái, nóc, đèn pha, bóng đổ) vào O1-03 và O1-04
    for cx, body_col in [(390, (60, 70, 235)), (535, (235, 165, 45))]:
        cv2.rectangle(img, (cx - 42, 92), (cx + 42, 228), (35, 38, 42), -1)  # Bóng gầm
        cv2.rectangle(img, (cx - 36, 98), (cx + 36, 222), body_col, -1)      # Thân xe
        cv2.rectangle(img, (cx - 30, 122), (cx + 30, 194), (40, 50, 65), -1) # Kính cabin
        cv2.rectangle(img, (cx - 24, 138), (cx + 24, 178), body_col, -1)     # Nóc xe
        cv2.rectangle(img, (cx - 30, 98), (cx - 12, 106), (220, 250, 255), -1)
        cv2.rectangle(img, (cx + 12, 98), (cx + 30, 106), (220, 250, 255), -1)

    # Giả lập DB chưa biết O1-03 có xe (đỗ lậu không Check-in!) -> AI phải bắt được DRIFT!
    db_map = {"O1-01": "AVAILABLE", "O1-02": "AVAILABLE", "O1-03": "AVAILABLE", "O1-04": "OCCUPIED"}
    report = analyze_overhead_slots_from_image(
        image_bgr=img,
        slot_rois=rois,
        db_status_map=db_map,
        use_yolo=False,
        save_annotated=True,
        zone_label="CAR-1",
    )
    by_code = {s["slot_code"]: s["ai_status"] for s in report["slots"]}
    assert by_code == {
        "O1-01": "AVAILABLE",
        "O1-02": "AVAILABLE",
        "O1-03": "OCCUPIED",
        "O1-04": "OCCUPIED",
    }
    assert report["drift_count"] == 1
    assert report["drift_slots"][0]["slot_code"] == "O1-03"
    assert report["annotated_image_url"].startswith("/captures/")


def test_find_my_car_and_rush_hour_100_plates(db_session):
    # 1. Bộ 100 biển số mẫu phải đủ 100 xe độc nhất gồm Ô tô, Xe máy và Xe máy điện
    sample = api_demo_sample_plates(limit=100)
    assert sample["total"] == 100
    plates = {v["plate_number"] for v in sample["vehicles"]}
    vtypes = {v["vehicle_type"] for v in sample["vehicles"]}
    assert len(plates) == 100
    assert vtypes == {"CAR", "MOTORBIKE", "E_MOTORBIKE"}

    # 2. Check-in 1 Ô tô vào CAR-1 và 1 Xe máy điện vào EV-MOTO
    s_car, _ = process_checkin(
        db_session,
        CheckInRequest(plate_number="30A-112.45", vehicle_type="CAR", camera_code="CAM-CAR1-IN"),
    )
    s_emoto, _ = process_checkin(
        db_session,
        CheckInRequest(plate_number="59MD-102.34", vehicle_type="E_MOTORBIKE", camera_code="CAM-EVMOTO-IN"),
    )

    # 3. Khách chỉ gõ 5 số cuối "11245" -> Find My Car tìm đúng xe 30A-112.45 tại O1-01 & chọn Sảnh Tây gần nhất
    found = api_find_my_car(q="11245", entrance="AUTO", db=db_session)
    assert found["count"] == 1
    car_info = found["results"][0]
    assert car_info["plate_number"] == "30A-112.45"
    assert car_info["slot_code"] == s_car.slot_code
    assert car_info["walking_route"]["entrance_code"] == "WEST"
    assert car_info["walking_route"]["distance_m"] > 10
    assert len(car_info["walking_route"]["waypoints"]) >= 4

    # 4. Nếu khách đang đứng ở Sảnh Nam -> tuyến đi bộ xuất phát từ Sảnh Nam (0, 30.2) vòng sang Sảnh Tây
    found_south = api_find_my_car(q="11245", entrance="SOUTH", db=db_session)
    route_s = found_south["results"][0]["walking_route"]
    assert route_s["entrance_code"] == "SOUTH"
    assert route_s["waypoints"][0] == [0.0, 30.2]
    assert route_s["distance_m"] > car_info["walking_route"]["distance_m"]

    # 5. Tìm xe máy điện theo đầu biển "59MD" -> ra đúng khu EV-MOTO & Sảnh Nam
    found_em = api_find_my_car(q="59MD", entrance="AUTO", db=db_session)
    assert found_em["count"] == 1
    assert found_em["results"][0]["slot_code"] == s_emoto.slot_code
    assert found_em["results"][0]["walking_route"]["entrance_code"] == "SOUTH"


def test_jwt_auth_and_rbac_two_roles(db_session):
    # 1. Đăng nhập đủ 2 vai trò độc lập: OPERATOR (Bảo vệ / Thu ngân) & CUSTOMER (Khách gửi xe)
    res_op = api_auth_login(LoginRequest(username="gate_operator", password="gate123"), db=db_session)
    res_cust = api_auth_login(LoginRequest(username="customer", password="customer123"), db=db_session)

    assert res_op["user"]["role"] == "OPERATOR"
    assert res_cust["user"]["role"] == "CUSTOMER"
    assert decode_access_token(res_op["access_token"])["role"] == "OPERATOR"

    # 2. Sai mật khẩu -> 401; Token giả mạo -> 401
    with pytest.raises(HTTPException) as bad_pw:
        api_auth_login(LoginRequest(username="gate_operator", password="wrong"), db=db_session)
    assert bad_pw.value.status_code == 401

    with pytest.raises(HTTPException) as bad_tok:
        decode_access_token("eyJhbGciOiJIUzI1NiJ9.tampered.sig")
    assert bad_tok.value.status_code == 401

    # 3. Kiểm chứng phân quyền RBAC: Bảo vệ qua cổng OPERATOR, Khách gửi xe bị chặn 403!
    u_op = get_current_user(HTTPAuthorizationCredentials(scheme="Bearer", credentials=res_op["access_token"]), db=db_session)
    u_cust = get_current_user(HTTPAuthorizationCredentials(scheme="Bearer", credentials=res_cust["access_token"]), db=db_session)

    guard_only = require_roles("OPERATOR")
    assert guard_only(u_op).role == "OPERATOR"
    with pytest.raises(HTTPException) as cust_forbidden:
        guard_only(u_cust)
    assert cust_forbidden.value.status_code == 403

    # 4. Khách tự đăng ký mới luôn chỉ nhận vai trò CUSTOMER
    reg = api_auth_register(
        RegisterCustomerRequest(username="khach_moi", password="khach123", full_name="Trần Minh Anh"),
        db=db_session,
    )
    assert reg["user"]["role"] == "CUSTOMER"
