"""
app/ai/vehicle_vision.py
------------------------------------------------------------------------------
MODULE AI THỊ GIÁC PHƯƠNG TIỆN & KHUÔN MẶT TÀI XẾ:
    1. Vehicle Attributes AI:
       - Tự động phân loại Ô tô vs Xe máy vs Xe máy điện (YOLO11n COCO + Cú pháp biển số VN).
       - Phân loại kiểu thân xe (Sedan / SUV / Hatchback / Xe tay ga / Xe số / Xe máy điện).
       - Gợi ý hãng xe phổ biến tại Việt Nam & trích xuất màu sơn chuẩn HSV (chống biển số giả).
       - Đối chiếu kép lúc vào vs lúc ra để phát hiện gian lận gắn biển giả sang xe khác màu/khác loại.
    2. Face Snapshot & Visual Embedding Matching:
       - Phát hiện người lái (YOLO11n COCO class `person`) -> cắt vùng khuôn mặt / đầu tài xế.
       - Dự phòng cắt vùng kính lái cabin / người điều khiển phía trên biển số nếu góc cam xa.
       - Tính vector đặc trưng 128 chiều (Spatial HOG + Lab Color Histogram chuẩn hóa L2)
         và so khớp Cosine Similarity (0–100%) giữa cổng vào và cổng ra.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np

from app.config import BASE_DIR, settings

logger = logging.getLogger("smart_parking.vision")

COCO_VEHICLE_CLASS_MAP = {
    2: "CAR",
    3: "MOTORBIKE",
    5: "CAR",
    7: "CAR",
}


class _CocoDetectorHolder:
    """Lazy-loader cho mô hình YOLO11n COCO có sẵn trong weights/yolo11n.pt."""

    def __init__(self) -> None:
        self._loaded = False
        self._model = None
        self._lock = threading.Lock()

    def get_model(self):
        if self._loaded:
            return self._model
        with self._lock:
            if self._loaded:
                return self._model
            weights_path = BASE_DIR / "weights" / "yolo11n.pt"
            if not weights_path.exists():
                logger.info("Không tìm thấy weights/yolo11n.pt -> chạy chế độ OpenCV Heuristic.")
                self._loaded = True
                return None
            try:
                from ultralytics import YOLO

                self._model = YOLO(str(weights_path))
                self._model.fuse()
                logger.info("Đã nạp & fuse mô hình YOLO11n COCO cho Vehicle Attributes & Face/Slot AI.")
            except Exception as exc:
                logger.warning("Không thể nạp YOLO11n COCO (%s) -> dùng OpenCV fallback.", exc)
                self._model = None
            finally:
                self._loaded = True
        return self._model


_coco_holder = _CocoDetectorHolder()


def detect_coco_vehicles_and_persons(
    image_bgr: np.ndarray,
    conf: float = 0.25,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Chạy YOLO11n COCO trên ảnh để tách danh sách phương tiện (car/motorcycle/bus/truck)
    và danh sách người (person) phục vụ phân loại xe & cắt ảnh khuôn mặt tài xế.
    """
    model = _coco_holder.get_model()
    if model is None or image_bgr is None or image_bgr.size == 0:
        return [], []

    try:
        import torch

        use_cuda = bool(settings.LPR_USE_GPU and torch.cuda.is_available())
        results = model.predict(
            source=image_bgr,
            conf=conf,
            classes=[0, 2, 3, 5, 7],
            imgsz=512 if use_cuda else 320,
            device=0 if use_cuda else "cpu",
            verbose=False,
        )
    except Exception as exc:
        logger.warning("Lỗi suy luận YOLO11n COCO: %s", exc)
        return [], []

    vehicles: List[Dict[str, Any]] = []
    persons: List[Dict[str, Any]] = []
    for res in results:
        if res.boxes is None:
            continue
        for box in res.boxes:
            cls_id = int(box.cls[0])
            score = float(box.conf[0])
            x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
            area = max(1, (x2 - x1) * (y2 - y1))
            item = {"cls_id": cls_id, "conf": score, "bbox": (x1, y1, x2, y2), "area": area}
            if cls_id == 0:
                persons.append(item)
            elif cls_id in COCO_VEHICLE_CLASS_MAP:
                item["vehicle_type"] = COCO_VEHICLE_CLASS_MAP[cls_id]
                vehicles.append(item)

    vehicles.sort(key=lambda d: d["area"], reverse=True)
    persons.sort(key=lambda d: d["area"], reverse=True)
    return vehicles, persons


def _extract_paint_color_from_roi(roi_bgr: np.ndarray) -> Tuple[str, str]:
    """Trích xuất màu sơn thân xe chuẩn HSV, loại bỏ bóng đen/chói trắng nhẹ ở rìa."""
    if roi_bgr is None or roi_bgr.size == 0:
        return "#94a3b8", "Bạc / Xám"

    small = cv2.resize(roi_bgr, (64, 64), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV).reshape(-1, 3)

    # Lọc bỏ các điểm quá tối (lốp/gầm) nếu vẫn còn đủ pixel sáng
    bright_mask = hsv[:, 2] >= 28
    valid = hsv[bright_mask] if np.sum(bright_mask) > 200 else hsv

    sat_mask = valid[:, 1] >= 48
    sat_ratio = float(np.mean(sat_mask))
    v_med = float(np.median(valid[:, 2]))

    if sat_ratio < 0.24:
        if v_med > 180:
            return "#f1efe7", "Trắng"
        if v_med < 74:
            return "#334155", "Đen"
        return "#94a3b8", "Bạc / Xám"

    h_vals = valid[sat_mask, 0]
    h_med = float(np.median(h_vals))

    if h_med < 10 or h_med >= 168:
        return "#f47265", "Đỏ"
    if h_med < 23:
        return "#f59e56", "Cam"
    if h_med < 36:
        return "#f7c948", "Vàng"
    if h_med < 85:
        return "#52c48c", "Xanh lá"
    if h_med < 130:
        return "#56b4e9", "Xanh dương"
    return "#a88beb", "Tím"


def classify_vehicle_attributes(
    image_bgr: np.ndarray,
    plate_bbox: Optional[Tuple[int, int, int, int]] = None,
    plate_number: str = "",
    plate_layout: str = "unknown",
    vehicles: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Phân loại toàn diện thuộc tính phương tiện:
        - vehicle_type: CAR | MOTORBIKE | E_MOTORBIKE
        - body_style:   Sedan | SUV | Hatchback | Xe tay ga | Xe số | Xe máy điện
        - brand:        Hãng xe gợi ý (VinFast / Toyota / Honda / Hyundai / Yamaha / ...)
        - color_hex & color_name: Màu sơn chủ đạo
        - vehicle_bbox: [x1, y1, x2, y2] nếu YOLO phát hiện được khung toàn xe
    """
    h, w = image_bgr.shape[:2]
    if vehicles is None:
        vehicles, _ = detect_coco_vehicles_and_persons(image_bgr)

    # Tìm khung xe chứa biển số (hoặc khung xe lớn nhất)
    chosen_vehicle = None
    if vehicles:
        if plate_bbox is not None:
            px = (plate_bbox[0] + plate_bbox[2]) / 2.0
            py = (plate_bbox[1] + plate_bbox[3]) / 2.0
            for v in vehicles:
                vx1, vy1, vx2, vy2 = v["bbox"]
                if vx1 - 30 <= px <= vx2 + 30 and vy1 - 30 <= py <= vy2 + 30:
                    chosen_vehicle = v
                    break
        if chosen_vehicle is None:
            chosen_vehicle = vehicles[0]

    # 1. Xác định Loại xe (CAR / MOTORBIKE / E_MOTORBIKE) kết hợp YOLO + Quy chuẩn biển số VN
    raw_upper = (plate_number or "").strip().upper()
    clean_plate = re.sub(r"[^A-Z0-9]", "", raw_upper)
    is_emoto_plate = bool(re.match(r"^\d{2}MD", clean_plate))
    # Xe máy 5 số có 9 ký tự dạng 29B112345 (hoặc đã định dạng có dấu '-' dạng 29B1-...)
    is_moto_plate = bool(
        re.match(r"^\d{2}[A-Z]\d-", raw_upper) or re.match(r"^\d{2}[A-Z]\d\d{5}$", clean_plate)
    ) and not is_emoto_plate
    # Ô tô: 30A-555.99 (2 số + 1..2 chữ cái + 4..5 số, không có số ngay sau chữ cái đầu tiên)
    is_car_plate = bool(
        re.match(r"^\d{2}[A-Z]{1,2}-", raw_upper) or re.match(r"^\d{2}[A-Z]{1,2}\d{4,5}$", clean_plate)
    ) and not is_emoto_plate and not is_moto_plate

    if is_emoto_plate:
        detected_type = "E_MOTORBIKE"
        type_conf = 0.94
    elif chosen_vehicle is not None:
        detected_type = chosen_vehicle["vehicle_type"]
        type_conf = round(float(chosen_vehicle["conf"]), 3)
        # Nếu biển số rõ chuẩn xe máy 9 ký tự (29B1-...) thì ưu tiên xe máy
        if is_moto_plate and detected_type == "CAR":
            detected_type = "MOTORBIKE"
    elif is_moto_plate or plate_layout == "plate_2line":
        detected_type = "MOTORBIKE"
        type_conf = 0.78
    elif is_car_plate or plate_layout == "plate_1line":
        detected_type = "CAR"
        type_conf = 0.80
    else:
        detected_type = "CAR"
        type_conf = 0.65

    # 2. Cắt vùng thân xe (tránh vùng biển số) để trích xuất màu sơn chính xác
    if chosen_vehicle is not None:
        vx1, vy1, vx2, vy2 = chosen_vehicle["bbox"]
        vw, vh = max(1, vx2 - vx1), max(1, vy2 - vy1)
        # Lấy vùng giữa thân xe (tránh kính lái phía trên và bánh xe phía dưới)
        ry1 = min(h - 1, max(0, vy1 + int(vh * 0.30)))
        ry2 = min(h, max(ry1 + 4, vy1 + int(vh * 0.74)))
        rx1 = min(w - 1, max(0, vx1 + int(vw * 0.14)))
        rx2 = min(w, max(rx1 + 4, vx2 - int(vw * 0.14)))
        color_roi = image_bgr[ry1:ry2, rx1:rx2]
        aspect = vw / float(vh)
    elif plate_bbox is not None:
        x1, y1, x2, y2 = plate_bbox
        bw, bh = max(1, x2 - x1), max(1, y2 - y1)
        sx1, sx2 = max(0, x1 - bw), min(w, x2 + bw)
        sy1, sy2 = max(0, y1 - int(bh * 1.8)), min(h, y2 + int(bh * 0.6))
        color_roi = image_bgr[sy1:sy2, sx1:sx2]
        aspect = w / float(max(1, h))
    else:
        color_roi = image_bgr
        aspect = w / float(max(1, h))

    color_hex, color_name = _extract_paint_color_from_roi(color_roi)

    # 3. Phân loại kiểu thân xe (Body Style) & Hãng xe gợi ý (Brand)
    if detected_type == "E_MOTORBIKE":
        body_style = "Xe máy điện"
        brand = "VinFast Klara / Evo"
    elif detected_type == "MOTORBIKE":
        if aspect >= 0.78:
            body_style = "Xe tay ga"
            brand = "Honda SH / Vision" if color_name in ("Trắng", "Đen", "Đỏ", "Bạc / Xám") else "Piaggio / Yamaha"
        else:
            body_style = "Xe số"
            brand = "Honda Wave / Future" if color_name in ("Đỏ", "Đen", "Xanh dương") else "Yamaha Sirius"
    else:
        if chosen_vehicle is not None and chosen_vehicle["cls_id"] in (5, 7):
            body_style = "SUV / Bán tải"
            brand = "Ford / Toyota"
        elif aspect < 1.18:
            body_style = "SUV"
            brand = "VinFast VF8" if color_name in ("Xanh dương", "Trắng", "Xanh lá") else "Hyundai / Kia"
        elif aspect < 1.48:
            body_style = "Hatchback"
            brand = "VinFast VF5" if color_name in ("Cam", "Vàng", "Xanh dương", "Đỏ") else "Kia / Mazda"
        else:
            body_style = "Sedan"
            brand = "Toyota Vios / Camry" if color_name in ("Trắng", "Bạc / Xám", "Đen") else "Honda / Mazda"

    return {
        "vehicle_type": detected_type,
        "type_confidence": type_conf,
        "body_style": body_style,
        "brand": brand,
        "color_hex": color_hex,
        "color_name": color_name,
        "vehicle_bbox": list(chosen_vehicle["bbox"]) if chosen_vehicle else None,
    }


def compute_face_embedding(face_bgr: np.ndarray) -> List[float]:
    """
    Sinh vector đặc trưng khuôn mặt 128 chiều chuẩn hóa L2 (bền vững với độ sáng):
        - 64 chiều: Spatial Gradient Orientation Histogram (4x4 ô x 4 hướng góc cạnh khuôn mặt)
        - 64 chiều: Spatial Lab Chromaticity + Luminance Contrast (4x4 ô x 4 thống kê kênh)
    """
    if face_bgr is None or face_bgr.size == 0:
        return [0.0] * 128

    resized = cv2.resize(face_bgr, (64, 64), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
    gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(4, 4)).apply(gray)

    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    mag, ang = cv2.cartToPolar(gx, gy, angleInDegrees=True)
    ang = np.mod(ang, 180.0)

    lab = cv2.cvtColor(resized, cv2.COLOR_BGR2LAB).astype(np.float32) / 255.0

    feats: List[float] = []
    cell = 16  # 64 / 4 = 16px mỗi ô lưới 4x4
    for r in range(4):
        for c in range(4):
            y1, y2 = r * cell, (r + 1) * cell
            x1, x2 = c * cell, (c + 1) * cell

            # 4 hướng gradient (0-45, 45-90, 90-135, 135-180)
            m_cell = mag[y1:y2, x1:x2]
            a_cell = ang[y1:y2, x1:x2]
            hist, _ = np.histogram(a_cell, bins=4, range=(0.0, 180.0), weights=m_cell)
            h_norm = float(np.linalg.norm(hist)) + 1e-6
            feats.extend((hist / h_norm).tolist())

            # 4 đặc trưng Lab vùng khuôn mặt / mũ / áo cổ
            lab_cell = lab[y1:y2, x1:x2]
            feats.append(float(np.mean(lab_cell[:, :, 0])))
            feats.append(float(np.std(lab_cell[:, :, 0])))
            feats.append(float(np.mean(lab_cell[:, :, 1])))
            feats.append(float(np.mean(lab_cell[:, :, 2])))

    vec = np.array(feats, dtype=np.float32)
    norm = float(np.linalg.norm(vec))
    if norm > 1e-6:
        vec = vec / norm
    return [round(float(v), 5) for v in vec.tolist()]


def compare_face_embeddings(emb_a: Optional[List[float]], emb_b: Optional[List[float]]) -> Dict[str, Any]:
    """Tính độ tương đồng Cosine Similarity (0.0 -> 1.0) giữa ảnh tài xế lúc vào và lúc ra."""
    if not emb_a or not emb_b or len(emb_a) != len(emb_b):
        return {"available": False, "similarity": None, "percent": None, "verdict": "UNAVAILABLE"}

    va = np.array(emb_a, dtype=np.float32)
    vb = np.array(emb_b, dtype=np.float32)
    denom = float(np.linalg.norm(va) * np.linalg.norm(vb))
    if denom <= 1e-8:
        return {"available": False, "similarity": 0.0, "percent": 0.0, "verdict": "UNAVAILABLE"}

    cos = float(np.clip(np.dot(va, vb) / denom, 0.0, 1.0))
    pct = round(cos * 100.0, 1)
    if cos >= 0.80:
        verdict = "MATCH"
    elif cos >= 0.65:
        verdict = "REVIEW"
    else:
        verdict = "MISMATCH"
    return {"available": True, "similarity": round(cos, 4), "percent": pct, "verdict": verdict}


def extract_driver_face_snapshot(
    image_bgr: np.ndarray,
    plate_bbox: Optional[Tuple[int, int, int, int]] = None,
    vehicle_bbox: Optional[List[int]] = None,
    persons: Optional[List[Dict[str, Any]]] = None,
    prefix: str = "face",
) -> Dict[str, Any]:
    """
    Cắt ảnh khuôn mặt tài xế / vùng cabin lái xe, lưu thành ảnh JPEG riêng và sinh Face Embedding 128D.
    Ưu tiên:
        1. Người (person) phát hiện bởi YOLO11n -> cắt 42% phía trên (vùng đầu & mặt tài xế).
        2. Vùng kính lái / phía trên thân xe (nếu là ảnh ô tô toàn cảnh).
        3. Vùng phía trên biển số (fallback khi ảnh chụp cận).
    """
    h, w = image_bgr.shape[:2]
    if persons is None:
        _, persons = detect_coco_vehicles_and_persons(image_bgr)

    source_mode = "CABIN_REGION"
    fx1, fy1, fx2, fy2 = 0, 0, w, max(1, h // 2)

    if persons:
        p = persons[0]
        px1, py1, px2, py2 = p["bbox"]
        ph = max(1, py2 - py1)
        fx1, fy1 = max(0, px1), max(0, py1)
        fx2, fy2 = min(w, px2), min(h, py1 + max(24, int(ph * 0.44)))
        source_mode = "YOLO_PERSON_FACE"
    elif vehicle_bbox is not None:
        vx1, vy1, vx2, vy2 = vehicle_bbox
        vw, vh = max(1, vx2 - vx1), max(1, vy2 - vy1)
        fx1 = max(0, vx1 + int(vw * 0.12))
        fx2 = min(w, vx2 - int(vw * 0.12))
        fy1 = max(0, vy1)
        fy2 = min(h, vy1 + max(28, int(vh * 0.48)))
        source_mode = "VEHICLE_CABIN_CROP"
    elif plate_bbox is not None:
        px1, py1, px2, py2 = plate_bbox
        bw = max(1, px2 - px1)
        fx1 = max(0, px1 - int(bw * 0.8))
        fx2 = min(w, px2 + int(bw * 0.8))
        fy1 = 0
        fy2 = max(32, min(h, py1))
        source_mode = "UPPER_FRAME_CROP"

    crop = image_bgr[fy1:fy2, fx1:fx2]
    if crop.size == 0:
        crop = image_bgr

    embedding = compute_face_embedding(crop)

    # Lưu ảnh khuôn mặt / cabin kèm khung gọn đẹp để đối chiếu trực quan tại cổng ra
    thumb = cv2.resize(crop, (240, 180), interpolation=cv2.INTER_AREA)
    day_folder = datetime.now().strftime("%Y-%m-%d")
    out_dir = Path(settings.CAPTURE_DIR) / day_folder
    out_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{prefix}_{datetime.now().strftime('%H%M%S')}_{uuid.uuid4().hex[:6]}.jpg"
    cv2.imwrite(str(out_dir / filename), thumb)

    return {
        "face_image_url": f"/captures/{day_folder}/{filename}",
        "face_bbox": [int(fx1), int(fy1), int(fx2), int(fy2)],
        "face_source": source_mode,
        "face_embedding": embedding,
        "face_embedding_json": json.dumps(embedding),
    }


def compare_vehicle_attributes(
    entry_type: Optional[str],
    entry_color_name: Optional[str],
    entry_body_style: Optional[str],
    exit_type: Optional[str],
    exit_color_name: Optional[str],
    exit_body_style: Optional[str],
) -> Dict[str, Any]:
    """
    Đối chiếu kép Thuộc tính phương tiện lúc VÀO vs lúc RA (chống gian lận gắn biển số giả):
        - Sai Loại xe (VD: Vào CAR ≠ Ra MOTORBIKE) -> HIGH RISK (Bắt buộc khóa Barrier!)
        - Sai Màu sơn rõ rệt (VD: Vào Trắng ≠ Ra Đỏ) -> HIGH RISK (Cảnh báo nghi vấn biển số giả!)
        - Sai Kiểu thân xe (VD: Vào Sedan ≠ Ra SUV) -> MEDIUM RISK (Cần nhân viên kiểm tra)
    """
    mismatches: List[str] = []
    risk_level = "LOW"

    e_type = (entry_type or "").upper()
    x_type = (exit_type or "").upper()
    type_match = True
    if e_type and x_type and e_type != x_type:
        # Cho phép MOTORBIKE vs E_MOTORBIKE ở mức cảnh báo trung bình nếu chỉ khác điện/xăng
        if {e_type, x_type} == {"MOTORBIKE", "E_MOTORBIKE"}:
            type_match = False
            mismatches.append(f"Khác phân nhóm xe máy: Lúc vào {e_type} ≠ Lúc ra {x_type}")
            risk_level = "MEDIUM"
        else:
            type_match = False
            mismatches.append(f"NGHI VẤN GẮN BIỂN GIẢ: Loại xe lúc vào ({e_type}) ≠ Lúc ra ({x_type})!")
            risk_level = "HIGH"

    e_col = (entry_color_name or "").strip()
    x_col = (exit_color_name or "").strip()
    color_match = True
    if e_col and x_col and e_col.lower() != x_col.lower():
        # Bạc / Xám và Trắng có thể bị lệch sáng nhẹ ngoài trời -> MEDIUM; màu hoàn toàn khác -> HIGH
        neutral_pair = {e_col, x_col}.issubset({"Trắng", "Bạc / Xám"})
        color_match = False
        if neutral_pair:
            mismatches.append(f"Màu sơn hơi lệch sáng: Lúc vào {e_col} / Lúc ra {x_col}")
            if risk_level == "LOW":
                risk_level = "MEDIUM"
        else:
            mismatches.append(f"NGHI VẤN BIỂN SỐ GIẢ: Màu sơn lúc vào ({e_col}) ≠ Lúc ra ({x_col})!")
            risk_level = "HIGH"

    e_body = (entry_body_style or "").strip()
    x_body = (exit_body_style or "").strip()
    body_match = True
    if e_body and x_body and e_body.lower() != x_body.lower():
        body_match = False
        mismatches.append(f"Kiểu dáng thân xe khác: Lúc vào ({e_body}) ≠ Lúc ra ({x_body})")
        if risk_level == "LOW":
            risk_level = "MEDIUM"

    return {
        "is_match": risk_level == "LOW",
        "fraud_alert": risk_level == "HIGH",
        "risk_level": risk_level,
        "type_match": type_match,
        "color_match": color_match,
        "body_match": body_match,
        "mismatches": mismatches,
    }
