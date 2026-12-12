"""
app/schemas/parking.py
------------------------------------------------------------------------------
Định nghĩa chặt chẽ cấu trúc Dữ liệu Đầu vào (Request) và Đầu ra (Response)
bằng Pydantic v2 để xác thực dữ liệu và tự động sinh tài liệu Swagger UI (/docs).
"""

from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field


class LPRResultSchema(BaseModel):
    """Đầu ra chuẩn của tầng AI nhận diện biển số (LPR Engine)."""
    raw_text: str = ""
    plate_number: str = ""
    plate_layout: str = "unknown"  # plate_1line | plate_2line | unknown
    confidence: float = 0.0
    inference_ms: float = 0.0
    bbox: Optional[List[int]] = None
    image_size: Optional[List[int]] = None  # [width, height] để vẽ overlay lên Webcam canvas
    engine_used: str = "YOLO11s+EasyOCR"
    annotated_image_url: Optional[str] = None
    is_valid_vn_format: bool = False


class CheckInRequest(BaseModel):
    """Đầu vào nghiệp vụ Check-in thủ công / mô phỏng hoặc sau khi AI đọc biển số."""
    plate_number: str = Field(..., min_length=4, max_length=25, examples=["30A-123.45"])
    vehicle_type: str = Field(default="CAR", pattern="^(CAR|MOTORBIKE|TRUCK)$")
    camera_code: str = Field(default="CAM-A-IN")
    preferred_slot_code: Optional[str] = None
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    raw_ocr_text: Optional[str] = None
    inference_ms: float = Field(default=0.0, ge=0.0)
    entry_image_path: Optional[str] = None
    engine_used: str = Field(default="MANUAL")


class CheckOutRequest(BaseModel):
    """Đầu vào nghiệp vụ Check-out xe ra khỏi bãi."""
    plate_number: Optional[str] = Field(default=None, examples=["30A-123.45"])
    ticket_code: Optional[str] = Field(default=None)
    camera_code: str = Field(default="CAM-A-OUT")
    payment_method: str = Field(default="VIETQR", pattern="^(CASH|VIETQR|CARD|MONTHLY_PASS)$")
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    raw_ocr_text: Optional[str] = None
    inference_ms: float = Field(default=0.0, ge=0.0)
    exit_image_path: Optional[str] = None
    engine_used: str = Field(default="MANUAL")


class SlotTransformUpdate(BaseModel):
    """Cập nhật tọa độ & góc quay của ô đỗ xe trong mô hình 3D GRAND_RIVER_CENTER."""
    pos_x: float
    pos_y: float
    pos_z: float
    rot_y: float = 0.0


class SlotStatusUpdate(BaseModel):
    """Cập nhật trạng thái ô đỗ (bảo trì, đặt trước, hoặc từ AI Slot Detector)."""
    status: str = Field(..., pattern="^(AVAILABLE|OCCUPIED|RESERVED|MAINTENANCE)$")


class VehicleUpsertRequest(BaseModel):
    """Đăng ký hoặc cập nhật thông tin xe (VIP / Vé tháng / Blacklist)."""
    plate_number: str = Field(..., min_length=4, max_length=25)
    vehicle_type: str = Field(default="CAR", pattern="^(CAR|MOTORBIKE|TRUCK)$")
    owner_name: Optional[str] = None
    owner_phone: Optional[str] = None
    membership_type: str = Field(default="GUEST", pattern="^(GUEST|MONTHLY|VIP|BLACKLIST)$")


class Slot3DResponse(BaseModel):
    """Dữ liệu đồng bộ từng ô đỗ từ Database lên mô phỏng 3D Digital Twin."""
    id: int
    slot_code: str
    zone_code: str
    zone_name: str
    floor_level: str
    vehicle_type_allowed: str
    status: str
    pos_x: float
    pos_y: float
    pos_z: float
    rot_y: float
    is_ev_charger: bool
    active_plate: Optional[str] = None
    active_ticket: Optional[str] = None
    active_vehicle_type: Optional[str] = None
    entry_time: Optional[datetime] = None


class SessionResponse(BaseModel):
    """Thông tin chi tiết 1 lượt gửi xe (parking_sessions)."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticket_code: str
    plate_snapshot_in: str
    plate_snapshot_out: Optional[str] = None
    slot_code: str
    zone_code: str
    vehicle_type: str
    membership_type: str
    entry_time: datetime
    exit_time: Optional[datetime] = None
    duration_minutes: Optional[int] = None
    fee_amount: int
    status: str
    entry_confidence: float
    entry_image_url: Optional[str] = None
    exit_image_url: Optional[str] = None


class DashboardStatsResponse(BaseModel):
    """Chỉ số KPI tổng quan hiển thị trên Control Center Dashboard."""
    total_slots: int
    available_slots: int
    occupied_slots: int
    reserved_slots: int
    maintenance_slots: int
    occupancy_rate_percent: float
    active_sessions_count: int
    today_checkins: int
    today_checkouts: int
    today_revenue_vnd: int
    avg_lpr_confidence: float
    avg_lpr_inference_ms: float
