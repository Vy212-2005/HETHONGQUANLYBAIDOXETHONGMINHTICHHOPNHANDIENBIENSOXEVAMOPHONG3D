from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime,
    ForeignKey, Unicode, Index
)
from sqlalchemy.orm import relationship
from app.database import Base

# 1. Bảng Bãi đỗ xe (ParkingLots)
class ParkingLot(Base):
    __tablename__ = "ParkingLots"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(Unicode(150), nullable=False)
    location = Column(Unicode(255), nullable=True)
    total_capacity = Column(Integer, default=8)
    created_at = Column(DateTime, default=datetime.now)

    slots = relationship("ParkingSlot", back_populates="lot", cascade="all, delete-orphan")


# 2. Bảng Ô đỗ xe (ParkingSlots)
class ParkingSlot(Base):
    __tablename__ = "ParkingSlots"

    id = Column(Integer, primary_key=True, index=True)
    lot_id = Column(Integer, ForeignKey("ParkingLots.id"), nullable=False)
    slot_code = Column(String(20), unique=True, nullable=False, index=True)  # A1..A8
    status = Column(String(20), default="EMPTY", nullable=False)  # EMPTY | OCCUPIED | MAINTENANCE
    distance_order = Column(Integer, default=1)  # Thứ tự gần cổng nhất để ưu tiên gán chỗ
    current_plate = Column(String(20), nullable=True)

    lot = relationship("ParkingLot", back_populates="slots")
    records = relationship("ParkingRecord", back_populates="slot")


# 3. Bảng Phương tiện (Vehicles)
class Vehicle(Base):
    __tablename__ = "Vehicles"

    id = Column(Integer, primary_key=True, index=True)
    license_plate = Column(String(20), unique=True, nullable=False, index=True)
    vehicle_type = Column(String(30), default="CAR")  # CAR | VIP
    owner_name = Column(Unicode(100), nullable=True)
    is_monthly_ticket = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.now)

    records = relationship("ParkingRecord", back_populates="vehicle")


# 4. Bảng Biểu phí gửi xe (Tariffs)
class Tariff(Base):
    __tablename__ = "Tariffs"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(Unicode(100), nullable=False)
    vehicle_type = Column(String(30), default="CAR", nullable=False)
    hourly_rate = Column(Float, nullable=False, default=15000.0)
    free_minutes = Column(Integer, default=0)
    is_active = Column(Boolean, default=True)

    records = relationship("ParkingRecord", back_populates="tariff")


# 5. Bảng Lịch sử ra/vào bãi (ParkingRecords) + Indexing (Ngày 14)
class ParkingRecord(Base):
    __tablename__ = "ParkingRecords"

    id = Column(Integer, primary_key=True, index=True)
    vehicle_id = Column(Integer, ForeignKey("Vehicles.id"), nullable=False)
    slot_id = Column(Integer, ForeignKey("ParkingSlots.id"), nullable=False)
    tariff_id = Column(Integer, ForeignKey("Tariffs.id"), nullable=False)
    license_plate = Column(String(20), nullable=False)
    entry_time = Column(DateTime, default=datetime.now, nullable=False)
    exit_time = Column(DateTime, nullable=True)
    duration_minutes = Column(Integer, default=0)
    total_fee = Column(Float, default=0.0)
    status = Column(String(20), default="ACTIVE")  # ACTIVE | COMPLETED

    vehicle = relationship("Vehicle", back_populates="records")
    slot = relationship("ParkingSlot", back_populates="records")
    tariff = relationship("Tariff", back_populates="records")

    # Đánh Index tối ưu tốc độ truy vấn tìm xe theo biển số và thời gian vào (Ngày 14)
    __table_args__ = (
        Index("ix_parking_records_license_plate", "license_plate"),
        Index("ix_parking_records_entry_time", "entry_time"),
    )