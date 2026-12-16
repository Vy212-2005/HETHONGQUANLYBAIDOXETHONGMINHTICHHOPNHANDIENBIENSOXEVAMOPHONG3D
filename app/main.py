"""
app/main.py
------------------------------------------------------------------------------
Điểm khởi chạy chính của ứng dụng FastAPI + WebSocket + Giao diện Mô phỏng 3D.

CHẠY HỆ THỐNG:
    uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
Sau đó mở trình duyệt tại:
    - Giao diện 3D Digital Twin & Dashboard: http://127.0.0.1:8000
    - Tài liệu API tương tác Swagger UI:    http://127.0.0.1:8000/docs
"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.api.routes import router as parking_api_router
from app.config import BASE_DIR, settings
from app.database.connection import SessionLocal, init_db
from app.realtime.ws_manager import ws_manager
from scripts.seed_database import seed_all


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Tự động khởi tạo Database 9 bảng và nạp dữ liệu nền Grand River Center khi khởi động."""
    settings.ensure_directories()
    init_db()
    with SessionLocal() as db:
        seed_all(db)
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="Hệ thống quản lý bãi đỗ xe thông minh tích hợp AI nhận diện biển số (LPR) và mô phỏng 3D Digital Twin (GRAND_RIVER_CENTER).",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Gắn các thư mục tài nguyên tĩnh: CSS/JS, mô hình 3D GRAND_RIVER_CENTER và ảnh bằng chứng
WEB_DIR = Path(__file__).resolve().parent / "web"
app.mount("/static", StaticFiles(directory=str(WEB_DIR / "static")), name="static")
app.mount("/models", StaticFiles(directory=str(settings.MODEL_3D_DIR)), name="models")
app.mount("/captures", StaticFiles(directory=str(settings.CAPTURE_DIR)), name="captures")

templates = Jinja2Templates(directory=str(WEB_DIR / "templates"))

# Gắn nhóm REST API (/api/...)
app.include_router(parking_api_router)


@app.get("/root-model/{filename}", include_in_schema=False)
def serve_root_model(filename: str):
    """Cho phép phục vụ file GRAND_RIVER_CENTER.* nếu người dùng đặt trực tiếp ở thư mục gốc."""
    safe_name = Path(filename).name
    target = BASE_DIR / safe_name
    if not target.exists() or target.suffix.lower() not in {".glb", ".gltf", ".fbx", ".obj", ".mtl", ".stl"}:
        raise HTTPException(status_code=404, detail="Không tìm thấy file mô hình 3D.")
    return FileResponse(str(target))


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def index_page(request: Request):
    """Trang gốc chuyển thẳng tới Cổng Đăng nhập (tự điều hướng về đúng cổng /guard hoặc /customer theo JWT)."""
    return templates.TemplateResponse(request, "login.html", {"app_name": settings.APP_NAME})


@app.get("/login", response_class=HTMLResponse, include_in_schema=False)
def login_page(request: Request):
    return templates.TemplateResponse(request, "login.html", {"app_name": settings.APP_NAME})


@app.get("/guard", response_class=HTMLResponse, include_in_schema=False)
def guard_portal_page(request: Request):
    """Trạm Bảo vệ / Thu ngân (OPERATOR) độc lập: Mô phỏng 3D, Kiểm soát cổng ALPR, CCTV 16 kênh & Camera trần AI."""
    return templates.TemplateResponse(request, "guard.html", {"app_name": settings.APP_NAME})


@app.get("/customer", response_class=HTMLResponse, include_in_schema=False)
@app.get("/find-my-car", response_class=HTMLResponse, include_in_schema=False)
def customer_portal_page(request: Request):
    """Cổng Khách gửi xe (CUSTOMER) độc lập: Tra cứu vị trí xe (Find My Car), dẫn đường 2D & thanh toán VietQR."""
    return templates.TemplateResponse(request, "customer.html", {"app_name": settings.APP_NAME})


@app.websocket("/ws/parking")
async def parking_websocket(websocket: WebSocket):
    """Kênh WebSocket đẩy trạng thái ô đỗ, xe ra/vào & barrier sang 3D Digital Twin."""
    await ws_manager.connect(websocket)
    try:
        while True:
            # Giữ kết nối sống (hỗ trợ client gửi ping định kỳ)
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
