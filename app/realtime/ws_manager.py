"""
app/realtime/ws_manager.py
------------------------------------------------------------------------------
Trạm phát tán sự kiện thời gian thực (WebSocket Broadcast Hub).
Khi Database ghi nhận xe vào/ra hoặc cập nhật tọa độ ô đỗ 3D, mọi trình duyệt
đang mở mô phỏng 3D GRAND_RIVER_CENTER sẽ nhận JSON ngay lập tức (< 50ms).
"""

import logging
from typing import Any, Dict, Set
from fastapi import WebSocket

logger = logging.getLogger("smart_parking.ws")


class WebSocketManager:
    def __init__(self) -> None:
        self._connections: Set[WebSocket] = set()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections.add(websocket)
        logger.info("Client 3D mới kết nối WebSocket (Tổng: %d)", len(self._connections))

    def disconnect(self, websocket: WebSocket) -> None:
        self._connections.discard(websocket)
        logger.info("Client 3D ngắt kết nối WebSocket (Còn lại: %d)", len(self._connections))

    async def broadcast(self, event: Dict[str, Any]) -> None:
        """Phát tán sự kiện JSON tới tất cả các màn hình 3D đang theo dõi."""
        stale: Set[WebSocket] = set()
        for ws in list(self._connections):
            try:
                await ws.send_json(event)
            except Exception:
                stale.add(ws)
        for ws in stale:
            self._connections.discard(ws)


ws_manager = WebSocketManager()
