import threading
import webbrowser
import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.database import ScopedSession
from app.services import seed_initial_data, get_full_parking_snapshot
from app.routers import router as v1_router
from app.websocket_manager import ws_manager

app = FastAPI(
    title="Smart Parking 3D - Enterprise Backend API",
    version="2.0.0",
    description="Hệ thống Bãi đỗ xe Thông minh tích hợp YOLOv11 ALPR, MS SQL Server & Real-time WebSocket 3D",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Khởi tạo dữ liệu nền (Bãi A, 8 ô đỗ, Bảng giá mặc định)
@app.on_event("startup")
def on_startup():
    db = ScopedSession()
    try:
        seed_initial_data(db)
    finally:
        ScopedSession.remove()

# Gắn toàn bộ RESTful APIs /api/v1/...
app.include_router(v1_router)

# Endpoint WebSocket Real-time (Ngày 12)
@app.websocket("/ws/parking-status")
async def websocket_parking_status(websocket: WebSocket):
    await ws_manager.connect(websocket)
    db = ScopedSession()
    try:
        # Gửi ngay trạng thái bãi xe hiện tại khi client vừa kết nối
        await websocket.send_json(get_full_parking_snapshot(db))
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    finally:
        ScopedSession.remove()

@app.get("/", include_in_schema=False)
def serve_3d_frontend():
    return FileResponse("frontend/index.html")

if __name__ == "__main__":
    threading.Timer(1.5, lambda: webbrowser.open("http://127.0.0.1:8000")).start()
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=False)