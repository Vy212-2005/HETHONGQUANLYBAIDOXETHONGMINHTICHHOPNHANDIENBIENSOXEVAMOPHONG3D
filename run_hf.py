"""Entrypoint chạy toàn bộ hệ thống Smart Parking 3D trên Hugging Face Spaces (Gradio / ZeroGPU Free Tier).

- Tận dụng gói Free Tier của Hugging Face Spaces (miễn phí 24/7).
- Import `spaces` đầu tiên và đăng ký hàm top-level `@spaces.GPU` theo chuẩn ZeroGPU của Hugging Face.
- Tắt cứng `GRADIO_SSR_MODE=false` để tránh Node SSR chiếm mất cổng 7860 của Uvicorn.
- Khởi chạy trực tiếp ứng dụng FastAPI (`app.main:app`) gồm toàn bộ giao diện 3D Digital Twin,
  WebSocket realtime, AI nhận diện biển số (YOLO11s + EasyOCR), cổng Bảo vệ (`/guard`) và
  cổng Khách gửi xe (`/customer`) ngay tại đường dẫn gốc `/` trên cổng 7860.
"""

import os

# Ép tắt Gradio SSR & tách cổng nội bộ để Uvicorn luôn độc chiếm cổng 7860 trên HF Spaces
os.environ["LPR_USE_GPU"] = "false"
os.environ["GRADIO_SSR_MODE"] = "false"
os.environ["GRADIO_SERVER_PORT"] = "7861"

try:
    import spaces  # Phải import trước torch/ultralytics trên Hugging Face ZeroGPU
except ImportError:
    class _DummySpaces:
        @staticmethod
        def GPU(fn=None, **_kwargs):
            if fn is None:
                return lambda f: f
            return fn

    spaces = _DummySpaces()

import uvicorn

from app.config import settings
from app.database.connection import SessionLocal, init_db
from app.main import app as fastapi_app
from scripts.seed_database import seed_all


@spaces.GPU(duration=30)
def hf_gpu_healthcheck() -> str:
    """Hàm top-level đăng ký với Hugging Face ZeroGPU Free Tier."""
    return "GRAND RIVER CENTER — Smart Parking 3D AI Ready"


def _bootstrap_database() -> None:
    """Đảm bảo thư mục dữ liệu, CSDL SQLite và 316 ô đỗ luôn sẵn sàng trước khi mở cổng 7860."""
    settings.ensure_directories()
    init_db()
    with SessionLocal() as db:
        seed_all(db)


def build_hf_app():
    """Trả về ứng dụng FastAPI gắn thêm trang trạng thái Gradio tại /gradio (tắt SSR)."""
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
            btn = gr.Button("Kiểm tra trạng thái AI")
            out = gr.Textbox(label="Trạng thái hệ thống", value="Sẵn sàng")
            btn.click(fn=hf_gpu_healthcheck, inputs=None, outputs=out)

        try:
            return gr.mount_gradio_app(fastapi_app, hf_status, path="/gradio", ssr_mode=False)
        except TypeError:
            return gr.mount_gradio_app(fastapi_app, hf_status, path="/gradio")
    except Exception as exc:
        print(f"[run_hf] Gradio mount fallback: {exc}", flush=True)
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
