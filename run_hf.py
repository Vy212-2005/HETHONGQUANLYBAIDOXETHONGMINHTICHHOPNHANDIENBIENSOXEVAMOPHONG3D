"""Entrypoint chạy toàn bộ hệ thống Smart Parking 3D trên Hugging Face Spaces (Gradio Free Tier).

- Tận dụng gói Gradio Free Tier của Hugging Face Spaces (16 GB RAM, 2 vCPU, miễn phí 24/7).
- Khởi chạy trực tiếp ứng dụng FastAPI (`app.main:app`) gồm toàn bộ giao diện 3D Digital Twin,
  WebSocket realtime, AI nhận diện biển số (YOLO11s + EasyOCR), cổng Bảo vệ (`/guard`) và
  cổng Khách gửi xe (`/customer`) ngay tại đường dẫn gốc `/` trên cổng 7860.
- Gắn kèm trang trạng thái Gradio nhẹ tại `/gradio` để tương thích đầy đủ với `sdk: gradio`.
"""

import os
import uvicorn

os.environ.setdefault("LPR_USE_GPU", "false")
os.environ.setdefault("GRADIO_SSR_MODE", "false")

from app.config import settings
from app.database.connection import SessionLocal, init_db
from app.main import app as fastapi_app
from scripts.seed_database import seed_all


def _bootstrap_database() -> None:
    """Đảm bảo thư mục dữ liệu, CSDL SQLite và 316 ô đỗ luôn sẵn sàng trước khi mở cổng 7860."""
    settings.ensure_directories()
    init_db()
    with SessionLocal() as db:
        seed_all(db)


def build_hf_app():
    """Trả về ứng dụng FastAPI gắn thêm trang trạng thái Gradio tại /gradio (nếu có Gradio)."""
    try:
        import gradio as gr

        with gr.Blocks(title="GRAND RIVER CENTER — Smart Parking 3D") as hf_status:
            gr.Markdown(
                "# GRAND RIVER CENTER — Smart Parking 3D\n"
                "Hệ thống quản lý bãi đỗ xe thông minh tích hợp AI nhận diện biển số & mô phỏng 3D.\n\n"
                "- [Mở Cổng Đăng nhập / Hệ thống chính](/)\n"
                "- [Trạm Bảo vệ / Thu ngân 3D](/guard)\n"
                "- [Cổng Khách gửi xe — Find My Car](/customer)\n"
                "- [Tài liệu API Swagger](/docs)"
            )

        return gr.mount_gradio_app(fastapi_app, hf_status, path="/gradio")
    except Exception:
        return fastapi_app


_bootstrap_database()
app = build_hf_app()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "7860"))
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=port,
        proxy_headers=True,
        forwarded_allow_ips="*",
    )
