import os
import sys
import time
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

# Thêm thư mục gốc dự án (C:\SmartParking3D) vào sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.main import app


def test_crud_and_latency():
    with TestClient(app) as client:
        # Warm-up 1 request đầu để khởi tạo kết nối ODBC pool tới MS SQL Server
        _ = client.get("/api/v1/slots")

        # 1. Đo latency API lấy danh sách ô đỗ
        t0 = time.perf_counter()
        res_slots = client.get("/api/v1/slots")
        lat_slots = (time.perf_counter() - t0) * 1000

        # 2. Đo latency API truy vấn lịch sử (tận dụng Index entry_time)
        t0 = time.perf_counter()
        res_records = client.get("/api/v1/records?limit=20")
        lat_records = (time.perf_counter() - t0) * 1000

        print(f"\n[BENCHMARK API] GET /slots: {lat_slots:.2f} ms | GET /records: {lat_records:.2f} ms")

        assert res_slots.status_code == 200
        assert res_slots.json()["total_slots"] >= 8
        assert res_records.status_code == 200
        assert lat_slots < 150.0, f"Latency GET /slots quá cao: {lat_slots:.2f}ms"
        assert lat_records < 150.0, f"Latency GET /records quá cao: {lat_records:.2f}ms"


def test_tariffs_endpoint():
    with TestClient(app) as client:
        res = client.get("/api/v1/tariffs")
        assert res.status_code == 200
        assert len(res.json()) >= 1


def test_vehicle_entry_and_exit_flow():
    with TestClient(app) as client:
        # 1. Warm-up 1 lượt vào/ra để SQL Server nạp sẵn Execution Plan vào Connection Pool
        client.post("/api/v1/parking/entry", json={"license_plate": "99A00000", "lot_id": 1})
        client.post("/api/v1/parking/exit", json={"license_plate": "99A00000"})

        # 2. Đo độ trễ trung bình qua 3 lượt xe vào/ra thực tế
        entry_times = []
        exit_times = []

        for i in range(1, 4):
            test_plate = f"99A8888{i}"

            t0 = time.perf_counter()
            entry_res = client.post("/api/v1/parking/entry", json={"license_plate": test_plate, "lot_id": 1})
            entry_times.append((time.perf_counter() - t0) * 1000)

            assert entry_res.status_code == 200
            assert entry_res.json()["license_plate"] == test_plate

            t0 = time.perf_counter()
            exit_res = client.post("/api/v1/parking/exit", json={"license_plate": test_plate})
            exit_times.append((time.perf_counter() - t0) * 1000)

            assert exit_res.status_code == 200
            assert exit_res.json()["total_fee"] >= 0

        avg_entry = sum(entry_times) / len(entry_times)
        avg_exit = sum(exit_times) / len(exit_times)
        print(f"\n[BENCHMARK API] POST /entry (TB): {avg_entry:.2f} ms | POST /exit (TB): {avg_exit:.2f} ms")

        assert avg_entry < 150.0, f"Latency trung bình POST /entry quá cao: {avg_entry:.2f}ms"
        assert avg_exit < 150.0, f"Latency trung bình POST /exit quá cao: {avg_exit:.2f}ms"


def test_websocket_connection():
    with TestClient(app) as client:
        with client.websocket_connect("/ws/parking-status") as ws:
            data = ws.receive_json()
            assert data["event"] == "PARKING_STATUS_UPDATE"
            assert "slots" in data


def test_alpr_process_frame_integration():
    """Kiểm thử tích hợp End-to-End Ngày 13: Gửi ảnh -> AI đọc biển số -> Tự động Check-in/Check-out"""
    sample_imgs = list(Path("datasets").rglob("*.jpg")) + list(Path("datasets").rglob("*.png"))
    if not sample_imgs:
        pytest.skip("Không tìm thấy ảnh mẫu trong thư mục datasets/")

    with TestClient(app) as client:
        # Tìm 1 ảnh đọc được biển số hợp lệ để test luồng vào/ra
        for img_path in sample_imgs[:10]:
            with open(img_path, "rb") as f:
                res_in = client.post(
                    "/api/v1/alpr/process-frame",
                    files={"file": (img_path.name, f, "image/jpeg")},
                    data={"direction": "entry", "lot_id": 1},
                )
            if res_in.status_code == 200:
                payload = res_in.json()
                plate = payload["ai_detection"]["plate_number"]
                assert len(plate) >= 7
                assert payload["parking_action"]["assigned_slot"].startswith("A")

                # Cho xe ra ngay sau khi test để trả lại ô trống cho CSDL
                res_out = client.post("/api/v1/parking/exit", json={"license_plate": plate})
                assert res_out.status_code == 200
                print(f"[ALPR API OK] Ảnh '{img_path.name}' -> Biển số: {plate} -> Slot: {payload['parking_action']['assigned_slot']}")
                return

        pytest.fail("Không nhận diện được biển số nào trong 10 ảnh mẫu đầu tiên.")