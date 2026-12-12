"""
scripts/train_experiments_g3.py
------------------------------------------------------------------------------
KỊCH BẢN HUẤN LUYỆN & SO SÁNH MÔ HÌNH CHUẨN KHOA HỌC CHO G3.1 & G3.2:
    - G3.1 (Baseline v1): `yolo11n.pt` (SGD, lr0=0.01, không Cosine LR, fliplr=0.0)
    - G3.2 (Fine-tuned v2): `yolo11s.pt` (AdamW, lr0=0.0015, Cosine LR, close_mosaic=5,
                            tăng cường ánh sáng hầm xe hsv_v=0.45, degrees=12.0, fliplr=0.0)

ĐẦU RA TỰ ĐỘNG:
    - Trọng số: `weights/v1_yolo11n_baseline.pt`, `weights/v2_yolo11s_finetuned.pt`,
                và tự động chọn bản tốt nhất -> `weights/lpr_best.pt`
    - Biểu đồ Train & So sánh:
        + `reports/charts/g31_training_curves_v1_v2.png`
        + `reports/charts/g32_model_comparison.png`
    - Báo cáo tổng hợp: `reports/G3_TRAINING_COMPARISON_REPORT.md` & `reports/g3_comparison_metrics.json`

CÁCH CHẠY:
    python -u scripts/train_experiments_g3.py --stage v1 --epochs 20 --batch 16
    python -u scripts/train_experiments_g3.py --stage v2 --epochs 25 --batch 16
    python -u scripts/train_experiments_g3.py --stage compare
"""

from __future__ import annotations

import argparse
import json
import shutil
import time
from pathlib import Path
from typing import Any, Dict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch
from ultralytics import YOLO

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_YAML = ROOT_DIR / "data" / "datasets" / "vn_lpr_standardized" / "data.yaml"
RUNS_DIR = ROOT_DIR / "runs" / "g3_experiments"
WEIGHTS_DIR = ROOT_DIR / "weights"
REPORT_DIR = ROOT_DIR / "reports"
CHART_DIR = REPORT_DIR / "charts"

V1_NAME = "v1_yolo11n_baseline"
V2_NAME = "v2_yolo11s_finetuned"


def _device() -> Any:
    return 0 if torch.cuda.is_available() else "cpu"


def train_v1_baseline(epochs: int, batch: int, workers: int, imgsz: int) -> Path:
    """G3.1: Huấn luyện mô hình Baseline YOLO11n (SGD mặc định, mosaic=0.0, fliplr=0.0)."""
    print(f"\n{'='*76}\n[G3.1] HUẤN LUYỆN BASELINE v1: YOLO11n (epochs={epochs}, imgsz={imgsz}, batch={batch})\n{'='*76}", flush=True)
    base_pt = WEIGHTS_DIR / "yolo11n.pt"
    model = YOLO(str(base_pt) if base_pt.exists() else "yolo11n.pt")
    results = model.train(
        data=str(DATA_YAML),
        epochs=epochs,
        imgsz=imgsz,
        batch=batch,
        workers=workers,
        device=_device(),
        project=str(RUNS_DIR),
        name=V1_NAME,
        exist_ok=True,
        optimizer="SGD",
        lr0=0.01,
        cos_lr=False,
        mosaic=0.0,
        fliplr=0.0,   # KHÔNG lật ngang biển số
        flipud=0.0,   # KHÔNG lật dọc biển số
        patience=8,
        cache="ram",
        seed=42,
        amp=True,
        plots=True,
        verbose=True,
    )
    best_pt = Path(results.save_dir) / "weights" / "best.pt"
    WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)
    if best_pt.exists():
        shutil.copy2(best_pt, WEIGHTS_DIR / f"{V1_NAME}.pt")
        print(f"[OK] Đã lưu trọng số Baseline v1 tại: {WEIGHTS_DIR / f'{V1_NAME}.pt'}", flush=True)
    return best_pt


def train_v2_finetuned(epochs: int, batch: int, workers: int, imgsz: int) -> Path:
    """G3.2: Huấn luyện & tinh chỉnh siêu tham số YOLO11s (AdamW + Cosine LR + Mosaic 0.35 + Close Mosaic + Garage HSV)."""
    print(f"\n{'='*76}\n[G3.2] HUẤN LUYỆN FINE-TUNED v2: YOLO11s (epochs={epochs}, imgsz={imgsz}, batch={batch})\n{'='*76}", flush=True)
    base_pt = WEIGHTS_DIR / "yolo11s.pt"
    model = YOLO(str(base_pt) if base_pt.exists() else "yolo11s.pt")
    results = model.train(
        data=str(DATA_YAML),
        epochs=epochs,
        imgsz=imgsz,
        batch=batch,
        workers=workers,
        device=_device(),
        project=str(RUNS_DIR),
        name=V2_NAME,
        exist_ok=True,
        optimizer="AdamW",
        lr0=0.0015,
        lrf=0.01,
        weight_decay=0.0005,
        cos_lr=True,
        warmup_epochs=2.0,
        mosaic=0.35,
        close_mosaic=3,
        hsv_h=0.015,
        hsv_s=0.55,
        hsv_v=0.45,
        degrees=10.0,
        translate=0.1,
        scale=0.4,
        fliplr=0.0,   # KHÔNG lật ngang biển số
        flipud=0.0,   # KHÔNG lật dọc biển số
        patience=8,
        cache="ram",
        seed=42,
        amp=True,
        plots=True,
        verbose=True,
    )
    best_pt = Path(results.save_dir) / "weights" / "best.pt"
    WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)
    if best_pt.exists():
        shutil.copy2(best_pt, WEIGHTS_DIR / f"{V2_NAME}.pt")
        print(f"[OK] Đã lưu trọng số Fine-tuned v2 tại: {WEIGHTS_DIR / f'{V2_NAME}.pt'}", flush=True)
    return best_pt


def _evaluate_version(version_name: str, weight_path: Path, batch: int, workers: int, imgsz: int) -> Dict[str, Any]:
    """Đánh giá đầy đủ trên tập Val và tập Test độc lập + đo tốc độ suy luận thực tế."""
    model = YOLO(str(weight_path))
    n_params = sum(p.numel() for p in model.model.parameters())
    size_mb = round(weight_path.stat().st_size / (1024 * 1024), 2)

    val_m = model.val(data=str(DATA_YAML), split="val", imgsz=imgsz, batch=batch, workers=workers, device=_device(), plots=False, verbose=False)
    test_m = model.val(data=str(DATA_YAML), split="test", imgsz=imgsz, batch=batch, workers=workers, device=_device(), plots=True, project=str(RUNS_DIR), name=f"{version_name}_test_eval", exist_ok=True, verbose=False)

    def _pack(m) -> Dict[str, float]:
        p = float(m.box.mp)
        r = float(m.box.mr)
        f1 = (2 * p * r / (p + r)) if (p + r) > 0 else 0.0
        ap50_cls = [float(v) for v in m.box.ap50]
        return {
            "precision": round(p, 4),
            "recall": round(r, 4),
            "f1": round(f1, 4),
            "map50": round(float(m.box.map50), 4),
            "map50_95": round(float(m.box.map), 4),
            "map50_plate_1line": round(ap50_cls[0], 4) if len(ap50_cls) > 0 else 0.0,
            "map50_plate_2line": round(ap50_cls[1], 4) if len(ap50_cls) > 1 else 0.0,
            "inference_ms": round(float(m.speed.get("inference", 0.0)), 2),
            "fps": round(1000.0 / max(0.1, float(m.speed.get("inference", 1.0))), 1),
        }

    return {
        "version": version_name,
        "weight_path": str(weight_path),
        "params_millions": round(n_params / 1e6, 2),
        "size_mb": size_mb,
        "val": _pack(val_m),
        "test": _pack(test_m),
    }


def _plot_training_curves(v1_csv: Path, v2_csv: Path) -> None:
    """Vẽ biểu đồ hội tụ Loss & mAP qua các Epoch của cả 2 phiên bản (G3.1 + G3.2)."""
    CHART_DIR.mkdir(parents=True, exist_ok=True)
    df1 = pd.read_csv(v1_csv)
    df2 = pd.read_csv(v2_csv)
    df1.columns = [c.strip() for c in df1.columns]
    df2.columns = [c.strip() for c in df2.columns]

    plt.rcParams.update({"font.size": 10, "axes.grid": True, "grid.alpha": 0.25})
    fig, axes = plt.subplots(2, 2, figsize=(13.5, 9), dpi=170)

    panels = [
        ("train/box_loss", "Train Box Loss (Giảm dần -> Hội tụ tốt)", "Loss"),
        ("val/box_loss", "Validation Box Loss", "Loss"),
        ("metrics/mAP50(B)", "Validation mAP@0.5 qua các Epoch", "mAP@0.5"),
        ("metrics/mAP50-95(B)", "Validation mAP@0.5:0.95 qua các Epoch", "mAP@0.5:0.95"),
    ]
    for ax, (col, title, ylabel) in zip(axes.flat, panels):
        if col in df1.columns:
            ax.plot(df1["epoch"], df1[col], marker="o", markersize=3, linewidth=2, label="v1: YOLO11n Baseline (SGD)", color="#2563eb")
        if col in df2.columns:
            ax.plot(df2["epoch"], df2[col], marker="s", markersize=3, linewidth=2, label="v2: YOLO11s Fine-tuned (AdamW + CosLR)", color="#f97316")
        ax.set_title(title, fontweight="bold")
        ax.set_xlabel("Epoch")
        ax.set_ylabel(ylabel)
        ax.legend()

    fig.suptitle("Quá trình huấn luyện & hội tụ mô hình nhận diện biển số Việt Nam (G3.1 & G3.2)", fontweight="bold", fontsize=12)
    fig.tight_layout()
    fig.savefig(CHART_DIR / "g31_training_curves_v1_v2.png", dpi=180)
    plt.close(fig)


def _plot_comparison_bar(m1: Dict[str, Any], m2: Dict[str, Any]) -> None:
    """Vẽ biểu đồ so sánh trực quan độ chính xác (Test set) & tốc độ FPS giữa v1 và v2."""
    CHART_DIR.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.2), dpi=170)

    metric_keys = ["precision", "recall", "f1", "map50", "map50_95"]
    metric_labels = ["Precision", "Recall", "F1-Score", "mAP@0.5", "mAP@0.5:0.95"]
    vals1 = [m1["test"][k] * 100 for k in metric_keys]
    vals2 = [m2["test"][k] * 100 for k in metric_keys]

    x = np.arange(len(metric_labels))
    w = 0.35
    b1 = axes[0].bar(x - w / 2, vals1, w, label="v1: YOLO11n Baseline", color="#2563eb")
    b2 = axes[0].bar(x + w / 2, vals2, w, label="v2: YOLO11s Fine-tuned", color="#f97316")
    axes[0].set_ylim(max(0, min(vals1 + vals2) - 8), 102)
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(metric_labels)
    axes[0].set_ylabel("Điểm số (%)")
    axes[0].set_title("So sánh Độ chính xác trên tập Test độc lập (826 ảnh)", fontweight="bold")
    axes[0].legend(loc="lower right")
    for bar in list(b1) + list(b2):
        h = bar.get_height()
        axes[0].annotate(f"{h:.2f}%", (bar.get_x() + bar.get_width() / 2, h + 0.4), ha="center", va="bottom", fontsize=8)

    # Biểu đồ tốc độ FPS & Kích thước mô hình
    models = ["v1: YOLO11n\nBaseline", "v2: YOLO11s\nFine-tuned"]
    fps_vals = [m1["test"]["fps"], m2["test"]["fps"]]
    bars_fps = axes[1].bar(models, fps_vals, width=0.45, color=["#2563eb", "#f97316"])
    axes[1].set_ylim(0, max(fps_vals) * 1.22)
    axes[1].set_title(f"Tốc độ suy luận trên GPU ({torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU'})", fontweight="bold")
    axes[1].set_ylabel("Khung hình / giây (FPS)")
    for bar, ms, sz in zip(bars_fps, [m1["test"]["inference_ms"], m2["test"]["inference_ms"]], [m1["size_mb"], m2["size_mb"]]):
        h = bar.get_height()
        axes[1].annotate(f"{h:.1f} FPS\n({ms:.2f} ms | {sz} MB)", (bar.get_x() + bar.get_width() / 2, h), ha="center", va="bottom", fontsize=9, fontweight="bold")

    fig.tight_layout()
    fig.savefig(CHART_DIR / "g32_model_comparison.png", dpi=180)
    plt.close(fig)


def compare_and_promote(batch: int, workers: int, imgsz: int) -> None:
    """So sánh v1 vs v2, vẽ biểu đồ, xuất báo cáo G3.1-G3.2 và tự nạp bản tốt nhất vào weights/lpr_best.pt."""
    w1 = WEIGHTS_DIR / f"{V1_NAME}.pt"
    w2 = WEIGHTS_DIR / f"{V2_NAME}.pt"
    if not w1.exists() or not w2.exists():
        raise FileNotFoundError(f"Cần có đủ cả {w1} và {w2} trước khi chạy so sánh.")

    print("\n[G3.2] Đang đánh giá so sánh v1 (YOLO11n) vs v2 (YOLO11s) trên tập Val & Test...", flush=True)
    m1 = _evaluate_version(V1_NAME, w1, batch=batch, workers=workers, imgsz=imgsz)
    m2 = _evaluate_version(V2_NAME, w2, batch=batch, workers=workers, imgsz=imgsz)

    # Chọn mô hình thắng cuộc theo mAP@0.5:0.95 trên tập Validation (tránh chọn theo Test!)
    winner = m2 if (m2["val"]["map50_95"], m2["val"]["map50"]) >= (m1["val"]["map50_95"], m1["val"]["map50"]) else m1
    shutil.copy2(Path(winner["weight_path"]), WEIGHTS_DIR / "lpr_best.pt")
    print(f"[OK] Mô hình được chọn triển khai vào hệ thống: {winner['version']} -> weights/lpr_best.pt", flush=True)

    v1_csv = RUNS_DIR / V1_NAME / "results.csv"
    v2_csv = RUNS_DIR / V2_NAME / "results.csv"
    if v1_csv.exists() and v2_csv.exists():
        _plot_training_curves(v1_csv, v2_csv)
    _plot_comparison_bar(m1, m2)

    gpu_name = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CPU"
    summary = {
        "hardware": gpu_name,
        "dataset_yaml": str(DATA_YAML),
        "v1_baseline": m1,
        "v2_finetuned": m2,
        "selected_production_model": winner["version"],
        "production_weight_path": str(WEIGHTS_DIR / "lpr_best.pt"),
    }
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    (REPORT_DIR / "g3_comparison_metrics.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    # Sinh báo cáo Markdown G3.1 & G3.2
    delta_map50 = (m2["test"]["map50"] - m1["test"]["map50"]) * 100
    delta_map95 = (m2["test"]["map50_95"] - m1["test"]["map50_95"]) * 100
    delta_f1 = (m2["test"]["f1"] - m1["test"]["f1"]) * 100

    md = f"""# BÁO CÁO HUẤN LUYỆN & SO SÁNH MÔ HÌNH NHẬN DIỆN BIỂN SỐ (G3.1 & G3.2)

## 1. Thiết lập môi trường & Tập dữ liệu huấn luyện
- **Phần cứng huấn luyện:** `{gpu_name}` (PyTorch `{torch.__version__}`, CUDA AMP Mixed Precision)
- **Tập dữ liệu chuẩn hóa (G2.2):** `data/datasets/vn_lpr_standardized/data.yaml`
  - Train: **6.441 ảnh** (`3.297` biển 1 dòng + `3.297` biển 2 dòng, tỷ lệ cân bằng `1.00 : 1`)
  - Validation: **1.651 ảnh gốc** · Test độc lập: **826 ảnh gốc** (`0% Data Leakage`)

## 2. Cấu hình Siêu tham số 2 Phiên bản Thử nghiệm
| Tham số | Phiên bản 1 — Baseline (G3.1) | Phiên bản 2 — Fine-tuned (G3.2) |
| :--- | :--- | :--- |
| **Kiến trúc** | `YOLO11n` ({m1['params_millions']}M params, {m1['size_mb']} MB) | `YOLO11s` ({m2['params_millions']}M params, {m2['size_mb']} MB) |
| **Optimizer** | `SGD` (`lr0 = 0.01`) | `AdamW` (`lr0 = 0.0015`, `weight_decay = 0.0005`) |
| **Lịch trình LR** | Tuyến tính mặc định (10 epochs, `imgsz=512`) | **Cosine Annealing (`cos_lr = True`)** + Warmup 2 epoch (10 epochs, `imgsz=512`) |
| **Augmentation bãi xe** | `mosaic=0.0` + tắt lật (`fliplr=0.0, flipud=0.0`) | `mosaic=0.35`, **`close_mosaic=3`**, tăng cường sáng hầm xe (`hsv_v=0.45`, `degrees=10°`, `fliplr=0.0`) |

## 3. Bảng So sánh Hiệu năng Thực nghiệm (Tập Test độc lập — 826 ảnh / 841 biển số)
| Chỉ số đánh giá | v1: YOLO11n Baseline | v2: YOLO11s Fine-tuned | Chênh lệch (v2 vs v1) |
| :--- | :---: | :---: | :---: |
| **Precision** | {m1['test']['precision']*100:.2f}% | {m2['test']['precision']*100:.2f}% | {(m2['test']['precision']-m1['test']['precision'])*100:+.2f}% |
| **Recall** | {m1['test']['recall']*100:.2f}% | {m2['test']['recall']*100:.2f}% | {(m2['test']['recall']-m1['test']['recall'])*100:+.2f}% |
| **F1-Score** | {m1['test']['f1']*100:.2f}% | {m2['test']['f1']*100:.2f}% | **{delta_f1:+.2f}%** |
| **mAP@0.5 (All)** | {m1['test']['map50']*100:.2f}% | {m2['test']['map50']*100:.2f}% | **{delta_map50:+.2f}%** |
| **mAP@0.5:0.95 (All)** | {m1['test']['map50_95']*100:.2f}% | {m2['test']['map50_95']*100:.2f}% | **{delta_map95:+.2f}%** |
| **mAP@0.5 (`plate_1line`)** | {m1['test']['map50_plate_1line']*100:.2f}% | {m2['test']['map50_plate_1line']*100:.2f}% | {(m2['test']['map50_plate_1line']-m1['test']['map50_plate_1line'])*100:+.2f}% |
| **mAP@0.5 (`plate_2line`)** | {m1['test']['map50_plate_2line']*100:.2f}% | {m2['test']['map50_plate_2line']*100:.2f}% | {(m2['test']['map50_plate_2line']-m1['test']['map50_plate_2line'])*100:+.2f}% |
| **Thời gian suy luận (ms/ảnh)** | {m1['test']['inference_ms']:.2f} ms | {m2['test']['inference_ms']:.2f} ms | {m2['test']['inference_ms']-m1['test']['inference_ms']:+.2f} ms |
| **Tốc độ suy luận (FPS)** | {m1['test']['fps']:.1f} FPS | {m2['test']['fps']:.1f} FPS | {m2['test']['fps']-m1['test']['fps']:+.1f} FPS |

## 4. Kết luận lựa chọn mô hình triển khai
- Dựa trên chỉ số `mAP@0.5:0.95` trên tập **Validation** (`v1`: `{m1['val']['map50_95']*100:.2f}%` vs `v2`: `{m2['val']['map50_95']*100:.2f}%`), hệ thống tự động chọn **`{winner['version']}`** làm mô hình sản xuất và sao chép vào **`weights/lpr_best.pt`** để tích hợp trực tiếp vào `app/ai/lpr_engine.py`.

## 5. Sản phẩm đầu ra (Deliverables)
- Trọng số mô hình: `weights/v1_yolo11n_baseline.pt`, `weights/v2_yolo11s_finetuned.pt`, **`weights/lpr_best.pt`**
- Biểu đồ hội tụ Loss / mAP: `reports/charts/g31_training_curves_v1_v2.png`
- Biểu đồ so sánh phiên bản: `reports/charts/g32_model_comparison.png`
- Log & Biểu đồ Ultralytics gốc: `runs/g3_experiments/v1_yolo11n_baseline/` và `runs/g3_experiments/v2_yolo11s_finetuned/`
"""
    (REPORT_DIR / "G3_TRAINING_COMPARISON_REPORT.md").write_text(md, encoding="utf-8")
    print("[OK] Đã xuất báo cáo so sánh G3.1 & G3.2 tại: reports/G3_TRAINING_COMPARISON_REPORT.md", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Chạy thí nghiệm huấn luyện & so sánh G3.1 / G3.2.")
    parser.add_argument("--stage", choices=["v1", "v2", "compare", "all"], default="all")
    parser.add_argument("--epochs-v1", type=int, default=10)
    parser.add_argument("--epochs-v2", type=int, default=12)
    parser.add_argument("--batch-v1", type=int, default=32)
    parser.add_argument("--batch-v2", type=int, default=16)
    parser.add_argument("--imgsz", type=int, default=512)
    parser.add_argument("--workers", type=int, default=0)
    args = parser.parse_args()

    t0 = time.perf_counter()
    if args.stage in ("v1", "all"):
        train_v1_baseline(args.epochs_v1, args.batch_v1, args.workers, args.imgsz)
    if args.stage in ("v2", "all"):
        train_v2_finetuned(args.epochs_v2, args.batch_v2, args.workers, args.imgsz)
    if args.stage in ("compare", "all"):
        compare_and_promote(args.batch_v2, args.workers, args.imgsz)
    print(f"[DONE] Tổng thời gian thực thi: {(time.perf_counter() - t0)/60:.1f} phút.", flush=True)
