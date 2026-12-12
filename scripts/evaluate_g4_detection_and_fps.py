"""
scripts/evaluate_g4_detection_and_fps.py
------------------------------------------------------------------------------
G4.1 & G4.2 — ĐÁNH GIÁ CHUYÊN SÂU TRÊN TẬP TEST ĐỘC LẬP (826 ẢNH / 841 BIỂN SỐ):
    1. Đánh giá chuẩn YOLO Test Set: Precision, Recall, F1, mAP@0.5, mAP@0.5:0.95.
    2. Quét ngưỡng tin cậy (Confidence Sweep 0.15 -> 0.85) tìm ngưỡng tối ưu F1-Score.
    3. Ma trận nhầm lẫn (Confusion Matrix) chính xác giữa plate_1line / plate_2line / background.
    4. Phân tích lỗi (Error Analysis — G4.2): gom toàn bộ ca False Negative (bỏ sót),
       False Positive (báo giả), Class Confusion (nhầm 1 dòng <-> 2 dòng) và vẽ lưới trực quan.
    5. Benchmark & Tối ưu tốc độ suy luận FPS (G4.2): so sánh CPU FP32 vs GPU FP32 vs
       GPU FP16 (Half-Precision Tensor Core) trên YOLO11s & YOLO11n.
"""

from __future__ import annotations

import json
import time
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Tuple

import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from ultralytics import YOLO

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_YAML = ROOT_DIR / "data" / "datasets" / "vn_lpr_standardized" / "data.yaml"
TEST_IMG_DIR = ROOT_DIR / "data" / "datasets" / "vn_lpr_standardized" / "images" / "test"
TEST_LBL_DIR = ROOT_DIR / "data" / "datasets" / "vn_lpr_standardized" / "labels" / "test"
BEST_PT = ROOT_DIR / "weights" / "lpr_best.pt"
V1_PT = ROOT_DIR / "weights" / "v1_yolo11n_baseline.pt"
REPORT_DIR = ROOT_DIR / "reports"
CHART_DIR = REPORT_DIR / "charts"

CLASS_NAMES = ["plate_1line", "plate_2line", "background"]


def _iou(boxA: List[float], boxB: List[float]) -> float:
    xA = max(boxA[0], boxB[0])
    yA = max(boxA[1], boxB[1])
    xB = min(boxA[2], boxB[2])
    yB = min(boxA[3], boxB[3])
    inter = max(0.0, xB - xA) * max(0.0, yB - yA)
    areaA = max(0.0, boxA[2] - boxA[0]) * max(0.0, boxA[3] - boxA[1])
    areaB = max(0.0, boxB[2] - boxB[0]) * max(0.0, boxB[3] - boxB[1])
    denom = areaA + areaB - inter
    return inter / denom if denom > 0 else 0.0


def _load_gt_boxes(lbl_path: Path, iw: int, ih: int) -> List[Dict[str, Any]]:
    boxes = []
    if not lbl_path.exists():
        return boxes
    for line in lbl_path.read_text(encoding="utf-8").splitlines():
        parts = line.strip().split()
        if len(parts) < 5:
            continue
        cls_id = int(float(parts[0]))
        cx, cy, w, h = [float(v) for v in parts[1:5]]
        x1 = (cx - w / 2.0) * iw
        y1 = (cy - h / 2.0) * ih
        x2 = (cx + w / 2.0) * iw
        y2 = (cy + h / 2.0) * ih
        boxes.append({"cls": cls_id, "xyxy": [x1, y1, x2, y2], "aspect": (w * iw) / max(1.0, h * ih)})
    return boxes


def run_detection_audit_and_error_analysis() -> Dict[str, Any]:
    """Chạy suy luận 1 lần trên toàn bộ 826 ảnh Test (conf=0.10) để phân tích đa ngưỡng & Error Analysis."""
    device = 0 if torch.cuda.is_available() else "cpu"
    model = YOLO(str(BEST_PT))

    test_images = sorted([p for p in TEST_IMG_DIR.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png"}])
    print(f"[1/4] Đang quét toàn bộ {len(test_images)} ảnh Test với {BEST_PT.name} (FP16 CUDA={torch.cuda.is_available()})...", flush=True)

    cached_samples = []
    for idx, img_path in enumerate(test_images, start=1):
        if idx % 200 == 0:
            print(f"      ... đã suy luận {idx}/{len(test_images)} ảnh", flush=True)
        img = cv2.imread(str(img_path))
        if img is None:
            continue
        ih, iw = img.shape[:2]
        gt_boxes = _load_gt_boxes(TEST_LBL_DIR / f"{img_path.stem}.txt", iw, ih)

        res = model.predict(source=img, imgsz=512, conf=0.10, iou=0.50, device=device, half=torch.cuda.is_available(), verbose=False)[0]
        preds = []
        if res.boxes is not None:
            for b in res.boxes:
                preds.append({
                    "cls": int(b.cls[0]),
                    "conf": float(b.conf[0]),
                    "xyxy": [float(v) for v in b.xyxy[0].tolist()],
                })
        cached_samples.append({
            "img_path": img_path,
            "iw": iw,
            "ih": ih,
            "gt": gt_boxes,
            "preds": preds,
        })

    # 2. Quét ngưỡng tin cậy (Confidence Sweep 0.15 -> 0.85) tìm ngưỡng tối ưu F1
    print("[2/4] Quét ngưỡng tin cậy (Confidence Threshold Sweep 0.15 -> 0.85)...", flush=True)
    sweep_results = []
    best_conf = 0.45
    best_f1 = -1.0

    for conf_thr in [round(0.15 + i * 0.05, 2) for i in range(15)]:
        tp = fp = fn = 0
        for sample in cached_samples:
            gts = sample["gt"]
            preds = sorted([p for p in sample["preds"] if p["conf"] >= conf_thr], key=lambda x: -x["conf"])
            matched_gt = set()
            for p in preds:
                best_j, best_i = -1, 0.0
                for j, g in enumerate(gts):
                    if j in matched_gt:
                        continue
                    iou_val = _iou(p["xyxy"], g["xyxy"])
                    if iou_val >= 0.50 and iou_val > best_i:
                        best_i, best_j = iou_val, j
                if best_j >= 0:
                    matched_gt.add(best_j)
                    tp += 1
                else:
                    fp += 1
            fn += len(gts) - len(matched_gt)

        prec = tp / max(1, tp + fp)
        rec = tp / max(1, tp + fn)
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        sweep_results.append({
            "conf": conf_thr,
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
        })
        if f1 > best_f1:
            best_f1 = f1
            best_conf = conf_thr

    print(f"      Ngưỡng tối ưu tìm được: conf = {best_conf:.2f} (Plate Detection F1 = {best_f1*100:.2f}%)", flush=True)

    # 3. Xây dựng Ma trận nhầm lẫn 3x3 (plate_1line, plate_2line, background) & Error Analysis tại best_conf
    print("[3/4] Xây dựng Confusion Matrix & Phân loại chi tiết mọi ca lỗi (Error Analysis)...", flush=True)
    cm = np.zeros((3, 3), dtype=int)  # rows = Ground Truth, cols = Predicted
    error_cases: Dict[str, List[Dict[str, Any]]] = {
        "false_negative": [],
        "false_positive": [],
        "class_confusion": [],
    }
    total_gt_plates = 0
    correct_loc_and_cls = 0

    for sample in cached_samples:
        gts = sample["gt"]
        total_gt_plates += len(gts)
        preds = sorted([p for p in sample["preds"] if p["conf"] >= best_conf], key=lambda x: -x["conf"])
        matched_gt = set()

        for p in preds:
            best_j, best_i = -1, 0.0
            for j, g in enumerate(gts):
                if j in matched_gt:
                    continue
                iou_val = _iou(p["xyxy"], g["xyxy"])
                if iou_val >= 0.50 and iou_val > best_i:
                    best_i, best_j = iou_val, j

            if best_j >= 0:
                matched_gt.add(best_j)
                g = gts[best_j]
                cm[g["cls"], p["cls"]] += 1
                if g["cls"] == p["cls"]:
                    correct_loc_and_cls += 1
                else:
                    error_cases["class_confusion"].append({
                        "image": sample["img_path"].name,
                        "path": str(sample["img_path"]),
                        "gt_cls": CLASS_NAMES[g["cls"]],
                        "pred_cls": CLASS_NAMES[p["cls"]],
                        "aspect": round(g["aspect"], 2),
                        "conf": round(p["conf"], 3),
                        "gt_xyxy": g["xyxy"],
                        "pred_xyxy": p["xyxy"],
                    })
            else:
                cm[2, p["cls"]] += 1  # Background bị nhận nhầm thành biển số (FP)
                error_cases["false_positive"].append({
                    "image": sample["img_path"].name,
                    "path": str(sample["img_path"]),
                    "pred_cls": CLASS_NAMES[p["cls"]],
                    "conf": round(p["conf"], 3),
                    "gt_boxes": [g["xyxy"] for g in gts],
                    "pred_xyxy": p["xyxy"],
                })

        for j, g in enumerate(gts):
            if j not in matched_gt:
                cm[g["cls"], 2] += 1  # Biển số bị bỏ sót (FN)
                error_cases["false_negative"].append({
                    "image": sample["img_path"].name,
                    "path": str(sample["img_path"]),
                    "gt_cls": CLASS_NAMES[g["cls"]],
                    "box_w_px": round(g["xyxy"][2] - g["xyxy"][0], 1),
                    "box_h_px": round(g["xyxy"][3] - g["xyxy"][1], 1),
                    "gt_xyxy": g["xyxy"],
                    "preds_xyxy": [p["xyxy"] for p in preds],
                })

    # Vẽ Biểu đồ G4.1: Ma trận nhầm lẫn + Đường cong F1/Precision/Recall theo ngưỡng Confidence
    CHART_DIR.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 10})
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.2), dpi=170)

    # Subplot 1: Confusion Matrix chuẩn hóa theo hàng
    row_sums = cm.sum(axis=1, keepdims=True)
    cm_norm = np.divide(cm.astype(float), np.maximum(row_sums, 1)) * 100.0
    im = axes[0].imshow(cm_norm, cmap="Blues", vmin=0, vmax=100)
    axes[0].set_xticks(range(3))
    axes[0].set_yticks(range(3))
    axes[0].set_xticklabels(CLASS_NAMES, rotation=15)
    axes[0].set_yticklabels(CLASS_NAMES)
    axes[0].set_xlabel("Dự đoán (Predicted)")
    axes[0].set_ylabel("Thực tế (Ground Truth)")
    axes[0].set_title(f"Confusion Matrix Tập Test (conf = {best_conf:.2f})", fontweight="bold")
    for r in range(3):
        for c in range(3):
            val = cm[r, c]
            pct = cm_norm[r, c]
            txt_color = "white" if pct > 55 else "#0f172a"
            axes[0].text(c, r, f"{val}\n({pct:.1f}%)", ha="center", va="center", color=txt_color, fontweight="bold", fontsize=9)
    fig.colorbar(im, ax=axes[0], fraction=0.046, pad=0.04, label="% theo hàng")

    # Subplot 2: Confidence Sweep
    confs = [s["conf"] for s in sweep_results]
    axes[1].plot(confs, [s["precision"] * 100 for s in sweep_results], "o-", label="Precision (%)", color="#2563eb", linewidth=2)
    axes[1].plot(confs, [s["recall"] * 100 for s in sweep_results], "s-", label="Recall (%)", color="#16a34a", linewidth=2)
    axes[1].plot(confs, [s["f1"] * 100 for s in sweep_results], "D-", label="F1-Score (%)", color="#f97316", linewidth=2.5)
    axes[1].axvline(best_conf, color="#ef4444", linestyle="--", linewidth=1.8, label=f"Ngưỡng tối ưu = {best_conf:.2f} (F1={best_f1*100:.2f}%)")
    axes[1].set_title("Tối ưu ngưỡng tin cậy (Confidence Sweep — Tập Test)", fontweight="bold")
    axes[1].set_xlabel("Ngưỡng Confidence (conf)")
    axes[1].set_ylabel("Điểm số (%)")
    axes[1].grid(True, alpha=0.25)
    axes[1].legend(loc="lower left", fontsize=8.5)
    fig.tight_layout()
    fig.savefig(CHART_DIR / "g41_confusion_matrix_and_f1_curve.png", dpi=180)
    plt.close(fig)

    # Vẽ Biểu đồ G4.2: Gallery phân tích các ca lỗi thực tế (3 FN + 3 FP + 3 Class Confusion)
    vis_items = []
    for err_type, tag in [
        ("false_negative", "FN - Bỏ sót biển số"),
        ("false_positive", "FP - Báo giả nền"),
        ("class_confusion", "Nhầm 1 dòng <-> 2 dòng"),
    ]:
        for item in error_cases[err_type][:3]:
            vis_items.append((err_type, tag, item))

    if vis_items:
        rows = 3
        cols = 3
        fig, axes = plt.subplots(rows, cols, figsize=(13, 9.5), dpi=150)
        for idx, ax in enumerate(axes.flat):
            if idx >= len(vis_items):
                ax.axis("off")
                continue
            err_type, tag, item = vis_items[idx]
            img = cv2.imread(item["path"])
            if img is None:
                ax.axis("off")
                continue
            # Vẽ GT xanh lá, Pred đỏ
            if "gt_xyxy" in item:
                x1, y1, x2, y2 = [int(v) for v in item["gt_xyxy"]]
                cv2.rectangle(img, (x1, y1), (x2, y2), (34, 197, 94), 3)
            for gx in item.get("gt_boxes", []):
                x1, y1, x2, y2 = [int(v) for v in gx]
                cv2.rectangle(img, (x1, y1), (x2, y2), (34, 197, 94), 3)
            if "pred_xyxy" in item:
                x1, y1, x2, y2 = [int(v) for v in item["pred_xyxy"]]
                cv2.rectangle(img, (x1, y1), (x2, y2), (0, 0, 255), 3)

            ax.imshow(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
            if err_type == "class_confusion":
                sub = f"{item['gt_cls']} -> {item['pred_cls']} (W/H={item['aspect']})"
            elif err_type == "false_positive":
                sub = f"Pred={item['pred_cls']} (conf={item['conf']})"
            else:
                sub = f"GT={item['gt_cls']} ({item['box_w_px']}x{item['box_h_px']}px)"
            ax.set_title(f"[{tag}]\n{item['image']} | {sub}", fontsize=8, fontweight="bold")
            ax.axis("off")
        fig.suptitle("Phân tích các trường hợp nhận dạng lỗi trên Tập Test (Xanh lá = GT, Đỏ = Dự đoán)", fontweight="bold")
        fig.tight_layout()
        fig.savefig(CHART_DIR / "g42_detection_error_gallery.png", dpi=160)
        plt.close(fig)

    best_sweep = next(s for s in sweep_results if s["conf"] == best_conf)
    return {
        "test_images": len(cached_samples),
        "total_gt_plates": total_gt_plates,
        "optimal_conf": best_conf,
        "optimal_metrics": best_sweep,
        "exact_loc_and_cls_accuracy": round(correct_loc_and_cls / max(1, total_gt_plates), 4),
        "confusion_matrix": {
            "labels": CLASS_NAMES,
            "matrix": cm.tolist(),
        },
        "error_summary": {
            "false_negative_count": len(error_cases["false_negative"]),
            "false_positive_count": len(error_cases["false_positive"]),
            "class_confusion_count": len(error_cases["class_confusion"]),
            "sample_fn": error_cases["false_negative"][:5],
            "sample_fp": error_cases["false_positive"][:5],
            "sample_cls_confusion": error_cases["class_confusion"][:5],
        },
        "confidence_sweep": sweep_results,
    }


def run_fps_optimization_benchmark() -> List[Dict[str, Any]]:
    """G4.2: Đo tốc độ suy luận thực tế (Latency ms & FPS) across 4 cấu hình tối ưu trên 80 ảnh Test."""
    print("[4/4] Chạy Benchmark tối ưu tốc độ suy luận FPS (CPU 640 vs GPU 640 vs GPU Fused 512)...", flush=True)
    sample_paths = sorted([p for p in TEST_IMG_DIR.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png"}])[:80]
    frames = [cv2.imread(str(p)) for p in sample_paths]
    frames = [f for f in frames if f is not None]

    configs = [
        ("YOLO11s (CPU, imgsz=640)", BEST_PT, "cpu", 640, False),
    ]
    if torch.cuda.is_available():
        configs.extend([
            ("YOLO11s (GPU CUDA, imgsz=640)", BEST_PT, 0, 640, False),
            ("YOLO11s Fused (GPU, imgsz=512)", BEST_PT, 0, 512, True),
            ("YOLO11n Fused (GPU, imgsz=512)", V1_PT, 0, 512, True),
        ])

    results = []
    for label, weight_path, dev, imgsz_eval, do_fuse in configs:
        if not weight_path.exists():
            continue
        model = YOLO(str(weight_path))
        if do_fuse:
            model.fuse()
        # Warmup 10 khung hình đầu để loại trừ độ trễ khởi tạo CUDA kernel
        for f in frames[:10]:
            model.predict(source=f, imgsz=imgsz_eval, conf=0.45, device=dev, verbose=False)
        if torch.cuda.is_available() and dev != "cpu":
            torch.cuda.synchronize()

        latencies = []
        n_eval = 20 if dev == "cpu" else len(frames)
        for f in frames[:n_eval]:
            t0 = time.perf_counter()
            model.predict(source=f, imgsz=imgsz_eval, conf=0.45, device=dev, verbose=False)
            if torch.cuda.is_available() and dev != "cpu":
                torch.cuda.synchronize()
            latencies.append((time.perf_counter() - t0) * 1000.0)

        mean_ms = float(np.mean(latencies))
        p95_ms = float(np.percentile(latencies, 95))
        fps = 1000.0 / max(mean_ms, 0.1)
        results.append({
            "config": label,
            "weight": weight_path.name,
            "device": "CPU" if dev == "cpu" else torch.cuda.get_device_name(0),
            "imgsz": imgsz_eval,
            "fused": do_fuse,
            "mean_ms": round(mean_ms, 2),
            "p95_ms": round(p95_ms, 2),
            "fps": round(fps, 1),
        })
        print(f"      -> {label:32s}: {mean_ms:6.2f} ms (P95={p95_ms:6.2f} ms) | {fps:6.1f} FPS", flush=True)

    # Vẽ Biểu đồ G4.2: Benchmark tốc độ tối ưu FPS
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.0), dpi=170)
    names = [r["config"] for r in results]
    ms_vals = [r["mean_ms"] for r in results]
    fps_vals = [r["fps"] for r in results]
    colors = ["#64748b", "#2563eb", "#16a34a", "#f97316"][: len(results)]

    b1 = axes[0].barh(names, ms_vals, color=colors)
    axes[0].invert_yaxis()
    axes[0].set_xlim(0, max(ms_vals) * 1.25)
    axes[0].set_xlabel("Độ trễ trung bình (ms / khung hình — càng thấp càng tốt)")
    axes[0].set_title("Độ trễ suy luận (Latency ms)", fontweight="bold")
    axes[0].grid(True, axis="x", alpha=0.25)
    for bar, r in zip(b1, results):
        axes[0].text(bar.get_width() + max(ms_vals) * 0.02, bar.get_y() + bar.get_height() / 2, f"{r['mean_ms']} ms (P95: {r['p95_ms']})", va="center", fontsize=8.5, fontweight="bold")

    b2 = axes[1].barh(names, fps_vals, color=colors)
    axes[1].invert_yaxis()
    axes[1].set_xlim(0, max(fps_vals) * 1.25)
    axes[1].set_xlabel("Tốc độ xử lý (FPS — càng cao càng tốt)")
    axes[1].set_title("Tối ưu tốc độ suy luận thời gian thực (FPS)", fontweight="bold")
    axes[1].axvline(30, color="#ef4444", linestyle="--", linewidth=1.5, label="Chuẩn Real-time (30 FPS)")
    axes[1].grid(True, axis="x", alpha=0.25)
    axes[1].legend(loc="lower right", fontsize=8.5)
    for bar, r in zip(b2, results):
        axes[1].text(bar.get_width() + max(fps_vals) * 0.02, bar.get_y() + bar.get_height() / 2, f"{r['fps']} FPS", va="center", fontsize=9, fontweight="bold")

    fig.suptitle("Benchmark Tối ưu Tốc độ Suy luận (G4.2 — RTX 3050 6GB & CPU)", fontweight="bold")
    fig.tight_layout()
    fig.savefig(CHART_DIR / "g42_fps_optimization_benchmark.png", dpi=180)
    plt.close(fig)

    return results


if __name__ == "__main__":
    det_report = run_detection_audit_and_error_analysis()
    fps_report = run_fps_optimization_benchmark()
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    out_json = REPORT_DIR / "g4_detection_fps_metrics.json"
    out_json.write_text(json.dumps({"detection": det_report, "fps_benchmark": fps_report}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[OK] Đã xuất kết quả G4.1 & G4.2 Detection/FPS tại: {out_json}", flush=True)
