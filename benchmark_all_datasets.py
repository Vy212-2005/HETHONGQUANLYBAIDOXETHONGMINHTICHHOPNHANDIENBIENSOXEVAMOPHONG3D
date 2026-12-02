import csv
import os
import time
from pathlib import Path
import yaml
from ultralytics import YOLO
from alpr_pipeline import VietnamALPR

DATASETS_TO_TEST = [
    ("1. Roboflow Official", "dataset_official.yaml"),
    ("2. Roboflow Open (Biiii)", "dataset_biiii.yaml"),
    ("3. Academic Benchmark (trungdinh22)", "dataset_trungdinh.yaml"),
]

MAX_E2E_SAMPLES = 50  # Số ảnh kiểm thử toàn luồng (End-to-End) mỗi dataset


def resolve_split_images(yaml_path: str):
    with open(yaml_path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    base_path = Path(cfg.get("path", "."))
    for split_name in ("test", "val"):
        rel_dir = cfg.get(split_name)
        if rel_dir:
            img_dir = base_path / rel_dir
            if img_dir.exists():
                imgs = sorted(
                    list(img_dir.glob("*.jpg"))
                    + list(img_dir.glob("*.png"))
                    + list(img_dir.glob("*.jpeg"))
                )
                if imgs:
                    return split_name, imgs
    return None, []


def run_multi_dataset_benchmark():
    model_path = "models/best.pt"
    alpr = VietnamALPR(model_path=model_path)
    detector = getattr(alpr, "detector", None) or getattr(alpr, "model", None) or YOLO(model_path)

    os.makedirs("test_outputs", exist_ok=True)
    summary_rows = []

    print("\n" + "=" * 90)
    print("BÁO CÁO ĐÁNH GIÁ CHÉO TRÊN 3 BỘ DỮ LIỆU BIỂN SỐ XE VIỆT NAM")
    print("=" * 90)

    for label, yaml_file in DATASETS_TO_TEST:
        if not os.path.exists(yaml_file):
            print(f"[BỎ QUA] Không tìm thấy file cấu hình: {yaml_file}")
            continue

        split_name, all_imgs = resolve_split_images(yaml_file)
        if not all_imgs:
            print(f"[BỎ QUA] {label}: Thư mục ảnh '{yaml_file}' đang trống.")
            continue

        print(f"\n>>> Đang đánh giá: {label} ({len(all_imgs)} ảnh ở tập '{split_name}')...")

        # 1. Đánh giá tầng phát hiện YOLOv11 (Precision, Recall, mAP@0.5)
        val_metrics = detector.val(data=yaml_file, split=split_name, verbose=False)
        precision = float(getattr(val_metrics.box, "mp", 0.0)) * 100
        recall = float(getattr(val_metrics.box, "mr", 0.0)) * 100
        map50 = float(getattr(val_metrics.box, "map50", 0.0)) * 100

        # 2. Đánh giá toàn luồng End-to-End (Đọc biển số chuẩn Regex VN & tốc độ ms/frame)
        sample_imgs = all_imgs[:MAX_E2E_SAMPLES]
        alpr.predict_image(str(sample_imgs[0]))  # Warm-up 1 ảnh đầu

        success_count = 0
        total_ms = 0.0
        for img_path in sample_imgs:
            t0 = time.perf_counter()
            preds = alpr.predict_image(str(img_path))
            total_ms += (time.perf_counter() - t0) * 1000

            if isinstance(preds, dict):
                preds = [preds]
            if preds and any(
                isinstance(p, dict) and (p.get("plate") or p.get("text") or p.get("license_plate"))
                for p in preds
            ):
                success_count += 1

        e2e_acc = (success_count / len(sample_imgs)) * 100
        avg_ms = total_ms / len(sample_imgs)

        summary_rows.append({
            "Dataset": label,
            "Split": split_name,
            "So_Anh_Test": len(sample_imgs),
            "Precision_%": round(precision, 2),
            "Recall_%": round(recall, 2),
            "mAP50_%": round(map50, 2),
            "E2E_Regex_Acc_%": round(e2e_acc, 2),
            "Latency_ms": round(avg_ms, 2),
        })

    # In bảng tổng hợp ra Terminal
    print("\n" + "=" * 90)
    print(f"{'Bộ dữ liệu':<35} | {'P (%)':>6} | {'R (%)':>6} | {'mAP@0.5':>7} | {'E2E Acc':>7} | {'ms/frame':>8}")
    print("-" * 90)
    for r in summary_rows:
        print(
            f"{r['Dataset']:<35} | {r['Precision_%']:>6.2f} | {r['Recall_%']:>6.2f} | "
            f"{r['mAP50_%']:>6.2f}% | {r['E2E_Regex_Acc_%']:>6.2f}% | {r['Latency_ms']:>8.2f}"
        )
    print("=" * 90)

    # Lưu kết quả ra file CSV để chèn vào báo cáo
    csv_out = "test_outputs/multi_dataset_benchmark.csv"
    if summary_rows:
        with open(csv_out, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=summary_rows[0].keys())
            writer.writeheader()
            writer.writerows(summary_rows)
        print(f"Đã xuất bảng tổng hợp ra tệp: {csv_out}")


if __name__ == "__main__":
    run_multi_dataset_benchmark()