# Hệ thống Quản lý Bãi đỗ xe Thông minh tích hợp AI Nhận diện Biển số & Mô phỏng 3D (`GRAND_RIVER_CENTER`)

Hệ thống quản lý bãi đỗ xe thông minh xây dựng bằng **Python (FastAPI + SQLAlchemy 2.0 + Ultralytics YOLO + OpenCV + EasyOCR + WebSocket + Three.js 3D Digital Twin)**.

---

## 1. Cấu trúc thư mục dự án

```text
c:\SmartParking\
├── app/
│   ├── config.py                # Cấu hình trung tâm (.env)
│   ├── main.py                  # Entrypoint FastAPI + Static 3D + WebSocket Hub
│   ├── database/
│   │   ├── connection.py        # SQLAlchemy Engine (SQLite mặc định / PostgreSQL sẵn sàng)
│   │   └── models.py            # Thiết kế 9 bảng chuẩn 3NF có ràng buộc khóa ngoại
│   ├── schemas/parking.py       # Pydantic Input/Output Validation
│   ├── ai/
│   │   ├── preprocessor.py      # Tiền xử lý ảnh biển số (CLAHE, tách 1 dòng / 2 dòng VN)
│   │   ├── lpr_engine.py        # Pipeline YOLO + EasyOCR + VN Regex Post-processing
│   │   └── slot_detector.py     # Phát hiện trạng thái ô đỗ bằng ROI Polygon (PKLot/CNRPark)
│   ├── services/
│   │   ├── parking_service.py   # Nghiệp vụ Check-in / Check-out / Blacklist / Tính phí
│   │   └── model3d_service.py   # Tự động nạp mô hình 3D GRAND_RIVER_CENTER.*
│   ├── realtime/ws_manager.py   # Kênh đồng bộ thời gian thực sang 3D Digital Twin
│   ├── api/routes.py            # Toàn bộ REST API (/docs)
│   └── web/                     # Giao diện Control Center + Engine 3D Three.js
├── assets/models/               # ĐẶT FILE 3D GRAND_RIVER_CENTER.* TẠI ĐÂY
├── scripts/
│   ├── seed_database.py         # Khởi tạo dữ liệu nền bãi đỗ xe
│   ├── download_datasets.py     # Tải bộ dataset huấn luyện AI chính thống
│   └── train_lpr_yolo.py        # Huấn luyện mô hình YOLO phát hiện biển số
└── tests/
    └── test_parking_flow.py     # Bộ kiểm thử tự động toàn bộ luồng dữ liệu
```

---

## 2. Hướng dẫn chạy nhanh (2 bước)

Mô hình 3D thực tế **`GRAND_RIVER_CENTER.glb`** (Phương án B — 315 × 170 m) và **596 ô đỗ xe** (`P1–P3 + 4 ô EV`) cùng **6 Camera ALPR cổng Gate A/B/C** đã được tích hợp sẵn trong dự án.

### Bước 1: Khởi tạo / Nạp lại cơ sở dữ liệu (tùy chọn, đã nạp sẵn)
```powershell
python scripts/seed_database.py --reset
```

### Bước 2: Khởi động máy chủ Smart Parking 3D
```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
Mở trình duyệt truy cập:
- **Trung tâm điều khiển & Mô phỏng 3D:** `http://127.0.0.1:8000`
- **Tài liệu API Swagger UI:** `http://127.0.0.1:8000/docs`

---

## 3. Quy trình Dữ liệu & Huấn luyện AI (G2.1 → G3.1)
```powershell
# 1. Tải bộ dữ liệu biển số Việt Nam chính thống (MIT & Apache 2.0)
python scripts/download_datasets.py --source all

# 2. Làm sạch, lọc trùng MD5, cân bằng lớp, Augmentation & chia Train/Val/Test + xuất biểu đồ
python scripts/prepare_dataset_g22.py

# 3. Huấn luyện YOLO trên GPU (tự xuất ra weights/lpr_best.pt)
python scripts/train_lpr_yolo.py --data data/datasets/vn_lpr_standardized/data.yaml --epochs 80
```

## 4. Chạy bộ kiểm thử tự động
```powershell
pytest -v
```
