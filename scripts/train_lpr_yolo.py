"""
scripts/train_lpr_yolo.py
------------------------------------------------------------------------------
Script huấn luyện mô hình YOLOv8 / YOLO11 phát hiện biển số xe Việt Nam.

ĐIỂM QUAN TRỌNG KỸ THUẬT:
- Bắt buộc đặt `fliplr=0.0` (tắt lật ngang) và `flipud=0.0` (tắt lật dọc) để bảo toàn
  trật tự ký tự trên biển số xe trong quá trình Data Augmentation.
- Tự động tận dụng GPU NVIDIA CUDA nếu có (máy của bạn đã có PyTorch CUDA 12.6).
- Sau khi huấn luyện xong, tự động sao chép trọng số tốt nhất vào `weights/lpr_best.pt`
  để hệ thống FastAPI tự động sử dụng ngay lần chạy kế tiếp.

CÁCH CHẠY:
    python scripts/train_lpr_yolo.py --data data/datasets/vn_license_plate_yolo/data.yaml --epochs 80
"""

import argparse
import shutil
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
WEIGHTS_OUT = ROOT_DIR / "weights" / "lpr_best.pt"


def train_model(data_yaml: str, base_model: str, epochs: int, imgsz: int, batch: int) -> None:
    import torch
    from ultralytics import YOLO

    yaml_path = Path(data_yaml)
    if not yaml_path.exists():
        raise FileNotFoundError(
            f"Không tìm thấy file cấu hình dataset: {yaml_path}\n"
            "Hãy chạy `python scripts/download_datasets.py --source kaggle-vn-plate` trước."
        )

    device = 0 if torch.cuda.is_available() else "cpu"
    print(f"[INFO] Thiết bị huấn luyện: {'CUDA GPU' if device == 0 else 'CPU'}")
    print(f"[INFO] Base model: {base_model} | Epochs: {epochs} | Image size: {imgsz}")

    model = YOLO(base_model)
    results = model.train(
        data=str(yaml_path),
        epochs=epochs,
        imgsz=imgsz,
        batch=batch,
        device=device,
        project=str(ROOT_DIR / "runs" / "lpr_train"),
        name="vn_plate_detector",
        exist_ok=True,
        # Tăng cường dữ liệu phù hợp môi trường bãi đỗ xe hầm/ngoài trời
        hsv_h=0.015,
        hsv_s=0.5,
        hsv_v=0.4,
        degrees=12.0,
        translate=0.1,
        scale=0.4,
        fliplr=0.0,   # KHÔNG lật ngang biển số!
        flipud=0.0,   # KHÔNG lật dọc biển số!
        patience=20,
    )

    best_pt = Path(results.save_dir) / "weights" / "best.pt"
    if best_pt.exists():
        WEIGHTS_OUT.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(best_pt, WEIGHTS_OUT)
        print(f"[OK] Đã xuất trọng số tối ưu sang: {WEIGHTS_OUT}")
    else:
        print("[WARN] Không tìm thấy best.pt trong thư mục runs.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Huấn luyện YOLO nhận diện biển số xe.")
    parser.add_argument("--data", type=str, required=True, help="Đường dẫn file data.yaml")
    parser.add_argument("--model", type=str, default="yolo11n.pt", help="Trọng số khởi tạo (yolo11n.pt / yolov8n.pt / yolo11s.pt)")
    parser.add_argument("--epochs", type=int, default=80, help="Số epoch huấn luyện")
    parser.add_argument("--imgsz", type=int, default=640, help="Kích thước ảnh đầu vào")
    parser.add_argument("--batch", type=int, default=16, help="Batch size")
    args = parser.parse_args()

    train_model(args.data, args.model, args.epochs, args.imgsz, args.batch)
