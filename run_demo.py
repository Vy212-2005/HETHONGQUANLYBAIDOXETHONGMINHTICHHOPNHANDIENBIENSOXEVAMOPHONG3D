"""
run_demo.py
------------------------------------------------------------------------------
File khởi chạy nhanh 1-lệnh cho Hệ thống Bãi đỗ xe Thông minh 3D GRAND_RIVER_CENTER.

CÁCH CHẠY:
    - Chạy máy cục bộ + mở cho cùng mạng Wi-Fi (LAN):
          python run_demo.py
    - Chạy kèm tạo link HTTPS công khai gửi cho người khác ở bất kỳ đâu:
          python share_public.py   (hoặc nhấp đúp file SHARE_PUBLIC.bat)
"""

import socket
import threading
import time
import webbrowser

import uvicorn

from app.database.connection import SessionLocal, init_db
from scripts.seed_database import seed_all


def find_free_port(preferred: int = 8000) -> int:
    """Ưu tiên cổng 8000; nếu đang bận thì tự động chọn cổng kế tiếp còn trống."""
    for port in range(preferred, preferred + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return preferred


def get_lan_ip() -> str:
    """Lấy địa chỉ IP Wi-Fi / LAN thực của máy để điện thoại/laptop cùng Wi-Fi truy cập."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


def open_browser_later(url: str, delay_sec: float = 1.8) -> None:
    def _worker():
        time.sleep(delay_sec)
        webbrowser.open(url)
    threading.Thread(target=_worker, daemon=True).start()


def main() -> None:
    # 1. Đảm bảo Database & 316 ô đỗ GRAND_RIVER_CENTER luôn sẵn sàng
    init_db()
    with SessionLocal() as db:
        seed_all(db)

    # Mở lắng nghe trên toàn bộ card mạng (0.0.0.0) để thiết bị cùng Wi-Fi / Tunnel đều truy cập được!
    host = "0.0.0.0"
    port = find_free_port(8000)
    lan_ip = get_lan_ip()
    local_url = f"http://localhost:{port}"
    lan_url = f"http://{lan_ip}:{port}"

    print("=" * 78)
    print("  GRAND RIVER CENTER — SMART PARKING 3D DIGITAL TWIN (PYTHON SERVER)")
    print("=" * 78)
    print(f"  [1] Mở trên máy tính này    : {local_url}")
    print(f"  [2] Mở trên điện thoại/WiFi : {lan_url}  (cùng mạng Wi-Fi)")
    print(f"  [3] Tài liệu Swagger API    : {local_url}/docs")
    print("  [4] Tài khoản 2 cổng riêng  :")
    print("      - Bảo vệ / Thu ngân (/guard)   : gate_operator / gate123")
    print("      - Khách gửi xe (/customer)     : customer / customer123")
    print("  [5] Muốn tạo link HTTPS gửi ra ngoài Internet:")
    print("      -> Chạy: python share_public.py  (hoặc nhấp đúp SHARE_PUBLIC.bat)")
    print("  [6] Nhấn Ctrl + C trong cửa sổ này để dừng hệ thống.")
    print("=" * 78)

    open_browser_later(local_url, delay_sec=1.8)
    uvicorn.run(
        "app.main:app",
        host=host,
        port=port,
        reload=True,
        proxy_headers=True,
        forwarded_allow_ips="*",
    )


if __name__ == "__main__":
    main()
