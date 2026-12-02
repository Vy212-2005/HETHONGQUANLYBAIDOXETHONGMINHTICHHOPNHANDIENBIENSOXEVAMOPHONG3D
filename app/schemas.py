from typing import Optional
from pydantic import BaseModel, Field

class ParkingLotCreate(BaseModel):
    name: str = Field(..., example="Bãi đỗ xe Thông minh Khu A")
    location: Optional[str] = Field(None, example="Tầng hầm B1")
    total_capacity: int = Field(8, ge=1)

class SlotStatusUpdate(BaseModel):
    status: str = Field(..., pattern="^(EMPTY|OCCUPIED|MAINTENANCE)$")

class TariffCreate(BaseModel):
    name: str = Field(..., example="Biểu phí Tiêu chuẩn Ô tô")
    vehicle_type: str = Field("CAR", example="CAR")
    hourly_rate: float = Field(..., gt=0, example=15000.0)
    free_minutes: int = Field(0, ge=0, example=15)

class VehicleEntryRequest(BaseModel):
    license_plate: str = Field(..., example="51A64826")
    lot_id: int = Field(1)
    vehicle_type: str = Field("CAR")

class VehicleExitRequest(BaseModel):
    license_plate: str = Field(..., example="51A64826")