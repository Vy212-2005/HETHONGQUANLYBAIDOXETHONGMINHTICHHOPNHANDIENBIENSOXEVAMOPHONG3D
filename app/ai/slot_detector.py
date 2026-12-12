"""
app/ai/slot_detector.py
------------------------------------------------------------------------------
Module AI phát hiện trạng thái ô đỗ xe (Trống / Có xe) từ Camera toàn cảnh bãi đỗ
dựa trên bài toán chuẩn của bộ dữ liệu CNRPark+EXT và PKLot.

NGUYÊN LÝ HOẠT ĐỘNG:
    1. Mỗi ô đỗ được định nghĩa bởi 1 đa giác ROI (4 đỉnh pixel trên ảnh camera).
    2. Dùng YOLO phát hiện tất cả các xe (car=2, motorcycle=3, bus=5, truck=7 theo chuẩn COCO).
    3. Tính độ chồng lấn tâm xe / IoU giữa hộp xe và vùng đa giác ROI của từng ô đỗ.
    4. Nếu tâm xe rơi vào đa giác ROI -> ô đó là OCCUPIED, ngược lại là AVAILABLE.
"""

from typing import Dict, List, Tuple
import cv2
import numpy as np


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
