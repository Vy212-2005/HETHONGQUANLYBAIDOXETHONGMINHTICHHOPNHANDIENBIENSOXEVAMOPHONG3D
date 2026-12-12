# BÁO CÁO CHUẨN HÓA DỮ LIỆU & THỐNG KÊ LỚP (G2.1 & G2.2)

## 1. Nguồn dữ liệu chính thống & minh bạch (G2.1)
| STT | Bộ dữ liệu | Link chính thức | Giấy phép | Mục đích |
| :-: | :--- | :--- | :--- | :--- |
| 1 | Vietnamese License Plate Detection | https://www.kaggle.com/datasets/miahuynh04/vietnamese-license-plate-detection | **MIT** | Huấn luyện & kiểm thử mô hình YOLO phát hiện biển số 1 dòng / 2 dòng |
| 2 | Vietnamese License Plate OCR | https://www.kaggle.com/datasets/topkek69/vietnamese-license-plate-ocr | **Apache 2.0** | Đánh giá độ chính xác đọc ký tự OCR (G4.1) |

## 2. Kết quả Kiểm tra Chất lượng & Làm sạch Dữ liệu (Data Hygiene)
- Tổng số ảnh thô quét được: **8,259** ảnh
- Ảnh trùng lặp MD5 đã loại bỏ (chống rò rỉ dữ liệu): **4** ảnh
- Ảnh lỗi/hỏng không đọc được: **0** ảnh
- Ảnh thiếu nhãn hoặc nhãn rỗng bị loại: **0** ảnh
- Số dòng bounding box sai định dạng đã lọc bỏ: **0**
- **Tập ảnh sạch duy nhất sau chuẩn hóa:** **8,255 ảnh** (**8,446 biển số**)
- Độ phân giải trung vị: **472 × 303 px** (dải rộng `216–4653 px`)
- Kiểm tra chồng lấn MD5 giữa Train / Val / Test: **0 ảnh trùng (0% Data Leakage)**
- Bộ OCR độc lập đi kèm: **12,190 ảnh cắt biển số**

## 3. Phân tầng chia tập & Cân bằng lớp bằng Augmentation (G2.2)
- Quy tắc gán lớp hình học chuẩn Việt Nam (dựa trên tỷ lệ khung hình pixel `W / H`):
  - `0: plate_1line` — Biển số dài 1 dòng (`W / H ≥ 2.0`, ô tô)
  - `1: plate_2line` — Biển số vuông 2 dòng (`W / H < 2.0`, ô tô & xe máy)
- Cân bằng lớp trên tập **Train**: trước cân bằng có `3297` biển 1 dòng vs `2621` biển 2 dòng → đã bổ sung **663 ảnh tăng cường** chuyên biệt cho bãi đỗ xe (`low_light`, `bright_glare`, `motion_blur`, `clahe_sharp`, `slight_affine`, **tắt hoàn toàn lật ngang `fliplr = 0.0`**) CHỈ trên tập Train (giữ nguyên 100% ảnh gốc cho Val và Test).

| Tập dữ liệu | Số ảnh cuối | Tổng biển số | `plate_1line` (Lớp 0) | `plate_2line` (Lớp 1) | Tỷ lệ 1-Line / 2-Line |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Train (70% + Cân bằng)** | 6,441 | 6,594 | 3,297 | 3,297 | 1.00 : 1 |
| **Validation (20% gốc)** | 1,651 | 1,687 | 939 | 748 | 1.26 : 1 |
| **Test (10% gốc)** | 826 | 841 | 471 | 370 | 1.27 : 1 |

## 4. Sản phẩm đầu ra sẵn sàng cho G3.1 (Huấn luyện YOLO)
- File cấu hình huấn luyện: `data/datasets/vn_lpr_standardized/data.yaml`
- Biểu đồ phân bố & cân bằng lớp: `reports/charts/g22_split_and_balance.png`
- Biểu đồ phân tích hình học Bounding Box: `reports/charts/g22_bbox_geometry_analysis.png`
- Lưới ảnh kiểm chứng nhãn mẫu: `reports/charts/g22_sample_annotations.png`
- Minh họa chiến lược Augmentation bãi xe: `reports/charts/g22_augmentation_preview.png`
