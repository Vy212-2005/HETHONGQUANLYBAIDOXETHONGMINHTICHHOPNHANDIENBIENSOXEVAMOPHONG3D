"""
app/database/models.py
------------------------------------------------------------------------------
THIẾT KẾ CƠ SỞ DỮ LIỆU 9 BẢNG CHUẨN 3NF CHO HỆ THỐNG BÃI ĐỖ XE THÔNG MINH.

SƠ ĐỒ QUAN HỆ KHÓA NGOẠI (PK / FK):
    1. users (1) ---------------> (N) parking_sessions [operator_id]
    2. parking_zones (1) -------> (N) parking_slots    [zone_id]
    3. parking_zones (1) -------> (N) cameras          [zone_id]
    4. vehicles (1) ------------> (N) parking_sessions [vehicle_id]
    5. parking_slots (1) -------> (N) parking_sessions [slot_id]
    6. cameras (1) -------------> (N) parking_sessions [entry_camera_id / exit_camera_id]
    7. cameras (1) -------------> (N) lpr_recognition_logs [camera_id]
    8. parking_sessions (1) ----> (N) payment_transactions [session_id]
    9. parking_sessions (1) ----> (N) lpr_recognition_logs [session_id]
    + pricing_rules: Bảng chính sách giá độc lập tra cứu theo vehicle_type.
"""

from datetime import datetime
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.connection import Base


# ==============================================================================
# BẢNG 1: USERS - Quản trị viên & Nhân viên trực cổng
# ==============================================================================
class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(100), nullable=False)
    role: Mapped[str] = mapped_column(String(20), default="OPERATOR", nullable=False)  # ADMIN | OPERATOR | VIEWER
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    # Quan hệ 1-N: 1 nhân viên xử lý nhiều lượt xe vào/ra
    sessions: Mapped[List["ParkingSession"]] = relationship(back_populates="operator")


# ==============================================================================
# BẢNG 2: PARKING_ZONES - Khu vực / Tầng trong tòa nhà GRAND_RIVER_CENTER
# ==============================================================================
class ParkingZone(Base):
    __tablename__ = "parking_zones"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False, index=True)  # VD: B1-CAR, B1-VIP, G-MOTO
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    floor_level: Mapped[str] = mapped_column(String(20), default="B1", nullable=False)
    vehicle_type_allowed: Mapped[str] = mapped_column(String(20), default="CAR", nullable=False)  # CAR | MOTORBIKE | TRUCK
    capacity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    # Quan hệ 1-N với ô đỗ và camera
    slots: Mapped[List["ParkingSlot"]] = relationship(back_populates="zone", cascade="all, delete-orphan")
    cameras: Mapped[List["Camera"]] = relationship(back_populates="zone")


# ==============================================================================
# BẢNG 3: PARKING_SLOTS - Từng ô đỗ xe (gắn trực tiếp tọa độ 3D GRAND_RIVER_CENTER)
# ==============================================================================
class ParkingSlot(Base):
    __tablename__ = "parking_slots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    zone_id: Mapped[int] = mapped_column(ForeignKey("parking_zones.id", ondelete="CASCADE"), nullable=False, index=True)
    slot_code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False, index=True)  # VD: A-01, V-01, M-01
    status: Mapped[str] = mapped_column(String(20), default="AVAILABLE", nullable=False, index=True)
    # Trạng thái hợp lệ: AVAILABLE | OCCUPIED | RESERVED | MAINTENANCE

    # Tọa độ & góc quay trong không gian 3D mô hình GRAND_RIVER_CENTER
    pos_x: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    pos_y: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    pos_z: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    rot_y: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)  # Góc xoay trục Y (radian)

    is_ev_charger: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now, nullable=False)

    zone: Mapped["ParkingZone"] = relationship(back_populates="slots")
    sessions: Mapped[List["ParkingSession"]] = relationship(back_populates="slot")


# ==============================================================================
# BẢNG 4: CAMERAS - Camera cổng vào, cổng ra và camera toàn cảnh bãi đỗ
# ==============================================================================
class Camera(Base):
    __tablename__ = "cameras"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    camera_code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)  # VD: CAM-IN-01
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # ENTRY_GATE | EXIT_GATE | LOT_OVERVIEW
    zone_id: Mapped[Optional[int]] = mapped_column(ForeignKey("parking_zones.id", ondelete="SET NULL"), nullable=True)
    rtsp_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Tọa độ đặt camera trong không gian 3D
    pos_x: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    pos_y: Mapped[float] = mapped_column(Float, default=3.5, nullable=False)
    pos_z: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    is_online: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    zone: Mapped[Optional["ParkingZone"]] = relationship(back_populates="cameras")
    lpr_logs: Mapped[List["LPRRecognitionLog"]] = relationship(back_populates="camera")


# ==============================================================================
# BẢNG 5: VEHICLES - Danh mục phương tiện & phân hạng (Vé tháng / VIP / Blacklist)
# ==============================================================================
class Vehicle(Base):
    __tablename__ = "vehicles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    plate_number: Mapped[str] = mapped_column(String(25), unique=True, nullable=False, index=True)  # VD: 30A-123.45
    vehicle_type: Mapped[str] = mapped_column(String(20), default="CAR", nullable=False)  # CAR | MOTORBIKE | TRUCK
    owner_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    owner_phone: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    membership_type: Mapped[str] = mapped_column(String(20), default="GUEST", nullable=False)
    # GUEST | MONTHLY | VIP | BLACKLIST
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    sessions: Mapped[List["ParkingSession"]] = relationship(back_populates="vehicle")


# ==============================================================================
# BẢNG 6: PRICING_RULES - Chính sách tính phí gửi xe theo loại phương tiện
# ==============================================================================
class PricingRule(Base):
    __tablename__ = "pricing_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    vehicle_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # CAR | MOTORBIKE | TRUCK
    free_grace_minutes: Mapped[int] = mapped_column(Integer, default=15, nullable=False)
    first_block_minutes: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    first_block_fee: Mapped[int] = mapped_column(Integer, default=20000, nullable=False)   # VNĐ
    extra_block_minutes: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    extra_block_fee: Mapped[int] = mapped_column(Integer, default=15000, nullable=False)   # VNĐ
    daily_max_fee: Mapped[int] = mapped_column(Integer, default=150000, nullable=False)    # Trần tối đa / 24h
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


# ==============================================================================
# BẢNG 7: PARKING_SESSIONS - Bảng trung tâm lưu từng lượt gửi xe vào/ra
# ==============================================================================
class ParkingSession(Base):
    __tablename__ = "parking_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    ticket_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)

    # Các khóa ngoại liên kết đầy đủ thực thể nghiệp vụ
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"), nullable=False, index=True)
    slot_id: Mapped[int] = mapped_column(ForeignKey("parking_slots.id"), nullable=False, index=True)
    entry_camera_id: Mapped[Optional[int]] = mapped_column(ForeignKey("cameras.id"), nullable=True)
    exit_camera_id: Mapped[Optional[int]] = mapped_column(ForeignKey("cameras.id"), nullable=True)
    operator_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)

    # Ảnh & dữ liệu đối chiếu biển số lúc vào và lúc ra
    plate_snapshot_in: Mapped[str] = mapped_column(String(25), nullable=False)
    plate_snapshot_out: Mapped[Optional[str]] = mapped_column(String(25), nullable=True)
    entry_image_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    exit_image_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    entry_confidence: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    exit_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Thuộc tính phương tiện & ảnh khuôn mặt tài xế (Vehicle Attributes AI + Face Matching)
    vehicle_color_in: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    vehicle_color_name_in: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    vehicle_body_style_in: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    vehicle_brand_in: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    entry_face_image_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    entry_face_embedding_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    exit_face_image_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    face_match_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Mốc thời gian, thời lượng và tiền phí chốt
    entry_time: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False, index=True)
    exit_time: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    duration_minutes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    fee_amount: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False, index=True)
    # ACTIVE | COMPLETED | CANCELLED | ALERT_MISMATCH

    vehicle: Mapped["Vehicle"] = relationship(back_populates="sessions")
    slot: Mapped["ParkingSlot"] = relationship(back_populates="sessions")
    operator: Mapped[Optional["User"]] = relationship(back_populates="sessions")
    entry_camera: Mapped[Optional["Camera"]] = relationship(foreign_keys=[entry_camera_id])
    exit_camera: Mapped[Optional["Camera"]] = relationship(foreign_keys=[exit_camera_id])
    payments: Mapped[List["PaymentTransaction"]] = relationship(back_populates="session", cascade="all, delete-orphan")
    lpr_logs: Mapped[List["LPRRecognitionLog"]] = relationship(back_populates="session")


# ==============================================================================
# BẢNG 8: PAYMENT_TRANSACTIONS - Giao dịch thanh toán & đối soát tài chính
# ==============================================================================
class PaymentTransaction(Base):
    __tablename__ = "payment_transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("parking_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    payment_method: Mapped[str] = mapped_column(String(20), default="CASH", nullable=False)
    # CASH | VIETQR | CARD | MONTHLY_PASS
    payment_status: Mapped[str] = mapped_column(String(20), default="PAID", nullable=False)
    # PENDING | PAID | FAILED | REFUNDED
    transaction_ref: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    paid_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    session: Mapped["ParkingSession"] = relationship(back_populates="payments")


# ==============================================================================
# BẢNG 9: LPR_RECOGNITION_LOGS - Nhật ký AI thô phục vụ Audit & Re-training
# ==============================================================================
class LPRRecognitionLog(Base):
    __tablename__ = "lpr_recognition_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    camera_id: Mapped[Optional[int]] = mapped_column(ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True)
    session_id: Mapped[Optional[int]] = mapped_column(ForeignKey("parking_sessions.id", ondelete="SET NULL"), nullable=True)

    raw_ocr_text: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    normalized_plate: Mapped[str] = mapped_column(String(25), default="", nullable=False, index=True)
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    inference_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    bbox_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # "[x1, y1, x2, y2]"
    image_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    engine_used: Mapped[str] = mapped_column(String(50), default="YOLO+EasyOCR", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False, index=True)

    camera: Mapped[Optional["Camera"]] = relationship(back_populates="lpr_logs")
    session: Mapped[Optional["ParkingSession"]] = relationship(back_populates="lpr_logs")
