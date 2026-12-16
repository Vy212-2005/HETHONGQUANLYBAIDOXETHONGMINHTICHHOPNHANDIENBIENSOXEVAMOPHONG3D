"""
app/config.py
------------------------------------------------------------------------------
Cấu hình trung tâm cho toàn bộ hệ thống Smart Parking 3D Digital Twin.
Sử dụng pydantic-settings để đọc biến môi trường từ file `.env` một cách an toàn.
"""

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Cấu hình toàn cục của ứng dụng."""

    APP_NAME: str = "Smart Parking 3D Digital Twin - Grand River Center"
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    DEBUG: bool = True

    # Database URL (SQLite mặc định, hỗ trợ đổi sang PostgreSQL không sửa code)
    DATABASE_URL: str = f"sqlite:///{(BASE_DIR / 'data' / 'smart_parking.db').as_posix()}"

    # Cấu hình AI nhận diện biển số (LPR)
    LPR_YOLO_WEIGHTS: str = str(BASE_DIR / "weights" / "lpr_best.pt")
    LPR_CONFIDENCE_THRESHOLD: float = 0.45
    LPR_USE_GPU: bool = True

    # Cấu hình thư mục mô hình 3D GRAND_RIVER_CENTER
    MODEL_3D_DIR: str = str(BASE_DIR / "assets" / "models")
    MODEL_3D_BASENAME: str = "GRAND_RIVER_CENTER"

    # Thư mục lưu ảnh bằng chứng xe vào/ra
    CAPTURE_DIR: str = str(BASE_DIR / "data" / "captures")

    # Cấu hình Thanh toán VietQR chuẩn NAPAS 247 & Webhook (SePay / PayOS / VNPay / MoMo)
    # Có thể ghi đè trực tiếp trong file `.env` bằng tài khoản ngân hàng & khóa bí mật thật
    VIETQR_BANK_BIN: str = "970422"  # MB Bank (970436=VCB, 970407=TCB, 970418=BIDV, 970416=ACB)
    VIETQR_BANK_SHORT_NAME: str = "MB"
    VIETQR_ACCOUNT_NO: str = "0987654321"
    VIETQR_ACCOUNT_NAME: str = "GRAND RIVER CENTER PARKING"
    SEPAY_WEBHOOK_API_KEY: str = ""
    PAYOS_CHECKSUM_KEY: str = ""
    VNPAY_HASH_SECRET: str = ""
    MOMO_SECRET_KEY: str = ""

    # Cấu hình Xác thực JWT & Phân quyền RBAC (ADMIN / OPERATOR / CUSTOMER)
    JWT_SECRET_KEY: str = "grc-smart-parking-jwt-secret-2026-change-in-prod"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 480  # 8 giờ làm việc / ca trực

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    def ensure_directories(self) -> None:
        """Đảm bảo các thư mục dữ liệu cần thiết luôn tồn tại khi khởi chạy."""
        (BASE_DIR / "data").mkdir(parents=True, exist_ok=True)
        Path(self.CAPTURE_DIR).mkdir(parents=True, exist_ok=True)
        Path(self.MODEL_3D_DIR).mkdir(parents=True, exist_ok=True)
        (BASE_DIR / "weights").mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_directories()
