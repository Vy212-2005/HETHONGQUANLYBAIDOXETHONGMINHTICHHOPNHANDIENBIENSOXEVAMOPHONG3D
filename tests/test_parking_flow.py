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
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai.lpr_engine import normalize_vn_plate
from app.ai.slot_detector import evaluate_slot_occupancy
from app.api.routes import (
    api_ai_status,
    api_get_model_info,
    api_get_slots,
    api_get_stats,
    api_list_demo_images,
)
from app.database.connection import Base
from app.database.models import LPRRecognitionLog, ParkingSession, ParkingSlot, PaymentTransaction
from app.schemas.parking import CheckInRequest, CheckOutRequest
from app.services.parking_service import (
    ParkingBusinessError,
    calculate_parking_fee,
    get_dashboard_stats,
    process_checkin,
    process_checkout,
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


def test_full_checkin_checkout_security_and_audit(db_session):
    # 1. Kiểm tra đủ 596 ô đỗ thực tế của GRAND_RIVER_CENTER (400 ô tô P1-P3 + 192 xe máy + 4 EV)
    slots = api_get_slots(db=db_session)
    assert len(slots) == 596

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

    # 5. Khách vãng lai Check-in -> Gán vào tầng P1-CAR (P1-A01)
    guest_sess, _ = process_checkin(
        db_session,
        CheckInRequest(plate_number="30F-555.66", vehicle_type="CAR", camera_code="CAM-B-IN", confidence=0.93),
    )
    assert guest_sess.zone_code == "P1-CAR"
    assert guest_sess.slot_code == "P1-A01"

    # 6. Giả lập xe đã đỗ 2 giờ -> Check-out -> Phí 40.000đ, giải phóng A-01, tạo PaymentTransaction
    sess_row = db_session.query(ParkingSession).filter(ParkingSession.id == guest_sess.id).first()
    sess_row.entry_time = datetime.now() - timedelta(minutes=110)
    db_session.commit()

    out_sess, out_event = process_checkout(
        db_session,
        CheckOutRequest(plate_number="30F-555.66", payment_method="VIETQR"),
    )
    assert out_sess.status == "COMPLETED"
    assert out_sess.fee_amount == 40000
    assert out_event["type"] == "VEHICLE_CHECKOUT"
    assert out_event["slot"]["status"] == "AVAILABLE"

    # 7. Kiểm tra tính toàn vẹn khóa ngoại & thống kê KPI trên 596 ô đỗ thực tế
    assert db_session.query(PaymentTransaction).count() == 1
    assert db_session.query(LPRRecognitionLog).count() >= 3
    stats = api_get_stats(db=db_session)
    assert stats.total_slots == 596
    assert stats.occupied_slots == 1  # Chỉ còn xe VIP đang đỗ
    assert stats.today_revenue_vnd == 40000

    # 8. Kiểm tra cập nhật tọa độ 3D ô đỗ & mô hình GRAND_RIVER_CENTER.glb đã được tích hợp
    slot_p1 = db_session.query(ParkingSlot).filter(ParkingSlot.slot_code == "P1-A01").first()
    slot_p1.pos_x, slot_p1.pos_y, slot_p1.pos_z = 29.75, 0.05, -87.5
    db_session.commit()
    assert get_dashboard_stats(db_session).available_slots == 595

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
