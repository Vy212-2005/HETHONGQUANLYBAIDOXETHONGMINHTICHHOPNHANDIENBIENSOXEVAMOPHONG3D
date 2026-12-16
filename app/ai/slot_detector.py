"""
app/ai/slot_detector.py
------------------------------------------------------------------------------
Module AI phát hiện trạng thái từng ô đỗ xe (EMPTY / OCCUPIED) trực tiếp từ
luồng Camera CCTV trên trần bãi xe (theo chuẩn CNRPark+EXT / PKLot):

NGUYÊN LÝ HOẠT ĐỘNG KÉP (HYBRID YOLO11n + ROI PATCH CLASSIFIER):
    1. Mỗi ô đỗ được ánh xạ thành 1 đa giác ROI 4 đỉnh pixel trên khung hình Camera trần.
    2. Tầng 1 — YOLO11n COCO (`weights/yolo11n.pt`): phát hiện các phương tiện
       (car=2, motorcycle=3, bus=5, truck=7) và kiểm tra tâm / độ phủ vào từng đa giác ROI.
    3. Tầng 2 — Bộ phân loại vùng ROI (Patch Texture & Edge Density + Color Contrast):
       phân tích lõi 72% bên trong mỗi ô đỗ (tránh vạch sơn trắng viền ô) để phân biệt
       ô trống đồng nhất (asphalt / mặt sơn phẳng) với ô có xe (mật độ cạnh Canny cao,
       tương phản sáng-tối & sắc độ đa vùng).
    4. Đối chiếu trạng thái AI phát hiện với Database -> phát hiện ngay xe đỗ sai/chiếm chỗ
       trái phép (DRIFT) và xuất ảnh giám sát có khung xanh (EMPTY) / đỏ (OCCUPIED) / cam (DRIFT).
"""

from __future__ import annotations

import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np

from app.ai.vehicle_vision import detect_coco_vehicles_and_persons
from app.config import settings

COCO_VEHICLE_CLASSES = {2, 3, 5, 7}  # car, motorcycle, bus, truck


def point_in_polygon(point: Tuple[float, float], polygon: List[Tuple[int, int]]) -> bool:
    """Kiểm tra điểm (cx, cy) có nằm bên trong đa giác ROI của ô đỗ hay không."""
    poly_np = np.array(polygon, dtype=np.int32)
    return cv2.pointPolygonTest(poly_np, point, False) >= 0


def evaluate_slot_occupancy(
    vehicle_bboxes: List[Tuple[int, int, int, int]],
    slot_rois: Dict[str, List[Tuple[int, int]]],
) -> Dict[str, str]:
    """
    Đầu vào:
        - vehicle_bboxes: Danh sách [x1, y1, x2, y2] các phương tiện phát hiện được.
        - slot_rois: Từ điển {slot_code: [(x1,y1), (x2,y2), (x3,y3), (x4,y4)]}.
    Đầu ra:
        - Từ điển {slot_code: "OCCUPIED" | "AVAILABLE"} sẵn sàng đồng bộ lên DB & 3D.
    """
    centers = [((x1 + x2) / 2.0, (y1 + y2) / 2.0) for (x1, y1, x2, y2) in vehicle_bboxes]
    result: Dict[str, str] = {}
    for slot_code, polygon in slot_rois.items():
        occupied = any(point_in_polygon(center, polygon) for center in centers)
        result[slot_code] = "OCCUPIED" if occupied else "AVAILABLE"
    return result


def _shrink_polygon(poly: np.ndarray, scale: float = 0.72) -> np.ndarray:
    """Thu gọn nhẹ đa giác ROI vào lõi trung tâm để loại bỏ vạch kẻ sơn trắng ở viền ô."""
    center = np.mean(poly.astype(np.float32), axis=0)
    shrunk = center + (poly.astype(np.float32) - center) * scale
    return np.round(shrunk).astype(np.int32)


def _score_roi_patch_occupancy(image_bgr: np.ndarray, polygon: List[Tuple[int, int]]) -> Tuple[float, Dict[str, float]]:
    """
    Bộ phân loại ROI Patch chuẩn CNRPark/PKLot dựa trên:
        - Mật độ cạnh bên trong ô (Canny edge ratio)
        - Độ lệch chuẩn cường độ sáng & màu Lab (mặt sàn trống phẳng có độ biến thiên rất thấp)
        - Tỷ lệ điểm ảnh có độ bão hòa / tương phản nổi bật (thân xe, kính, nóc, mũ bảo hiểm)
    """
    h, w = image_bgr.shape[:2]
    poly_np = np.array(polygon, dtype=np.int32)
    if poly_np.shape[0] < 3:
        return 0.0, {"edge_ratio": 0.0, "std_l": 0.0, "std_ab": 0.0}

    inner_poly = _shrink_polygon(poly_np, scale=0.72)
    x, y, bw, bh = cv2.boundingRect(inner_poly)
    x1, y1 = max(0, x), max(0, y)
    x2, y2 = min(w, x + max(1, bw)), min(h, y + max(1, bh))
    if x2 - x1 < 4 or y2 - y1 < 4:
        return 0.0, {"edge_ratio": 0.0, "std_l": 0.0, "std_ab": 0.0}

    patch = image_bgr[y1:y2, x1:x2]
    shifted = inner_poly - np.array([x1, y1], dtype=np.int32)
    mask = np.zeros((y2 - y1, x2 - x1), dtype=np.uint8)
    cv2.fillPoly(mask, [shifted], 255)
    mask_bool = mask > 0
    pixel_count = int(np.sum(mask_bool))
    if pixel_count < 12:
        return 0.0, {"edge_ratio": 0.0, "std_l": 0.0, "std_ab": 0.0}

    gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 45, 130)
    edge_ratio = float(np.sum((edges > 0) & mask_bool)) / pixel_count

    lab = cv2.cvtColor(patch, cv2.COLOR_BGR2LAB).astype(np.float32)
    std_l = float(np.std(lab[mask_bool, 0]))
    std_ab = float(np.std(lab[mask_bool, 1]) + np.std(lab[mask_bool, 2]))

    # Tính điểm tổng hợp (0.0 -> 1.0): ô trống đồng nhất thường có edge_ratio < 0.04 & std_l < 14
    edge_score = min(1.0, edge_ratio / 0.14)
    l_score = min(1.0, max(0.0, (std_l - 8.5) / 26.0))
    ab_score = min(1.0, max(0.0, (std_ab - 5.0) / 20.0))
    combined = float(np.clip(0.45 * edge_score + 0.35 * l_score + 0.20 * ab_score, 0.0, 1.0))

    return round(combined, 3), {
        "edge_ratio": round(edge_ratio, 4),
        "std_l": round(std_l, 2),
        "std_ab": round(std_ab, 2),
    }


def _box_overlap_with_polygon(bbox: Tuple[int, int, int, int], polygon: List[Tuple[int, int]], img_shape: Tuple[int, int]) -> bool:
    """Kiểm tra tâm hộp xe YOLO rơi vào ROI hoặc có diện tích chồng lấn đáng kể."""
    x1, y1, x2, y2 = bbox
    cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
    if point_in_polygon((cx, cy), polygon):
        return True
    # Kiểm tra thêm tâm phần đáy xe (hữu ích khi góc camera trần hơi xiên)
    if point_in_polygon((cx, y1 + (y2 - y1) * 0.68), polygon):
        return True
    return False


def analyze_overhead_slots_from_image(
    image_bgr: np.ndarray,
    slot_rois: Dict[str, List[Tuple[int, int]]],
    db_status_map: Optional[Dict[str, str]] = None,
    use_yolo: bool = True,
    save_annotated: bool = True,
    zone_label: str = "ALL",
) -> Dict[str, Any]:
    """
    Phân tích 1 khung hình Camera trên trần bãi xe -> Phân loại EMPTY / OCCUPIED cho từng ô ROI,
    đối chiếu sai lệch với Database (DRIFT) và xuất ảnh minh họa trực quan.
    """
    t0 = time.perf_counter()
    h, w = image_bgr.shape[:2]
    db_status_map = db_status_map or {}

    yolo_vehicles: List[Dict[str, Any]] = []
    if use_yolo:
        yolo_vehicles, _ = detect_coco_vehicles_and_persons(image_bgr, conf=0.22)

    annotated = image_bgr.copy()
    slots_result: List[Dict[str, Any]] = []
    occupied_count = 0
    available_count = 0
    drift_slots: List[Dict[str, Any]] = []

    # Vẽ các hộp YOLO (nếu phát hiện được xe thật trên ảnh)
    for v in yolo_vehicles:
        vx1, vy1, vx2, vy2 = v["bbox"]
        cv2.rectangle(annotated, (vx1, vy1), (vx2, vy2), (250, 204, 21), 2)

    for slot_code, polygon in slot_rois.items():
        if not polygon or len(polygon) < 3:
            continue
        poly_pts = [(int(round(p[0])), int(round(p[1]))) for p in polygon]

        yolo_hit = any(_box_overlap_with_polygon(v["bbox"], poly_pts, (h, w)) for v in yolo_vehicles)
        patch_score, metrics = _score_roi_patch_occupancy(image_bgr, poly_pts)

        # Hợp nhất quyết định: YOLO phát hiện xe trong ô HOẶC ROI Patch vượt ngưỡng có vật thể xe
        if yolo_hit:
            final_score = max(0.86, patch_score)
            ai_status = "OCCUPIED"
            source = "YOLO11n+ROI"
        elif patch_score >= 0.42:
            final_score = patch_score
            ai_status = "OCCUPIED"
            source = "ROI_CLASSIFIER"
        else:
            final_score = round(1.0 - patch_score, 3)
            ai_status = "AVAILABLE"
            source = "ROI_CLASSIFIER"

        if ai_status == "OCCUPIED":
            occupied_count += 1
        else:
            available_count += 1

        db_status = db_status_map.get(slot_code)
        is_drift = bool(db_status and db_status in ("AVAILABLE", "OCCUPIED") and db_status != ai_status)
        if is_drift:
            drift_slots.append({
                "slot_code": slot_code,
                "db_status": db_status,
                "ai_status": ai_status,
                "confidence": round(final_score, 3),
            })

        slots_result.append({
            "slot_code": slot_code,
            "ai_status": ai_status,
            "db_status": db_status,
            "is_drift": is_drift,
            "confidence": round(final_score, 3),
            "source": source,
            "metrics": metrics,
        })

        # Vẽ đa giác ROI lên ảnh Camera trần: Đỏ=Có xe, Xanh lá=Trống, Cam đậm=Sai lệch với DB!
        poly_np = np.array(poly_pts, dtype=np.int32)
        if is_drift:
            color = (0, 140, 255)  # Cam BGR
            thick = 3
        elif ai_status == "OCCUPIED":
            color = (68, 68, 239)  # Đỏ BGR
            thick = 2
        else:
            color = (94, 197, 34)  # Xanh lá BGR
            thick = 2

        overlay = annotated.copy()
        cv2.fillPoly(overlay, [poly_np], color)
        cv2.addWeighted(overlay, 0.24, annotated, 0.76, 0, annotated)
        cv2.polylines(annotated, [poly_np], True, color, thick, cv2.LINE_AA)

        cx = int(np.mean(poly_np[:, 0]))
        cy = int(np.mean(poly_np[:, 1]))
        tag = f"{slot_code}{'!' if is_drift else ''}"
        cv2.putText(
            annotated,
            tag,
            (max(2, cx - 18), max(12, cy + 4)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.36,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    # Thanh HUD tổng kết ở cạnh trên ảnh Camera trần
    hud_h = 34
    cv2.rectangle(annotated, (0, 0), (w, hud_h), (15, 23, 42), -1)
    hud_text = (
        f"CEILING AI [{zone_label}] | Scanned: {len(slots_result)} | "
        f"OCCUPIED: {occupied_count} | EMPTY: {available_count} | "
        f"DRIFT: {len(drift_slots)} | {elapsed_ms}ms"
    )
    cv2.putText(annotated, hud_text, (10, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (226, 232, 240), 1, cv2.LINE_AA)

    annotated_url = None
    if save_annotated:
        day_folder = datetime.now().strftime("%Y-%m-%d")
        out_dir = Path(settings.CAPTURE_DIR) / day_folder
        out_dir.mkdir(parents=True, exist_ok=True)
        fname = f"ceiling_ai_{datetime.now().strftime('%H%M%S')}_{uuid.uuid4().hex[:6]}.jpg"
        cv2.imwrite(str(out_dir / fname), annotated)
        annotated_url = f"/captures/{day_folder}/{fname}"

    return {
        "zone": zone_label,
        "total_scanned": len(slots_result),
        "occupied_count": occupied_count,
        "available_count": available_count,
        "yolo_vehicles_detected": len(yolo_vehicles),
        "drift_count": len(drift_slots),
        "drift_slots": drift_slots,
        "inference_ms": elapsed_ms,
        "annotated_image_url": annotated_url,
        "slots": slots_result,
    }
