"""
app/ai/preprocessor.py
------------------------------------------------------------------------------
Tầng tiền xử lý ảnh biển số xe bằng OpenCV:
1. Chuẩn hóa kích thước, tăng cường tương phản cục bộ bằng CLAHE (hữu ích trong hầm xe tối).
2. Khử nhiễu giữ biên (Bilateral Filter).
3. Tự động phân biệt biển số Việt Nam 1 dòng (tỷ lệ W/H >= 2.2) và 2 dòng (W/H < 2.2)
   để tách thành 2 dải ảnh riêng biệt trước khi đưa vào OCR.
4. Bộ phát hiện vùng biển số dự phòng (OpenCV Contour) khi chưa nạp trọng số YOLO riêng.
"""

from typing import List, Optional, Tuple
import cv2
import numpy as np


def enhance_plate_crop(plate_bgr: np.ndarray, add_border: bool = True) -> np.ndarray:
    """
    Tăng cường độ nét, tương phản và thêm biên đệm an toàn cho ảnh biển số đã cắt (Tối ưu G4.2):
    - Resize tối thiểu chiều cao 160px bằng nội suy CUBIC để chữ sắc nét.
    - Tăng cường tương phản cục bộ bằng CLAHE (hữu ích cho hầm bãi xe thiếu sáng).
    - Thêm viền đệm 18px (`cv2.copyMakeBorder`) để bộ phát hiện chữ CRAFT của EasyOCR
      không bị cắt mất ký tự sát mép biển số.
    """
    if plate_bgr is None or plate_bgr.size == 0:
        return plate_bgr

    h, w = plate_bgr.shape[:2]
    target_h = 160 if (w / max(1.0, float(h))) < 2.15 else 110
    if h < target_h:
        scale = target_h / max(h, 1)
        plate_bgr = cv2.resize(plate_bgr, (int(w * scale), target_h), interpolation=cv2.INTER_CUBIC)
    elif h > 220:
        # Hạ độ phân giải ảnh cắt quá lớn để CRAFT chạy nhanh trên CPU
        scale = 220.0 / float(h)
        plate_bgr = cv2.resize(plate_bgr, (max(1, int(w * scale)), 220), interpolation=cv2.INTER_AREA)

    gray = cv2.cvtColor(plate_bgr, cv2.COLOR_BGR2GRAY)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(gray)
    out_bgr = cv2.cvtColor(enhanced, cv2.COLOR_GRAY2BGR)

    if add_border:
        out_bgr = cv2.copyMakeBorder(
            out_bgr, 18, 18, 22, 22, cv2.BORDER_CONSTANT, value=(235, 235, 235)
        )
    return out_bgr


def split_plate_lines(plate_bgr: np.ndarray, force_two_lines: Optional[bool] = None) -> List[np.ndarray]:
    """
    Phân tách ảnh biển số Việt Nam thành danh sách các dòng chữ để đọc OCR chính xác hơn:
    - Nếu mô hình YOLO11s 2 lớp đã xác định rõ `plate_1line` (False) hoặc `plate_2line` (True)
      thì ưu tiên dùng nhãn của AI.
    - Ngược lại tự suy luận theo tỷ lệ khung hình W/H (ngưỡng 2.15 cho biển vuông 2 dòng).
    """
    h, w = plate_bgr.shape[:2]
    if h == 0 or w == 0:
        return [plate_bgr]

    if force_two_lines is None:
        is_two_lines = (w / float(h)) < 2.15
    else:
        is_two_lines = force_two_lines

    if not is_two_lines:
        return [plate_bgr]

    top_end = int(h * 0.54)
    bot_start = int(h * 0.44)
    top_line = plate_bgr[0:top_end, :]
    bottom_line = plate_bgr[bot_start:h, :]
    return [top_line, bottom_line]


def detect_plate_bbox_opencv_fallback(image_bgr: np.ndarray) -> Optional[Tuple[int, int, int, int]]:
    """
    Bộ phát hiện vùng nghi là biển số bằng OpenCV (Canny + Contour hình chữ nhật).
    Chỉ được gọi làm phương án dự phòng khi người dùng chưa huấn luyện file weights/lpr_best.pt.
    """
    h_img, w_img = image_bgr.shape[:2]
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    blur = cv2.bilateralFilter(gray, 11, 17, 17)
    edges = cv2.Canny(blur, 30, 180)

    contours, _ = cv2.findContours(edges, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
    contours = sorted(contours, key=cv2.contourArea, reverse=True)[:30]

    best_bbox: Optional[Tuple[int, int, int, int]] = None
    best_score = 0.0

    for cnt in contours:
        x, y, w, h = cv2.boundingRect(cnt)
        if w < 50 or h < 20:
            continue
        aspect = w / float(h)
        area_ratio = (w * h) / float(w_img * h_img)
        # Biển số VN có tỷ lệ W/H nằm trong [1.1, 5.2] và chiếm từ 0.3% đến 35% khung hình
        if 1.1 <= aspect <= 5.2 and 0.003 <= area_ratio <= 0.35:
            peri = cv2.arcLength(cnt, True)
            approx = cv2.approxPolyDP(cnt, 0.03 * peri, True)
            rect_bonus = 1.5 if len(approx) == 4 else 1.0
            score = area_ratio * rect_bonus
            if score > best_score:
                best_score = score
                best_bbox = (x, y, x + w, y + h)

    return best_bbox
