# BÁO CÁO HUẤN LUYỆN & SO SÁNH MÔ HÌNH NHẬN DIỆN BIỂN SỐ (G3.1 & G3.2)

## 1. Thiết lập môi trường & Tập dữ liệu huấn luyện
- **Phần cứng huấn luyện:** `NVIDIA GeForce RTX 3050 6GB Laptop GPU` (PyTorch `2.13.0+cu126`, CUDA AMP Mixed Precision)
- **Tập dữ liệu chuẩn hóa (G2.2):** `data/datasets/vn_lpr_standardized/data.yaml`
  - Train: **6.441 ảnh** (`3.297` biển 1 dòng + `3.297` biển 2 dòng, tỷ lệ cân bằng `1.00 : 1`)
  - Validation: **1.651 ảnh gốc** · Test độc lập: **826 ảnh gốc** (`0% Data Leakage`)

## 2. Cấu hình Siêu tham số 2 Phiên bản Thử nghiệm
| Tham số | Phiên bản 1 — Baseline (G3.1) | Phiên bản 2 — Fine-tuned (G3.2) |
| :--- | :--- | :--- |
| **Kiến trúc** | `YOLO11n` (2.61M params, 5.23 MB) | `YOLO11s` (9.43M params, 18.27 MB) |
| **Optimizer** | `SGD` (`lr0 = 0.01`) | `AdamW` (`lr0 = 0.0015`, `weight_decay = 0.0005`) |
| **Lịch trình LR** | Tuyến tính mặc định (10 epochs, `imgsz=512`) | **Cosine Annealing (`cos_lr = True`)** + Warmup 2 epoch (10 epochs, `imgsz=512`) |
| **Augmentation bãi xe** | `mosaic=0.0` + tắt lật (`fliplr=0.0, flipud=0.0`) | `mosaic=0.35`, **`close_mosaic=3`**, tăng cường sáng hầm xe (`hsv_v=0.45`, `degrees=10°`, `fliplr=0.0`) |

## 3. Bảng So sánh Hiệu năng Thực nghiệm (Tập Test độc lập — 826 ảnh / 841 biển số)
| Chỉ số đánh giá | v1: YOLO11n Baseline | v2: YOLO11s Fine-tuned | Chênh lệch (v2 vs v1) |
| :--- | :---: | :---: | :---: |
| **Precision** | 97.87% | 95.64% | -2.23% |
| **Recall** | 93.88% | 96.35% | +2.47% |
| **F1-Score** | 95.83% | 96.00% | **+0.17%** |
| **mAP@0.5 (All)** | 98.77% | 98.93% | **+0.16%** |
| **mAP@0.5:0.95 (All)** | 70.24% | 70.40% | **+0.16%** |
| **mAP@0.5 (`plate_1line`)** | 98.92% | 99.17% | +0.25% |
| **mAP@0.5 (`plate_2line`)** | 98.63% | 98.69% | +0.06% |
| **Thời gian suy luận (ms/ảnh)** | 2.90 ms | 5.72 ms | +2.82 ms |
| **Tốc độ suy luận (FPS)** | 344.5 FPS | 174.8 FPS | -169.7 FPS |

## 4. Kết luận lựa chọn mô hình triển khai
- Dựa trên chỉ số `mAP@0.5:0.95` trên tập **Validation** (`v1`: `70.36%` vs `v2`: `70.63%`), hệ thống tự động chọn **`v2_yolo11s_finetuned`** làm mô hình sản xuất và sao chép vào **`weights/lpr_best.pt`** để tích hợp trực tiếp vào `app/ai/lpr_engine.py`.

## 5. Sản phẩm đầu ra (Deliverables)
- Trọng số mô hình: `weights/v1_yolo11n_baseline.pt`, `weights/v2_yolo11s_finetuned.pt`, **`weights/lpr_best.pt`**
- Biểu đồ hội tụ Loss / mAP: `reports/charts/g31_training_curves_v1_v2.png`
- Biểu đồ so sánh phiên bản: `reports/charts/g32_model_comparison.png`
- Log & Biểu đồ Ultralytics gốc: `runs/g3_experiments/v1_yolo11n_baseline/` và `runs/g3_experiments/v2_yolo11s_finetuned/`
