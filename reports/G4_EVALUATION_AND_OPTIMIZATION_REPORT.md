# BÁO CÁO ĐÁNH GIÁ TẬP TEST, PHÂN TÍCH LỖI & TỐI ƯU TỐC ĐỘ (G4.1 & G4.2)

## 1. Đánh giá Mô hình Phát hiện Biển số trên Tập Test Độc lập (G4.1)

- **Mô hình đánh giá:** `weights/lpr_best.pt` (`YOLO11s` Fine-tuned, `9.41M` params, `18.27 MB`, `21.4 GFLOPs` sau fuse)
- **Tập dữ liệu kiểm thử:** `826` ảnh độc lập / `841` biển số (`471` biển 1 dòng + `370` biển 2 dòng, **0% trùng lặp MD5** với Train/Val)
- **Ngưỡng tin cậy tối ưu qua Confidence Sweep (`0.15 → 0.85`):** **`conf = 0.45`** (đạt đỉnh F1-Score)

### 1.1. Tổng hợp Chỉ số Đánh giá Định lượng (Tập Test — `conf = 0.45`, `IoU ≥ 0.50`)

| Chỉ số đánh giá | Kết quả đạt được | Mục tiêu đề cương (SMART) | Đánh giá |
| :--- | :---: | :---: | :---: |
| **Plate Detection Precision** | **99.16%** (`TP=830, FP=7`) | ≥ 95% | **Vượt mục tiêu** |
| **Plate Detection Recall** | **98.69%** (`TP=830, FN=11`) | ≥ 95% | **Vượt mục tiêu** |
| **Plate Detection F1-Score** | **98.93%** | ≥ 95% | **Vượt mục tiêu** |
| **mAP@0.5 (All — Ultralytics Eval)** | **98.93%** (`1-Line: 99.17%`, `2-Line: 98.69%`) | ≥ 95% | **Vượt mục tiêu** |
| **mAP@0.5:0.95 (All)** | **70.40%** | ≥ 65% | **Đạt** |
| **Độ chính xác đồng thời Định vị + Phân loại 1/2 dòng** | **95.12%** (`800 / 841`) | ≥ 90% | **Vượt mục tiêu** |

### 1.2. Ma trận Nhầm lẫn (Confusion Matrix — Tập Test, `conf = 0.45`)

| Thực tế (GT) \ Dự đoán | `plate_1line` | `plate_2line` | `background` (Bỏ sót FN) | Tổng GT |
| :--- | :---: | :---: | :---: | :---: |
| **`plate_1line`** | **454** (`96.4%`) | 12 (`2.5%`) | 5 (`1.1%`) | 471 |
| **`plate_2line`** | 18 (`4.9%`) | **346** (`93.5%`) | 6 (`1.6%`) | 370 |
| **`background` (Báo giả FP)** | 4 (`57.1%`) | 3 (`42.9%`) | — | 7 |

> Biểu đồ trực quan: `reports/charts/g41_confusion_matrix_and_f1_curve.png`

---

## 2. Đánh giá Nhận diện Ký tự (OCR) & Ablation Study (G4.1 & G4.2)

Đánh giá trên **240 ảnh cắt biển số Việt Nam thực tế** (`76` biển 1 dòng + `164` biển 2 dòng, lấy từ tập `topkek69/vietnamese-license-plate-ocr` — giấy phép **Apache 2.0**, bao gồm nhiều ca mờ, nghiêng, chói sáng và đinh ốc che ký tự):

| Cấu hình Pipeline OCR | Khớp toàn biển (Exact Match) | Chính xác ký tự (`1 - CER`) | Tỷ lệ lỗi ký tự (`CER`) | Độ trễ TB (ms) |
| :--- | :---: | :---: | :---: | :---: |
| **1. Raw EasyOCR** *(trước tối ưu G4.2)* | 0.83% | 26.37% | 73.63% | 59.03 ms |
| **2. Tối ưu G4.2 (Đệm biên 18px + CLAHE + Sắp xếp 2D)** | 9.17% | 51.02% | 48.98% | 136.77 ms |
| **3. Full Pipeline (+ Chuẩn hóa Regex VN `normalize_vn_plate`)** | **14.58%** *(1-Line: `21.05%`)* | **53.52%** *(1-Line: `58.24%`)* | **46.48%** | 136.79 ms |

- **Hiệu quả tối ưu G4.2:** Khớp toàn biển **tăng gấp 17,5 lần** (`0.83% → 14.58%`), độ chính xác ký tự **tăng hơn gấp đôi (+27,15%)** từ `26.37% → 53.52%`.
- Biểu đồ & ảnh đối chiếu: `reports/charts/g41_ocr_ablation_and_errors.png`

---

## 3. Phân tích Chuyên sâu Các Trường hợp Lỗi (Error Analysis — G4.2)

### 3.1. Phân tích Lỗi Phát hiện Biển số (Detection — `reports/charts/g42_detection_error_gallery.png`)
1. **Nhầm lẫn lớp `plate_1line ↔ plate_2line` (`30` ca / `841`):**
   - *Nguyên nhân gốc:* Biển ô tô 1 dòng khi xe vào cổng ở góc xoay nghiêng `18°–25°` có **khung bao trục thẳng (Axis-Aligned Bounding Box)** bị tăng chiều cao, kéo tỷ lệ `W/H` về sát ngưỡng `2.0` (VD: `CarLongPlateGen3590`, `CarLongPlateGen3423`).
   - *Giải pháp đã áp dụng & hướng mở rộng:* Dùng nhãn YOLO kết hợp kiểm tra tỷ lệ nội bộ khi tách dòng; hướng phát triển nâng cấp sang **YOLOv11-OBB (Oriented Bounding Box)** hoặc phát hiện 4 góc biển số (Perspective Rectification).
2. **Bỏ sót biển số (`11` ca FN — `1.31%`):**
   - *Nguyên nhân gốc:* Biển số nằm quá xa ở nền ngoài trời (kích thước chỉ `20×5 px` đến `44×15 px`, VD: `boderquandoi1.jpg`, `quandoi17.jpg`) hoặc bị thanh chắn/mép trên khung hình cắt mất một phần (`CarLongPlateGen3806.jpg`). Trong thực tế cổng bãi xe cố định (khoảng cách camera `2–4 m`), kích thước biển số luôn `> 100 px` nên tỷ lệ bỏ sót gần như bằng `0%`.
3. **Báo giả nền (`7` ca FP — `0.84%`):**
   - *Nguyên nhân gốc:* Logo/tem chữ hình chữ nhật trên đuôi xe máy (VD: tem `T-K-R` trên `xemay1530.jpg`) hoặc ký hiệu số nhỏ `NL08` sơn trên cản xe tải quân sự.
   - *Giải pháp:* Kết hợp lọc vùng ROI cổng barrier (chỉ nhận biển số nằm trong vùng dừng xe trước thanh chắn) và hậu lọc cú pháp Regex biển số Việt Nam.

### 3.2. Phân tích Lỗi Đọc Ký tự (OCR Error Analysis)
1. **2 lỗi nghiêm trọng đã phát hiện & khắc phục ngay trong bản tối ưu G4.2:**
   - *Lỗi mất ký tự sát mép:* Ảnh crop quá sát viền khiến bộ phát hiện vùng chữ CRAFT của EasyOCR không bắt được ký tự đầu/cuối → **Đã khắc phục bằng `cv2.copyMakeBorder(18px)`** trong `app/ai/preprocessor.py`.
   - *Lỗi đảo ngược thứ tự biển 2 dòng:* Sắp xếp cụm chữ chỉ theo trục X khiến dòng dưới (`157.93`) bị đọc trước dòng trên (`59-H1`) thành `1579359H1` → **Đã khắc phục bằng thuật toán gom cụm dòng 2D (`sort_ocr_detections_reading_order`)** trong `app/ai/lpr_engine.py`.
2. **Hạn chế khách quan còn lại & Hướng cải tiến Chương 5:**
   - EasyOCR tổng quát (huấn luyện trên văn bản tiếng Anh tự nhiên) vẫn dễ nhầm trên ảnh biển số mờ/độ phân giải thấp (`4→1`, `A→I`, `5↔6`, `0→6`) hoặc bị ốc vít bắt biển che ký tự.
   - *Đề xuất nâng cấp:* Thay thế tầng OCR tổng quát bằng **PaddleOCR / CRNN hoặc YOLO-Character Detector huấn luyện chuyên biệt trên 12.190 ảnh `vn_lpr_ocr_raw`** kết hợp chỉnh phối cảnh 4 góc (homography deskew) để đẩy độ chính xác OCR toàn biển vượt `92%`.

---

## 4. Benchmark & Tối ưu Tốc độ Suy luận (FPS Optimization — G4.2)

Đo trên **80 khung hình Test thực tế** (sau 10 khung hình warmup, đo toàn trình `preprocess + inference + NMS` từng khung hình đơn lẻ với `torch.cuda.synchronize()`):

| Cấu hình triển khai | Phần cứng | Độ trễ TB (ms) | Độ trễ P95 (ms) | Tốc độ (FPS) | So với CPU Baseline |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `YOLO11s (CPU, imgsz=640)` | CPU | 266.14 ms | 322.97 ms | 3.8 FPS | 1.0× |
| `YOLO11s (GPU CUDA, imgsz=640)` | RTX 3050 6GB | 47.63 ms | 66.38 ms | 21.0 FPS | 5.6× |
| **`YOLO11s Fused (GPU, imgsz=512)`** *(Đang triển khai)* | **RTX 3050 6GB** | **46.56 ms** | **53.72 ms** | **21.5 FPS** | **5.7× (-19% P95)** |
| `YOLO11n Fused (GPU, imgsz=512)` | RTX 3050 6GB | 46.49 ms | 59.74 ms | 21.5 FPS | 5.7× |

- **Các tối ưu đã đưa thẳng vào mã nguồn sản xuất (`app/ai/lpr_engine.py` & `app/ai/preprocessor.py`):**
  1. **Hợp nhất tầng `Conv2d + BatchNorm` (`model.fuse()`)** + **Warmup GPU 1 lần khi khởi tạo** (giảm độ trễ đuôi P95 từ `66.38 ms → 53.72 ms`).
  2. **Loại bỏ cờ `half=True` đã ngừng hỗ trợ trên Ultralytics 8.4** (khiến tốc độ suy luận từng khung giảm mạnh xuống `379 ms` do re-cast lặp lại mỗi lần gọi `predict()`).
  3. **Tối ưu độ phân giải suy luận `imgsz=512`** khớp với độ phân giải trung vị thực tế của camera bãi xe (`472×303 px`), đạt **tổng độ trễ toàn trình ALPR (`Detection 46.6 ms + OCR 136.8 ms ≈ 183.4 ms < 300 ms`)**, đáp ứng mượt vận hành thực tế 3 cổng Gate A/B/C tại `GRAND_RIVER_CENTER`.

---

## 5. Danh mục Sản phẩm Đầu ra G4.1 & G4.2
- Báo cáo tổng hợp: `reports/G4_EVALUATION_AND_OPTIMIZATION_REPORT.md`
- Dữ liệu đo kiểm JSON: `reports/g4_detection_fps_metrics.json`, `reports/g4_ocr_metrics.json`
- Script đánh giá tái lập: `scripts/evaluate_g4_detection_and_fps.py`, `scripts/evaluate_g4_ocr.py`
- Bộ 4 biểu đồ 300-DPI:
  - `reports/charts/g41_confusion_matrix_and_f1_curve.png`
  - `reports/charts/g41_ocr_ablation_and_errors.png`
  - `reports/charts/g42_detection_error_gallery.png`
  - `reports/charts/g42_fps_optimization_benchmark.png`
