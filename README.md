# HỆ THỐNG QUẢN LÝ BÃI ĐỖ XE THÔNG MINH TÍCH HỢP NHẬN DIỆN BIỂN SỐ XE VÀ MÔ PHỎNG 3D

## Giới thiệu

Đây là dự án đồ án xây dựng hệ thống quản lý bãi đỗ xe thông minh (GRAND RIVER CENTER) tích hợp trí tuệ nhân tạo nhận diện biển số xe tự động (ALPR) và mô phỏng không gian 3D Digital Twin theo thời gian thực. Hệ thống giúp tự động hóa quy trình kiểm soát phương tiện ra/vào, tăng cường an ninh chống gian lận, trực quan hóa toàn bộ bãi đỗ xe 3D và hỗ trợ khách hàng tìm xe, thanh toán nhanh chóng.

## Chức năng chính

- Nhận diện biển số xe Việt Nam tự động 1 dòng / 2 dòng từ ảnh tải lên, Webcam Live, ảnh thực tế và Camera RTSP
- Phân loại tự động loại xe (Ô tô, Xe máy, Xe máy điện), kiểu dáng, hãng xe, màu sơn và so khớp khuôn mặt tài xế cổng vào/ra để chống gian lận biển số giả
- Mô phỏng 3D Digital Twin khuôn viên GRAND RIVER CENTER (316 ô đỗ chia 8 khu vực quanh TTTM, 8 chốt kiểm soát, tài xế đi bộ từ xe vào TTTM, thời tiết động, chế độ lái thử Driver POV, tua lại lịch sử Time-lapse và mô phỏng giờ cao điểm)
- Trung tâm giám sát Camera CCTV 16 kênh thời gian thực (1 Cam / Lưới 4 Cam 2×2) và Camera trần AI tự phát hiện trạng thái trống/có xe trên từng ô đỗ (Slot Occupancy ROI)
- Thanh toán VietQR động chuẩn NAPAS 247 tích hợp Webhook (SePay / PayOS / VNPay / MoMo) tự động xác nhận thanh toán và mở Barrier
- Phân quyền xác thực JWT (HS256) tách biệt 2 cổng độc lập: Trạm Bảo vệ / Thu ngân (`/guard`) và Cổng Khách gửi xe Find My Car (`/customer`) kèm bản đồ dẫn đường đi bộ 2D từ 4 sảnh TTTM

## Công nghệ sử dụng

- Python (ngôn ngữ chính để xây dựng hệ thống Backend, xử lý dữ liệu và mô hình AI)
- Ultralytics YOLO11, OpenCV & EasyOCR (nhận diện biển số xe, thuộc tính phương tiện, khuôn mặt tài xế và trạng thái ô đỗ)
- FastAPI & WebSocket (xây dựng REST API, xác thực JWT, Webhook thanh toán và đồng bộ dữ liệu thời gian thực)
- SQLAlchemy & SQLite (quản lý cơ sở dữ liệu 9 bảng chuẩn 3NF lưu trữ phương tiện, ô đỗ, phiên gửi xe, giao dịch và nhật ký AI)
- Three.js & Blender 3D (dựng và hiển thị mô phỏng 3D Digital Twin khuôn viên GRAND RIVER CENTER trên trình duyệt)
- Antigravity (hỗ trợ xử lý logic, cấu trúc chương trình và tối ưu hóa hệ thống)

## Link demo hệ thống

- Chạy cục bộ / Wi-Fi LAN: chạy `python run_demo.py` → mở `http://localhost:8000`
- Tạo link HTTPS công khai tức thì: nhấp đúp `SHARE_PUBLIC.bat` (hoặc chạy `python share_public.py`)
- Tài khoản trải nghiệm:
  - Trạm Bảo vệ / Thu ngân (`/guard`): `gate_operator` / `gate123`
  - Cổng Khách gửi xe (`/customer`): `customer` / `customer123`

## Tác giả

Nguyễn Ngọc Phương Vy - DH23TIN05 - 234849 Sinh viên ngành Công nghệ Thông tin Trường Đại học Nam Cần Thơ
