"""
scripts/evaluate_g4_ocr.py
------------------------------------------------------------------------------
G4.1 & G4.2 — ĐÁNH GIÁ ĐỘ CHÍNH XÁC ĐỌC KÝ TỰ (OCR) & PHÂN TÍCH LỖI TRÊN TẬP
BIỂN SỐ VIỆT NAM THỰC TẾ (`vn_lpr_ocr_raw/labels/crop_labels.csv` - Apache 2.0):

Thử nghiệm Ablation Study 3 mức để chứng minh hiệu quả của Tiền xử lý & Hậu xử lý:
    1. Raw EasyOCR (ảnh thô trực tiếp)
    2. CLAHE + Split-Line (tiền xử lý OpenCV + tách 1 dòng / 2 dòng)
    3. Full Pipeline (+ chuẩn hóa Regex & sửa lỗi vị trí ký tự VN `normalize_vn_plate`)

Đầu ra:
    - `reports/g4_ocr_metrics.json`
    - `reports/charts/g41_ocr_ablation_and_errors.png`
"""

from __future__ import annotations

import csv
import json
import random
import re
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

import cv2
import Levenshtein
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.ai.lpr_engine import normalize_vn_plate, sort_ocr_detections_reading_order
from app.ai.preprocessor import enhance_plate_crop, split_plate_lines

OCR_RAW_DIR = ROOT_DIR / "data" / "datasets" / "raw" / "vn_lpr_ocr_raw"
CROPPED_DIR = OCR_RAW_DIR / "cropped"
LABELS_CSV = OCR_RAW_DIR / "labels" / "crop_labels.csv"
REPORT_DIR = ROOT_DIR / "reports"
CHART_DIR = REPORT_DIR / "charts"


def _alnum(s: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", s.upper())


def _cer(gt: str, pred: str) -> float:
    if not gt:
        return 0.0 if not pred else 1.0
    return Levenshtein.distance(gt, pred) / len(gt)


def _read_lines(reader, imgs: List[np.ndarray], use_2d_sort: bool = False, mag_ratio: float = 1.0) -> str:
    allowlist = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-."
    parts = []
    for im in imgs:
        if im is None or im.size == 0:
            continue
        dets = reader.readtext(im, allowlist=allowlist, detail=1, mag_ratio=mag_ratio)
        if use_2d_sort:
            dets = sort_ocr_detections_reading_order(dets)
        else:
            dets.sort(key=lambda x: x[0][0][0])
        for _, txt, _ in dets:
            if txt.strip():
                parts.append(txt.strip())
    return " ".join(parts)


def run_ocr_benchmark(sample_per_type: int = 120) -> Dict[str, Any]:
    import easyocr

    use_gpu = torch.cuda.is_available()
    print(f"[OCR] Khởi tạo EasyOCR (GPU={use_gpu})...", flush=True)
    reader = easyocr.Reader(["en"], gpu=use_gpu, verbose=False)

    rows_by_type: Dict[str, List[Dict[str, str]]] = {"0": [], "1": []}
    with LABELS_CSV.open("r", encoding="utf-8", errors="ignore") as f:
        for row in csv.DictReader(f):
            t = str(row.get("Type", "")).strip()
            name = str(row.get("Name", "")).strip()
            label = str(row.get("Label", "")).strip()
            if t in rows_by_type and label and (CROPPED_DIR / name).exists():
                rows_by_type[t].append({"name": name, "label": label, "type": t})

    rng = random.Random(42)
    sample_rows = []
    for t in ("0", "1"):
        pool = rows_by_type[t]
        rng.shuffle(pool)
        sample_rows.extend(pool[: min(sample_per_type, len(pool))])

    print(f"[OCR] Đang đánh giá trên {len(sample_rows)} biển số VN thật (1-line + 2-line)...", flush=True)

    stage_stats = {
        "raw": {"exact": 0, "cers": [], "ms": []},
        "prep_split": {"exact": 0, "cers": [], "ms": []},
        "full_optimized": {"exact": 0, "cers": [], "ms": []},
    }
    by_layout = {"plate_1line": {"n": 0, "exact": 0, "cers": []}, "plate_2line": {"n": 0, "exact": 0, "cers": []}}
    char_confusions = Counter()
    error_examples = []

    for idx, item in enumerate(sample_rows, start=1):
        if idx % 60 == 0:
            print(f"      ... đã đọc {idx}/{len(sample_rows)} biển số", flush=True)
        img_path = CROPPED_DIR / item["name"]
        img = cv2.imread(str(img_path))
        if img is None:
            continue

        gt_clean = _alnum(item["label"])
        ih, iw = img.shape[:2]
        is_two_line = (iw / max(1.0, float(ih))) < 2.15
        layout_key = "plate_2line" if is_two_line else "plate_1line"

        # Stage 1: Raw EasyOCR (Trước tối ưu G4.2: không đệm biên, sort theo X thuần)
        t0 = time.perf_counter()
        raw_txt = _read_lines(reader, [img], use_2d_sort=False, mag_ratio=1.0)
        raw_ms = (time.perf_counter() - t0) * 1000.0
        raw_clean = _alnum(raw_txt)
        stage_stats["raw"]["exact"] += int(raw_clean == gt_clean)
        stage_stats["raw"]["cers"].append(_cer(gt_clean, raw_clean))
        stage_stats["raw"]["ms"].append(raw_ms)

        # Stage 2: Tối ưu G4.2 (Đệm biên 18px + CLAHE + Sắp xếp 2D theo dòng + Tách 2 dòng khi cần)
        t1 = time.perf_counter()
        enh_full = enhance_plate_crop(img, add_border=True)
        prep_txt = _read_lines(reader, [enh_full], use_2d_sort=True, mag_ratio=1.5)
        if is_two_line and len(_alnum(prep_txt)) < 7:
            sub_lines = [enhance_plate_crop(li, add_border=True) for li in split_plate_lines(img, force_two_lines=True)]
            split_txt = _read_lines(reader, sub_lines, use_2d_sort=True, mag_ratio=1.5)
            if len(_alnum(split_txt)) > len(_alnum(prep_txt)):
                prep_txt = split_txt
        prep_ms = (time.perf_counter() - t1) * 1000.0
        prep_clean = _alnum(prep_txt)
        stage_stats["prep_split"]["exact"] += int(prep_clean == gt_clean)
        stage_stats["prep_split"]["cers"].append(_cer(gt_clean, prep_clean))
        stage_stats["prep_split"]["ms"].append(prep_ms)

        # Stage 3: Full Pipeline (+ VN Regex Post-processing)
        t2 = time.perf_counter()
        norm_plate, _ = normalize_vn_plate(prep_txt)
        full_ms = prep_ms + (time.perf_counter() - t2) * 1000.0
        full_clean = _alnum(norm_plate)
        is_exact = (full_clean == gt_clean)
        full_cer = _cer(gt_clean, full_clean)

        stage_stats["full_optimized"]["exact"] += int(is_exact)
        stage_stats["full_optimized"]["cers"].append(full_cer)
        stage_stats["full_optimized"]["ms"].append(full_ms)

        by_layout[layout_key]["n"] += 1
        by_layout[layout_key]["exact"] += int(is_exact)
        by_layout[layout_key]["cers"].append(full_cer)

        if not is_exact:
            # Ghi nhận cặp ký tự hay bị nhầm khi cùng độ dài
            if len(gt_clean) == len(full_clean):
                for gc, pc in zip(gt_clean, full_clean):
                    if gc != pc:
                        char_confusions[f"{gc}->{pc}"] += 1
            if len(error_examples) < 12:
                error_examples.append({
                    "image": item["name"],
                    "path": str(img_path),
                    "layout": layout_key,
                    "gt": item["label"],
                    "raw_pred": raw_txt,
                    "full_pred": norm_plate or prep_txt,
                    "cer": round(full_cer, 3),
                })

    n_total = max(1, len(stage_stats["raw"]["cers"]))
    summary_stages = {}
    for k, v in stage_stats.items():
        mean_cer = float(np.mean(v["cers"]))
        summary_stages[k] = {
            "exact_match_acc": round(v["exact"] / n_total, 4),
            "char_accuracy": round(max(0.0, 1.0 - mean_cer), 4),
            "cer": round(mean_cer, 4),
            "mean_ms": round(float(np.mean(v["ms"])), 2),
        }

    summary_layout = {}
    for k, v in by_layout.items():
        n = max(1, v["n"])
        mean_cer = float(np.mean(v["cers"])) if v["cers"] else 0.0
        summary_layout[k] = {
            "samples": v["n"],
            "exact_match_acc": round(v["exact"] / n, 4),
            "char_accuracy": round(max(0.0, 1.0 - mean_cer), 4),
            "cer": round(mean_cer, 4),
        }

    # Vẽ biểu đồ Ablation Study OCR & Lưới lỗi thực tế
    CHART_DIR.mkdir(parents=True, exist_ok=True)
    fig = plt.figure(figsize=(14, 6.2), dpi=170)
    gs = fig.add_gridspec(2, 5, width_ratios=[2.2, 2.2, 1.2, 1.2, 1.2])

    ax_bar = fig.add_subplot(gs[:, :2])
    stage_labels = ["1. Raw EasyOCR\n(Trước tối ưu)", "2. G4.2: Đệm biên\n+ CLAHE + Sort 2D", "3. Full Pipeline\n(+ VN Regex)"]
    exact_vals = [summary_stages[k]["exact_match_acc"] * 100 for k in ("raw", "prep_split", "full_optimized")]
    char_vals = [summary_stages[k]["char_accuracy"] * 100 for k in ("raw", "prep_split", "full_optimized")]
    x = np.arange(3)
    w = 0.34
    b1 = ax_bar.bar(x - w / 2, exact_vals, w, label="Khớp toàn biển (Exact Match %)", color="#2563eb")
    b2 = ax_bar.bar(x + w / 2, char_vals, w, label="Chính xác ký tự (1 - CER %)", color="#16a34a")
    ax_bar.set_ylim(0, 112)
    ax_bar.set_xticks(x)
    ax_bar.set_xticklabels(stage_labels)
    ax_bar.set_ylabel("Độ chính xác (%)")
    ax_bar.set_title(f"Ablation Study OCR trên {n_total} biển số VN thực tế", fontweight="bold")
    ax_bar.grid(True, axis="y", alpha=0.25)
    ax_bar.legend(loc="lower right", fontsize=8.5)
    for bar in list(b1) + list(b2):
        h = bar.get_height()
        ax_bar.annotate(f"{h:.1f}%", (bar.get_x() + bar.get_width() / 2, h + 1.2), ha="center", va="bottom", fontsize=8.5, fontweight="bold")

    # 6 ảnh lỗi OCR thực tế bên phải
    for i in range(6):
        ax = fig.add_subplot(gs[i // 3, 2 + (i % 3)])
        if i < len(error_examples):
            ex = error_examples[i]
            im = cv2.imread(ex["path"])
            if im is not None:
                ax.imshow(cv2.cvtColor(im, cv2.COLOR_BGR2RGB))
            ax.set_title(f"GT: {ex['gt']}\nPred: {ex['full_pred']}", fontsize=7.5, color="#b91c1c", fontweight="bold")
        ax.axis("off")

    fig.suptitle("Đánh giá OCR (G4.1) & Minh họa các ca lỗi OCR thực tế (G4.2)", fontweight="bold")
    fig.tight_layout()
    fig.savefig(CHART_DIR / "g41_ocr_ablation_and_errors.png", dpi=170)
    plt.close(fig)

    out = {
        "samples_evaluated": n_total,
        "dataset": "topkek69/vietnamese-license-plate-ocr (Apache 2.0 - cropped real plates)",
        "ablation_stages": summary_stages,
        "by_layout": summary_layout,
        "top_char_confusions": char_confusions.most_common(12),
        "sample_errors": error_examples[:8],
    }
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    (REPORT_DIR / "g4_ocr_metrics.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print("[OK] Đã xuất báo cáo OCR G4.1/G4.2 tại: reports/g4_ocr_metrics.json", flush=True)
    return out


if __name__ == "__main__":
    run_ocr_benchmark(sample_per_type=120)
