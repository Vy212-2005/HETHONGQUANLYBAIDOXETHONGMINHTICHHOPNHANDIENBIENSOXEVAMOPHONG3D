import os
import re
import glob
import cv2
import numpy as np
import easyocr
from ultralytics import YOLO


class VietnamALPR:
    def __init__(self, model_path="models/best.pt"):
        print("Đang nạp mô hình YOLOv11 và EasyOCR...")
        self.detector = YOLO(model_path)
        self.reader = easyocr.Reader(['en'], gpu=False)
        self.allowlist = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-.'

    def _deskew_plate(self, gray_img):
        """Tự động căn phẳng góc nghiêng nhẹ (±12 độ) bằng HoughLinesP"""
        edges = cv2.Canny(gray_img, 50, 150, apertureSize=3)
        lines = cv2.HoughLinesP(
            edges, 1, np.pi / 180, threshold=45,
            minLineLength=gray_img.shape[1] * 0.45, maxLineGap=10
        )
        if lines is None:
            return gray_img

        angles = []
        for x1, y1, x2, y2 in lines.reshape(-1, 4):
            if x2 - x1 != 0:
                angle = np.degrees(np.arctan2(y2 - y1, x2 - x1))
                if -12 <= angle <= 12:
                    angles.append(angle)

        if not angles:
            return gray_img

        median_angle = float(np.median(angles))
        if abs(median_angle) < 1.0:
            return gray_img

        h, w = gray_img.shape
        center = (w // 2, h // 2)
        M = cv2.getRotationMatrix2D(center, median_angle, 1.0)
        return cv2.warpAffine(
            gray_img, M, (w, h),
            flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE
        )

    def preprocess_plate(self, plate_img, use_deskew=True):
        """Ngày 5: Grayscale -> Resize -> Bilateral Filter -> Deskew -> Padding -> CLAHE"""
        gray = cv2.cvtColor(plate_img, cv2.COLOR_BGR2GRAY)
        h, w = gray.shape

        scale_w = 240 / w if w < 240 else 1.0
        scale_h = 85 / h if h < 85 else 1.0
        scale = max(scale_w, scale_h)
        if scale > 1.0:
            gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)

        denoised = cv2.bilateralFilter(gray, d=5, sigmaColor=50, sigmaSpace=50)
        processed = self._deskew_plate(denoised) if use_deskew else denoised

        padded = cv2.copyMakeBorder(processed, 10, 10, 10, 10, cv2.BORDER_REPLICATE)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        return clahe.apply(padded)

    def _normalize_candidate(self, text):
        if len(text) < 7 or len(text) > 9:
            return ""

        char_to_num = {
            'O': '0', 'Q': '0', 'D': '0', 'U': '0', 'V': '0',
            'I': '1', 'L': '1',
            'Z': '2',
            'A': '4',
            'S': '5',
            'G': '6', 'E': '6', 'F': '6',
            'T': '7',
            'B': '8'
        }
        num_to_char = {
            '0': 'D', '1': 'I', '2': 'Z', '4': 'A',
            '5': 'S', '6': 'G', '7': 'T', '8': 'B'
        }

        chars = list(text)
        # 2 ký tự đầu (mã tỉnh) luôn là SỐ
        for i in range(2):
            chars[i] = char_to_num.get(chars[i], chars[i])
        # Ký tự thứ 3 (seri) luôn là CHỮ
        chars[2] = num_to_char.get(chars[2], chars[2])
        # 4 hoặc 5 ký tự cuối luôn là SỐ
        for i in range(len(chars) - 4, len(chars)):
            chars[i] = char_to_num.get(chars[i], chars[i])

        normalized = "".join(chars)
        vn_plate_pattern = r'^[0-9]{2}[A-Z][A-Z0-9]?[0-9]{4,5}$'
        return normalized if re.match(vn_plate_pattern, normalized) else ""

    def format_vn_plate(self, raw_texts):
        """Ngày 6: Chuẩn hóa, khử nhiễu ốc vít/gạch ngang & lọc Regex biển số VN"""
        combined = "".join(raw_texts).upper()
        cleaned = re.sub(r'[^A-Z0-9]', '', combined)

        direct = self._normalize_candidate(cleaned)
        if direct:
            return direct

        if len(cleaned) in (9, 10):
            variants = [
                cleaned[1:],
                cleaned[:-1],
                cleaned[1:-1],
                cleaned[:3] + cleaned[4:],
            ]
            for v in variants:
                res = self._normalize_candidate(v)
                if res:
                    return res
        return ""

    def _run_ocr_pass(self, processed_crop, is_single_line):
        ocr_results = self.reader.readtext(processed_crop, allowlist=self.allowlist)
        if not ocr_results:
            return ""
        if is_single_line:
            ocr_results.sort(key=lambda item: item[0][0][0])
        else:
            mid_y = np.median([item[0][0][1] for item in ocr_results])
            ocr_results.sort(key=lambda item: (0 if item[0][0][1] <= mid_y else 1, item[0][0][0]))

        texts = [res[1] for res in ocr_results]
        return self.format_vn_plate(texts)

    def _detect_from_array(self, img, conf_threshold=0.4):
        results = self.detector(img, conf=conf_threshold, verbose=False)
        plates_detected = []
        h, w, _ = img.shape

        for r in results:
            for box in r.boxes:
                x1, y1, x2, y2 = map(int, box.xyxy[0])
                conf = float(box.conf[0])

                box_w = max(1, x2 - x1)
                box_h = max(1, y2 - y1)
                is_single_line = (box_w / box_h) > 2.2

                crop = img[max(0, y1 - 4):min(h, y2 + 4), max(0, x1 - 4):min(w, x2 + 4)]
                if crop.size == 0:
                    continue

                # Lần 1: Đọc trên ảnh đã qua đầy đủ pipeline (có Deskew)
                proc_deskew = self.preprocess_plate(crop, use_deskew=True)
                plate_number = self._run_ocr_pass(proc_deskew, is_single_line)

                # Lần 2 (Dự phòng): Nếu lần 1 trượt, đọc lại trên ảnh CLAHE không xoay góc
                if not plate_number:
                    proc_plain = self.preprocess_plate(crop, use_deskew=False)
                    plate_number = self._run_ocr_pass(proc_plain, is_single_line)

                if plate_number:
                    plates_detected.append({
                        "plate": plate_number,
                        "confidence": round(conf, 3),
                        "bbox": [x1, y1, x2, y2]
                    })

        return plates_detected

    def predict_bytes(self, image_bytes, conf_threshold=0.5):
        np_arr = np.frombuffer(image_bytes, np.uint8)
        img = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        if img is None:
            return []
        return self._detect_from_array(img, conf_threshold)

    def predict_image(self, image_path, conf_threshold=0.5):
        img = cv2.imread(image_path)
        if img is None:
            return []
        return self._detect_from_array(img, conf_threshold)