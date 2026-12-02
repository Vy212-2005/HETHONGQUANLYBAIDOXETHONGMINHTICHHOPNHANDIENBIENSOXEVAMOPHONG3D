import os
import re
import csv
import time
from pathlib import Path
import cv2
from alpr_pipeline import VietnamALPR


def extract_gt_from_filename(filename: str) -> str:
    """
    Tự động trích xuất nhãn biển số thật nếu tên file có chứa biển số
    (Ví dụ: 65A12345.jpg, 65A-123.45_01.jpg, bien_51G99999.png)
    """
    stem = Path(filename).stem.upper()
    stem = re.split(r'_JPG\.RF\.|_PNG\.RF\.|_JPEG\.RF\.', stem)[0]
    tokens = re.split(r'[^A-Z0-9]+', stem)
    vn_pattern = re.compile(r'^[0-9]{2}[A-Z]{1,2}[0-9]{4,5}$')

    for tok in tokens:
        if vn_pattern.match(tok):
            return tok
    merged = "".join(tokens)
    if vn_pattern.match(merged):
        return merged
    return ""


def run_benchmark():
    # 1. Tự động tìm thư mục ảnh test/val từ dataset.yaml hoặc quét trong datasets/
    test_dir = None
    yaml_path = Path("dataset.yaml")
    if yaml_path.exists():
        import yaml
        cfg = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
        base_path = Path(cfg.get("path", "datasets"))
        if not base_path.is_absolute() and not base_path.exists():
            base_path = Path("datasets") / base_path
        for key in ("test", "val"):
            if key in cfg and cfg[key]:
                cand = (base_path / cfg[key]).resolve()
                if not cand.exists():
                    cand = (Path("datasets") / cfg[key]).resolve()
                if cand.exists():
                    test_dir = cand
                    break

    if test_dir is None or not test_dir.exists():
        candidates = (
            list(Path("datasets").rglob("test/images"))
            + list(Path("datasets").rglob("valid/images"))
            + list(Path("datasets").rglob("val/images"))
        )
        if candidates:
            test_dir = candidates[0]

    if test_dir is None or not test_dir.exists():
        print("[LỖI] Không tìm thấy thư mục ảnh test/val bên trong 'datasets/'.")
        return

    # 2. Lấy danh sách file ảnh trong thư mục tìm được
    exts = {".jpg", ".jpeg", ".png", ".bmp"}
    image_paths = sorted([p for p in test_dir.iterdir() if p.suffix.lower() in exts])

    if not image_paths:
        print(f"[LỖI] Thư mục {test_dir} không có file ảnh nào.")
        return

    # Giới hạn tối đa 300 ảnh theo kịch bản kiểm thử Ngày 7
    image_paths = image_paths[:300]
    total_images = len(image_paths)

    # 3. Tạo thư mục lưu kết quả báo cáo
    out_dir = Path("test_outputs")
    samples_dir = out_dir / "annotated_samples"
    samples_dir.mkdir(parents=True, exist_ok=True)

    # 4. Khởi tạo pipeline ALPR & chạy warm-up 1 ảnh đầu tiên
    alpr = VietnamALPR(model_path="models/best.pt")
    _ = alpr.predict_image(str(image_paths[0]))

    print(f"\nBắt đầu chạy Benchmark End-to-End trên {total_images} ảnh từ '{test_dir}'...\n")

    records = []
    total_time_ms = 0.0
    valid_ocr_count = 0
    gt_available_count = 0
    exact_match_count = 0

    for idx, img_path in enumerate(image_paths, start=1):
        gt_plate = extract_gt_from_filename(img_path.name)

        t0 = time.perf_counter()
        predictions = alpr.predict_image(str(img_path), conf_threshold=0.5)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        total_time_ms += elapsed_ms

        if predictions:
            best_pred = max(predictions, key=lambda x: x["confidence"])
            pred_plate = best_pred["plate"]
            conf = best_pred["confidence"]
            bbox = best_pred["bbox"]
            valid_ocr_count += 1
        else:
            pred_plate = ""
            conf = 0.0
            bbox = None

        is_exact = ""
        if gt_plate:
            gt_available_count += 1
            if pred_plate == gt_plate:
                exact_match_count += 1
                is_exact = "ĐÚNG"
            else:
                is_exact = "SAI"

        records.append({
            "STT": idx,
            "File_Anh": img_path.name,
            "Nhan_Thuc_Te": gt_plate if gt_plate else "N/A",
            "Bien_So_Du_Doan": pred_plate if pred_plate else "KHONG_NHAN_DIEN",
            "Do_Tin_Cay": conf,
            "Khop_Nhan": is_exact if is_exact else ("HOP_LE_REGEX" if pred_plate else "THAT_BAI"),
            "Thoi_Gian_ms": round(elapsed_ms, 2)
        })

        # Lưu 15 ảnh mẫu có vẽ khung & chữ để chèn vào Chương 4 báo cáo
        if idx <= 15 and bbox is not None:
            img = cv2.imread(str(img_path))
            if img is not None:
                x1, y1, x2, y2 = bbox
                cv2.rectangle(img, (x1, y1), (x2, y2), (0, 255, 0), 2)
                cv2.putText(
                    img, f"{pred_plate} ({conf:.2f})",
                    (x1, max(25, y1 - 10)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2
                )
                cv2.imwrite(str(samples_dir / f"sample_{idx:02d}_{img_path.name}"), img)

        if idx % 25 == 0 or idx == total_images:
            print(f"Đã xử lý {idx}/{total_images} ảnh...")

    # 5. Tính toán chỉ số tổng hợp & xuất báo cáo
    avg_time_ms = total_time_ms / total_images
    valid_rate = (valid_ocr_count / total_images) * 100.0
    exact_rate = (exact_match_count / gt_available_count * 100.0) if gt_available_count > 0 else None

    csv_path = out_dir / "benchmark_results.csv"
    with open(csv_path, mode="w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(records[0].keys()))
        writer.writeheader()
        writer.writerows(records)

    summary_lines = [
        "=" * 62,
        "BÁO CÁO BENCHMARK MODULE AI NHẬN DIỆN BIỂN SỐ (NGÀY 7)",
        "=" * 62,
        f"- Tổng số ảnh kiểm thử (Test Set)       : {total_images} ảnh",
        f"- Số ảnh đọc thành công chuẩn Regex VN  : {valid_ocr_count}/{total_images} ({valid_rate:.2f}%)",
    ]
    if exact_rate is not None:
        summary_lines.append(
            f"- Tỷ lệ khớp chính xác tuyệt đối (OCR)  : {exact_match_count}/{gt_available_count} ({exact_rate:.2f}%)"
        )
    summary_lines.extend([
        f"- Thời gian xử lý trung bình            : {avg_time_ms:.2f} ms/frame",
        f"- Tốc độ xử lý tương đương              : {1000.0 / avg_time_ms:.1f} FPS",
        f"- File chi tiết từng ảnh                : {csv_path}",
        f"- Thư mục ảnh mẫu kết quả               : {samples_dir}",
        "=" * 62,
    ])

    summary_text = "\n".join(summary_lines)
    print("\n" + summary_text)

    summary_path = out_dir / "benchmark_summary.txt"
    summary_path.write_text(summary_text, encoding="utf-8-sig")


if __name__ == "__main__":
    run_benchmark()