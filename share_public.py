"""
share_public.py
------------------------------------------------------------------------------
CÔNG CỤ CHIA SẺ LINK HTTPS CÔNG KHAI TỨC THÌ (PUBLIC TUNNEL + WI-FI LAN)
Cho phép giảng viên, bạn bè hoặc điện thoại 4G ở BẤT KỲ ĐÂU truy cập trực tiếp
vào hệ thống Smart Parking 3D + AI YOLO11s (chạy trên GPU máy bạn!) mà không cần thuê VPS.

CƠ CHẾ TỰ ĐỘNG (KHÔNG CẦN ĐĂNG KÝ TÀI KHOẢN):
    1. Khởi chạy FastAPI 3D Server trên 0.0.0.0:8000 (hoặc dùng lại nếu server đã chạy sẵn).
    2. Tự mở đường hầm HTTPS bảo mật hỗ trợ đầy đủ WebSocket 3D (`wss://`) & Webcam:
         - Ưu tiên 1: `cloudflared` (Cloudflare Quick Tunnel -> https://xxx.trycloudflare.com)
         - Ưu tiên 2: `ssh` có sẵn trên Windows -> `localhost.run` (https://xxx.lhr.life, không cần cài gì!)
    3. Tự động copy link HTTPS công khai vào Clipboard (Ctrl + V gửi Zalo/Messenger ngay!).
"""

from __future__ import annotations

import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ANSI_RE = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")


def get_lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


def is_smart_parking_alive(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/stats", timeout=1.5) as resp:
            return resp.status == 200
    except Exception:
        return False


def find_free_port(preferred: int = 8000) -> int:
    if is_smart_parking_alive(preferred):
        return preferred
    for port in range(preferred, preferred + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return preferred


def copy_to_clipboard(text: str) -> bool:
    try:
        subprocess.run(["clip"], input=text.encode("utf-8"), check=True)
        return True
    except Exception:
        return False


def find_cloudflared() -> str | None:
    local_bin = BASE_DIR / "tools" / "cloudflared.exe"
    if local_bin.exists():
        return str(local_bin)
    return shutil.which("cloudflared")


def print_share_banner(public_url: str, lan_ip: str, port: int, provider: str) -> None:
    copied = copy_to_clipboard(public_url)
    print("\n" + "=" * 80)
    print(f"  [THANH CONG] DA MO LINK CONG KHAI TOAN CAU ({provider})")
    print("=" * 80)
    print(f"  >>> LINK GUI CHO BAN BE / THAY CO : {public_url}")
    if copied:
        print("      (Da tu dong COPY link vao Clipboard — bam Ctrl+V de gui Zalo/Messenger!)")
    print("-" * 80)
    print(f"  * Cong Dang nhap chung            : {public_url}/login")
    print(f"  * Tram Bao ve / Thu ngan (3D)     : {public_url}/guard   (gate_operator / gate123)")
    print(f"  * Cong Khach gui xe (Find My Car) : {public_url}/customer (customer / customer123)")
    print(f"  * Link cung mang Wi-Fi (LAN)      : http://{lan_ip}:{port}")
    print("-" * 80)
    print("  [LUU Y] Giu cua so nay mo trong suot thoi gian nguoi khac dang xem.")
    print("          Nhan Ctrl + C de tat chia se & dung may chu.")
    print("=" * 80 + "\n", flush=True)


def run_tunnel(port: int, lan_ip: str) -> None:
    cf_bin = find_cloudflared()
    if cf_bin:
        provider = "Cloudflare Quick Tunnel"
        cmd = [cf_bin, "tunnel", "--url", f"http://127.0.0.1:{port}", "--no-autoupdate"]
        url_pattern = re.compile(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com")
    else:
        ssh_bin = shutil.which("ssh")
        if not ssh_bin:
            print("[LOI] Khong tim thay cloudflared hoac ssh tren may.")
            print("      Hay cai Cloudflare Tunnel bang lenh: winget install Cloudflare.cloudflared")
            return
        provider = "SSH Tunnel (localhost.run)"
        null_hosts = "NUL" if os.name == "nt" else "/dev/null"
        cmd = [
            ssh_bin,
            "-o", "StrictHostKeyChecking=no",
            "-o", f"UserKnownHostsFile={null_hosts}",
            "-o", "ServerAliveInterval=30",
            "-o", "ExitOnForwardFailure=yes",
            "-R", f"80:127.0.0.1:{port}",
            "nokey@localhost.run",
        ]
        url_pattern = re.compile(r"https://[a-zA-Z0-9.-]+\.(?:lhr\.life|localhost\.run)")

    print(f"[2/2] Dang ket noi duong ham HTTPS cong khai qua {provider}...")
    if not cf_bin:
        print("      (Meo: Neu muon toc do cao hon nua, co the cai them: winget install Cloudflare.cloudflared)")

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )
    announced = False
    try:
        assert proc.stdout is not None
        for raw_line in proc.stdout:
            clean = ANSI_RE.sub("", raw_line).strip()
            if not clean:
                continue
            m = url_pattern.search(clean)
            if m and not announced:
                announced = True
                print_share_banner(m.group(0), lan_ip, port, provider)
            elif not announced and ("error" in clean.lower() or "refused" in clean.lower() or "denied" in clean.lower()):
                print(f"  [Tunnel] {clean}", flush=True)
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                proc.kill()


def main() -> None:
    os.chdir(str(BASE_DIR))
    lan_ip = get_lan_ip()
    port = find_free_port(8000)

    server_proc = None
    if is_smart_parking_alive(port):
        print(f"[1/2] Phat hien may chu Smart Parking dang chay san tren cong {port} -> Su dung luon!")
    else:
        print(f"[1/2] Dang khoi dong may chu Smart Parking 3D (0.0.0.0:{port})...")
        server_proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "0.0.0.0",
                "--port",
                str(port),
                "--proxy-headers",
                "--forwarded-allow-ips",
                "*",
            ],
            cwd=str(BASE_DIR),
        )
        ready = False
        for _ in range(45):
            if is_smart_parking_alive(port):
                ready = True
                break
            if server_proc.poll() is not None:
                break
            time.sleep(0.5)
        if not ready:
            print("[LOI] May chu FastAPI khong khoi dong duoc. Vui long kiem tra log phia tren.")
            if server_proc and server_proc.poll() is None:
                server_proc.terminate()
            return
        print(f"      May chu da san sang tai http://localhost:{port} va http://{lan_ip}:{port}")

    try:
        run_tunnel(port, lan_ip)
    except KeyboardInterrupt:
        print("\nDang dong duong ham chia se & tat may chu...")
    finally:
        if server_proc and server_proc.poll() is None:
            server_proc.terminate()
            try:
                server_proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                server_proc.kill()
        print("Da dung he thong an toan.")


if __name__ == "__main__":
    main()
