"""
scripts/download_datasets.py
------------------------------------------------------------------------------
Script chuẩn hóa quy trình tải các bộ dữ liệu huấn luyện AI CHÍNH THỐNG, MINH BẠCH
(có giấy phép mở MIT / Apache 2.0 / CC BY) cho hệ thống Nhận diện Biển số xe Việt Nam:

1. Detection (Phát hiện khung biển số 1 dòng & 2 dòng Việt Nam - Chuẩn YOLO):
   - Nguồn: https://www.kaggle.com/datasets/miahuynh04/vietnamese-license-plate-detection
   - Giấy phép: MIT License (~334.5 MB, ảnh gốc chưa bị trộn augmentation gây data leakage)
2. OCR Benchmark (Đọc ký tự biển số Việt Nam - Phục vụ kiểm thử OCR & đánh giá G4.1):
   - Nguồn: https://www.kaggle.com/datasets/topkek69/vietnamese-license-plate-ocr
   - Giấy phép: Apache 2.0 (~35.4 MB)
3. Các nguồn tham chiếu học thuật quốc tế (Trích dẫn trong báo cáo):
   - Google Open Images V7: https://storage.googleapis.com/openimages/web/index.html (CC BY 4.0)
   - CCPD (ECCV 2018):      https://github.com/detectRecog/CCPD (MIT)
   - UFPR-ALPR (IJCNN 18):  https://github.com/raysonlaroca/ufpr-alpr-dataset (Academic)
   - CNRPark+EXT / MetaPKLot: http://cnrpark.it/ · https://huggingface.co/datasets/DSBD-Research/MetaPKLot-Dataset

CÁCH CHẠY:
    python scripts/download_datasets.py --source all
"""

import argparse
import shutil
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT_DIR / "data" / "datasets" / "raw"


def download_kaggle_dataset(slug: str, dest_name: str) -> Path:
    """Tải bộ dữ liệu công khai có giấy phép mở từ Kaggle qua kagglehub."""
    import kagglehub

    print(f"[INFO] Đang tải Kaggle dataset: {slug} ...")
    cached_path = Path(kagglehub.dataset_download(slug))
    target_dir = RAW_DIR / dest_name
    target_dir.mkdir(parents=True, exist_ok=True)
    print(f"[INFO] Đang đồng bộ về {target_dir} ...")
    shutil.copytree(cached_path, target_dir, dirs_exist_ok=True)
    print(f"[OK] Hoàn tất: {target_dir}")
    return target_dir


def print_official_sources() -> None:
    print(
        """
===============================================================================
DANH MỤC NGUỒN DATASET AI CHÍNH THỐNG & GIẤY PHÉP MỞ (G2.1)
===============================================================================
1. Phát hiện Biển số Việt Nam (YOLO Detection - MIT License):
   - https://www.kaggle.com/datasets/miahuynh04/vietnamese-license-plate-detection

2. Nhận diện Ký tự Biển số Việt Nam (OCR Evaluation - Apache 2.0):
   - https://www.kaggle.com/datasets/topkek69/vietnamese-license-plate-ocr

3. Tập dữ liệu tham chiếu học thuật quốc tế:
   - Google Open Images V7: https://storage.googleapis.com/openimages/web/index.html
   - CCPD (ECCV 2018):      https://github.com/detectRecog/CCPD
   - UFPR-ALPR (IJCNN 18):  https://github.com/raysonlaroca/ufpr-alpr-dataset
   - CNRPark+EXT:           http://cnrpark.it/
   - MetaPKLot (HF):        https://huggingface.co/datasets/DSBD-Research/MetaPKLot-Dataset

Lệnh tải trọn bộ G2.1:
   python scripts/download_datasets.py --source all
===============================================================================
"""
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Tải nguồn dataset AI chính thống cho G2.1.")
    parser.add_argument(
        "--source",
        choices=["info", "detection", "ocr", "all"],
        default="info",
        help="Chọn nguồn tải dữ liệu.",
    )
    args = parser.parse_args()
    if args.source in ("detection", "all"):
        download_kaggle_dataset("miahuynh04/vietnamese-license-plate-detection", "vn_lpr_detection_raw")
    if args.source in ("ocr", "all"):
        download_kaggle_dataset("topkek69/vietnamese-license-plate-ocr", "vn_lpr_ocr_raw")
    if args.source == "info":
        print_official_sources()
