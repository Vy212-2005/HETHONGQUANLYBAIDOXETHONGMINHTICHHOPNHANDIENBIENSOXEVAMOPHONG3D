"""
app/ai/lpr_engine.py
------------------------------------------------------------------------------
PIPELINE AI NHẬN DIỆN BIỂN SỐ XE VIỆT NAM (END-TO-END ALPR):

LUỒNG DỮ LIỆU TRONG MODULE NÀY:
    [Input: bytes ảnh JPEG/PNG]
        │
        ▼ (1) Giải mã OpenCV BGR
    [Detection Stage: Ultralytics YOLOv8/YOLO11 (weights/lpr_best.pt) hoặc OpenCV Fallback]
        │  --> bbox = [x1, y1, x2, y2], det_conf
        ▼ (2) Cắt vùng biển số + Tiền xử lý (CLAHE, khử nhiễu, tách 1 dòng / 2 dòng)
    [OCR Stage: EasyOCR đọc từng dòng ký tự]
        │  --> raw_ocr_text, ocr_conf
        ▼ (3) Hậu xử lý & Chuẩn hóa theo cú pháp biển số Việt Nam (VN Regex + Sửa lỗi O↔0, I↔1...)
    [Output: LPRResultSchema + Ảnh đã vẽ khung kết quả lưu tại data/captures/]
"""

from __future__ import annotations

import logging
import re
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional, Tuple

import cv2
import numpy as np

from app.ai.preprocessor import (
    detect_plate_bbox_opencv_fallback,
    enhance_plate_crop,
    split_plate_lines,
)
from app.ai.vehicle_vision import (
    classify_vehicle_attributes,
    detect_coco_vehicles_and_persons,
    extract_driver_face_snapshot,
)
from app.config import settings
from app.schemas.parking import LPRResultSchema

logger = logging.getLogger("smart_parking.lpr")

# Bảng ánh xạ sửa ký tự OCR hay bị nhầm theo vị trí trên biển số Việt Nam
LETTER_TO_DIGIT = {"O": "0", "Q": "0", "D": "0", "I": "1", "L": "1", "Z": "2", "S": "5", "B": "8", "G": "6"}
DIGIT_TO_LETTER = {"0": "D", "1": "I", "2": "Z", "4": "A", "5": "S", "6": "G", "8": "B"}

# Biểu thức chính quy cho biển số Việt Nam (Ô tô: 30A-123.45 / 51F-1234; Xe máy: 29B1-123.45)
VN_CAR_PATTERN = re.compile(r"^(\d{2})([A-Z]{1,2})(\d{4,5})$")
VN_MOTO_PATTERN = re.compile(r"^(\d{2})([A-Z][0-9A-Z])(\d{4,5})$")


def sort_ocr_detections_reading_order(detections: list) -> list:
    """
    Sắp xếp các khung chữ EasyOCR theo đúng thứ tự đọc tự nhiên (trên xuống dưới, trái sang phải).
    Khắc phục lỗi G4.2: biển 2 dòng bị đảo ngược dòng dưới lên trước dòng trên khi chỉ sort theo X.
    """
    if len(detections) <= 1:
        return detections
    enriched = []
    heights = []
    for det in detections:
        pts = det[0]
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        cx = (min(xs) + max(xs)) / 2.0
        cy = (min(ys) + max(ys)) / 2.0
        h = max(1.0, max(ys) - min(ys))
        heights.append(h)
        enriched.append((cy, cx, h, det))

    # Gom cụm theo dòng dựa trên nửa chiều cao trung vị của ký tự
    row_tol = float(np.median(heights)) * 0.6
    enriched.sort(key=lambda item: item[0])
    rows: list = []
    for item in enriched:
        if not rows or abs(item[0] - rows[-1][0][0]) > row_tol:
            rows.append([item])
        else:
            rows[-1].append(item)

    ordered = []
    for row in rows:
        row.sort(key=lambda item: item[1])  # Trong cùng 1 dòng: sắp từ trái sang phải
        ordered.extend(item[3] for item in row)
    return ordered


def normalize_vn_plate(raw_text: str) -> Tuple[str, bool]:
    """
    Chuẩn hóa chuỗi OCR thô thành định dạng biển số Việt Nam chuẩn.
    Ví dụ:
        "30A 12345"  -> ("30A-123.45", True)
        "5IG-88888"  -> ("51G-888.88", True)
        "29B1 67890" -> ("29B1-678.90", True)
    """
    cleaned = re.sub(r"[^A-Z0-9]", "", raw_text.upper())
    if len(cleaned) < 7 or len(cleaned) > 10:
        return cleaned, False

    chars = list(cleaned)

    # 2 ký tự đầu (mã tỉnh 11..99) bắt buộc là SỐ
    for idx in (0, 1):
        chars[idx] = LETTER_TO_DIGIT.get(chars[idx], chars[idx])

    # Ký tự thứ 3 (sê-ri) bắt buộc là CHỮ CÁI
    chars[2] = DIGIT_TO_LETTER.get(chars[2], chars[2])

    # 4 hoặc 5 ký tự cuối bắt buộc là SỐ
    # Nếu tổng độ dài là 8 -> thường là ô tô (2 số + 1 chữ + 5 số) hoặc xe máy 4 số (2 số + 2 ký tự + 4 số)
    # Nếu tổng độ dài là 9 -> thường là xe máy 5 số (2 số + 1 chữ + 1 số/chữ + 5 số)
    if len(chars) >= 8:
        tail_len = 5 if (len(chars) in (8, 9) and chars[3].isdigit() and len(chars) == 8) else (5 if len(chars) == 9 else 4)
        for idx in range(len(chars) - tail_len, len(chars)):
            chars[idx] = LETTER_TO_DIGIT.get(chars[idx], chars[idx])

    fixed = "".join(chars)

    # Khớp mẫu Ô tô (VD: 30A12345 -> 30A-123.45)
    m_car = VN_CAR_PATTERN.match(fixed)
    if m_car:
        province, series, digits = m_car.groups()
        formatted_digits = f"{digits[:3]}.{digits[3:]}" if len(digits) == 5 else digits
        return f"{province}{series}-{formatted_digits}", True

    # Khớp mẫu Xe máy (VD: 29B112345 -> 29B1-123.45)
    m_moto = VN_MOTO_PATTERN.match(fixed)
    if m_moto:
        province, series, digits = m_moto.groups()
        formatted_digits = f"{digits[:3]}.{digits[3:]}" if len(digits) == 5 else digits
        return f"{province}{series}-{formatted_digits}", True

    return fixed, False


def detect_vehicle_color(
    image_bgr: np.ndarray, bbox: Optional[Tuple[int, int, int, int]]
) -> Tuple[str, str]:
    """
    Trích xuất màu sơn thân xe chủ đạo (HSV) từ vùng thân xe bao quanh biển số
    để đồng bộ màu sơn xe 3D khớp với ảnh camera thực tế.
    """
    h, w = image_bgr.shape[:2]
    if bbox is not None:
        x1, y1, x2, y2 = bbox
        bw, bh = max(1, x2 - x1), max(1, y2 - y1)
        # Lấy mẫu dải thân xe nằm phía trên & hai bên biển số
        sx1, sx2 = max(0, x1 - bw), min(w, x2 + bw)
        sy1, sy2 = max(0, y1 - int(bh * 1.8)), min(h, y2 + int(bh * 0.6))
        roi = image_bgr[sy1:sy2, sx1:sx2]
        if roi.size == 0:
            roi = image_bgr
    else:
        roi = image_bgr

    small = cv2.resize(roi, (48, 48), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV).reshape(-1, 3)

    # Phân loại nhanh sang bảng màu sơn xe phổ biến (tối ưu độ tương phản đẹp trên 3D)
    s_med = float(np.median(hsv[:, 1]))
    v_med = float(np.median(hsv[:, 2]))
    if s_med < 38:
        if v_med > 185:
            return "#f1efe7", "Trắng"
        if v_med < 68:
            return "#334155", "Đen"
        return "#94a3b8", "Bạc / Xám"

    # Lấy màu có độ bão hòa cao nhất (tránh nền đường xám)
    sat_mask = hsv[:, 1] >= 45
    h_vals = hsv[sat_mask, 0] if np.any(sat_mask) else hsv[:, 0]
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


class LPREngine:
    """
    Bộ máy AI nhận diện biển số thiết kế theo mẫu Lazy Initialization:
    Chỉ tải mô hình YOLO & EasyOCR vào RAM/VRAM khi có ảnh thực sự cần nhận diện.
    """

    def __init__(self) -> None:
        self._yolo_model = None
        self._ocr_reader = None
        self._yolo_loaded = False
        self._ocr_loaded = False
        self._yolo_available = False
        self._yolo_lock = threading.Lock()
        self._ocr_lock = threading.Lock()

    def _ensure_yolo(self) -> None:
        if self._yolo_loaded:
            return
        with self._yolo_lock:
            if self._yolo_loaded:
                return
            weights_path = Path(settings.LPR_YOLO_WEIGHTS)
            if not weights_path.exists():
                logger.info(
                    "Chưa có trọng số YOLO riêng tại %s -> dùng chế độ OpenCV Contour Fallback.",
                    weights_path,
                )
                self._yolo_loaded = True
                return
            try:
                import torch
                from ultralytics import YOLO
                use_cuda = bool(settings.LPR_USE_GPU and torch.cuda.is_available())
                if not use_cuda:
                    # Tránh xung đột luồng OpenMP trên container 2-vCPU (Hugging Face Spaces)
                    try:
                        torch.set_num_threads(min(4, max(1, torch.get_num_threads())))
                    except Exception:
                        pass
                self._yolo_model = YOLO(str(weights_path))
                # Tối ưu G4.2: Hợp nhất Conv2d+BatchNorm (fuse) và làm nóng mô hình 1 lần khi nạp
                self._yolo_model.fuse()
                dummy_sz = 512 if use_cuda else 416
                dummy = np.zeros((dummy_sz, dummy_sz, 3), dtype=np.uint8)
                self._yolo_model.predict(source=dummy, imgsz=dummy_sz, device=0 if use_cuda else "cpu", verbose=False)
                self._yolo_available = True
                logger.info("Đã nạp & làm nóng mô hình YOLO11s LPR: %s (cuda=%s)", weights_path, use_cuda)
            except Exception as exc:
                logger.warning("Không thể nạp YOLO (%s) -> chuyển sang OpenCV Fallback.", exc)
            finally:
                self._yolo_loaded = True

    def warmup(self) -> None:
        """Tải sẵn toàn bộ mô hình AI (YOLO11s + EasyOCR + YOLO11n COCO) ở nền khi khởi động."""
        self._ensure_yolo()
        self._ensure_ocr()
        try:
            from app.ai.vehicle_vision import _coco_holder
            _coco_holder.get_model()
        except Exception:
            pass

    def _ensure_ocr(self) -> None:
        if self._ocr_loaded:
            return
        with self._ocr_lock:
            if self._ocr_loaded:
                return
            try:
                import easyocr
                import torch
                use_gpu = bool(settings.LPR_USE_GPU and torch.cuda.is_available())
                if not use_gpu:
                    # Khắc phục lỗi Hugging Face ZeroGPU: EasyOCR hardcode pin_memory=True trong DataLoader
                    # khiến PyTorch gọi data.pin_memory() và văng "RuntimeError: No CUDA GPUs are available"
                    _orig_dl = torch.utils.data.DataLoader
                    if not getattr(_orig_dl, "_cpu_safe_patched", False):
                        class _CpuSafeDataLoader(_orig_dl):
                            _cpu_safe_patched = True

                            def __init__(self, *args, **kwargs):
                                kwargs["pin_memory"] = False
                                super().__init__(*args, **kwargs)

                        torch.utils.data.DataLoader = _CpuSafeDataLoader
                        try:
                            import easyocr.recognition as _easyocr_rec
                            _easyocr_rec.torch.utils.data.DataLoader = _CpuSafeDataLoader
                        except Exception:
                            pass
                self._ocr_reader = easyocr.Reader(["en"], gpu=use_gpu, verbose=False)
                logger.info("Đã khởi tạo EasyOCR (gpu=%s).", use_gpu)
            except Exception as exc:
                logger.warning("Không thể khởi tạo EasyOCR (%s).", exc)
                self._ocr_reader = None
            finally:
                self._ocr_loaded = True

    def get_status(self) -> dict:
        """Trả về thông tin trạng thái mô hình AI đang gắn trong hệ thống (cho Dashboard)."""
        weights_path = Path(settings.LPR_YOLO_WEIGHTS)
        cuda_ok = False
        gpu_name = "CPU"
        try:
            import torch
            cuda_ok = bool(settings.LPR_USE_GPU and torch.cuda.is_available())
            if cuda_ok:
                gpu_name = torch.cuda.get_device_name(0)
        except Exception:
            pass
        return {
            "weights_found": weights_path.exists(),
            "weights_file": weights_path.name,
            "weights_size_mb": round(weights_path.stat().st_size / (1024 * 1024), 2) if weights_path.exists() else 0.0,
            "engine_name": "YOLO11s+EasyOCR" if weights_path.exists() else "OpenCV+EasyOCR (Fallback)",
            "device": gpu_name if cuda_ok else "CPU",
            "cuda_enabled": cuda_ok,
            "classes": ["plate_1line", "plate_2line"],
            "confidence_threshold": settings.LPR_CONFIDENCE_THRESHOLD,
        }

    def _detect_plate(self, image_bgr: np.ndarray) -> Tuple[Optional[Tuple[int, int, int, int]], float, str, str]:
        """Bước 1: Phát hiện vùng chứa biển số & phân loại 1 dòng / 2 dòng bằng YOLO11s (Tối ưu FP16 GPU)."""
        self._ensure_yolo()
        if self._yolo_available and self._yolo_model is not None:
            import torch
            use_cuda = bool(settings.LPR_USE_GPU and torch.cuda.is_available())
            results = self._yolo_model.predict(
                source=image_bgr,
                conf=settings.LPR_CONFIDENCE_THRESHOLD,
                imgsz=512 if use_cuda else 416,
                device=0 if use_cuda else "cpu",
                verbose=False,
            )
            best_box = None
            best_conf = 0.0
            best_layout = "unknown"
            for res in results:
                if res.boxes is None:
                    continue
                names = res.names or {}
                for box in res.boxes:
                    conf = float(box.conf[0])
                    if conf > best_conf:
                        x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
                        cls_id = int(box.cls[0])
                        best_conf = conf
                        best_box = (x1, y1, x2, y2)
                        best_layout = str(names.get(cls_id, "plate_1line" if cls_id == 0 else "plate_2line"))
            if best_box is not None:
                return best_box, best_conf, "YOLO11s+EasyOCR", best_layout

        fallback_box = detect_plate_bbox_opencv_fallback(image_bgr)
        if fallback_box is not None:
            x1, y1, x2, y2 = fallback_box
            layout = "plate_1line" if (x2 - x1) / max(1, y2 - y1) >= 2.0 else "plate_2line"
            return fallback_box, 0.72, "OpenCV+EasyOCR", layout

        h, w = image_bgr.shape[:2]
        layout = "plate_1line" if w / max(1, h) >= 2.0 else "plate_2line"
        return (0, 0, w, h), 0.60, "FullFrame+EasyOCR", layout

    def _read_text_from_crop(self, plate_bgr: np.ndarray, plate_layout: str = "unknown") -> Tuple[str, float]:
        """
        Bước 2 & 3 (Tối ưu G4.2):
        - Thêm biên đệm 18px + CLAHE để CRAFT phát hiện đủ ký tự sát mép.
        - Sắp xếp 2D theo dòng (trên->dưới, trái->phải) chống đảo ngược biển 2 dòng.
        - Thử chế độ đọc nguyên khung đã đệm biên trước; nếu chưa khớp chuẩn VN hoặc là biển 2 dòng,
          đối chiếu thêm với chế độ tách 2 dòng và chọn kết quả có độ khớp/tin cậy cao hơn.
        """
        self._ensure_ocr()
        if self._ocr_reader is None:
            return "", 0.0

        allowlist = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-."
        h, w = plate_bgr.shape[:2]
        is_two_line = (plate_layout == "plate_2line") or (plate_layout == "unknown" and (w / max(1.0, float(h))) < 2.15)
        try:
            import torch
            use_cuda = bool(settings.LPR_USE_GPU and torch.cuda.is_available())
        except Exception:
            use_cuda = False

        def _ocr_single(img_bgr: np.ndarray) -> Tuple[str, float]:
            if use_cuda:
                dets = self._ocr_reader.readtext(img_bgr, allowlist=allowlist, detail=1, mag_ratio=1.5)
            else:
                # Tối ưu tốc độ gấp 4-5 lần trên CPU (Hugging Face Spaces) mà vẫn giữ nguyên độ chính xác
                dets = self._ocr_reader.readtext(
                    img_bgr,
                    allowlist=allowlist,
                    detail=1,
                    mag_ratio=1.0,
                    canvas_size=640,
                    beamWidth=3,
                )
            dets = sort_ocr_detections_reading_order(dets)
            txts, cfs = [], []
            for _, text, conf in dets:
                if text.strip():
                    txts.append(text.strip())
                    cfs.append(float(conf))
            if not txts:
                return "", 0.0
            return " ".join(txts), sum(cfs) / len(cfs)

        # Phương án 1: Đọc toàn ảnh đã tăng nét + đệm viền + sắp xếp 2D chuẩn
        enhanced_full = enhance_plate_crop(plate_bgr, add_border=True)
        full_text, full_conf = _ocr_single(enhanced_full)
        _, full_valid = normalize_vn_plate(full_text)
        # Dừng sớm nếu đã đọc khớp chuẩn biển số Việt Nam (tránh chạy thêm 2 lượt OCR trên CPU)
        if full_valid and (not is_two_line or full_conf >= 0.65):
            return full_text, full_conf

        # Phương án 2: Với biển 2 dòng (hoặc khi phương án 1 chưa chuẩn), tách dòng rồi đệm biên từng dòng
        if is_two_line or not full_valid:
            raw_lines = split_plate_lines(plate_bgr, force_two_lines=is_two_line)
            if len(raw_lines) > 1:
                line_txts, line_cfs = [], []
                for li in raw_lines:
                    t_part, c_part = _ocr_single(enhance_plate_crop(li, add_border=True))
                    if t_part:
                        line_txts.append(t_part)
                        line_cfs.append(c_part)
                split_text = " ".join(line_txts)
                split_conf = (sum(line_cfs) / len(line_cfs)) if line_cfs else 0.0
                _, split_valid = normalize_vn_plate(split_text)
                if (split_valid and not full_valid) or (split_valid == full_valid and len(split_text) > len(full_text)):
                    return split_text, split_conf

        return full_text, full_conf

    def _save_annotated_capture(
        self,
        image_bgr: np.ndarray,
        bbox: Optional[Tuple[int, int, int, int]],
        label: str,
        prefix: str = "capture",
    ) -> str:
        """Lưu ảnh bằng chứng (đã vẽ khung biển số) vào data/captures/YYYY-MM-DD/."""
        annotated = image_bgr.copy()
        if bbox is not None:
            x1, y1, x2, y2 = bbox
            cv2.rectangle(annotated, (x1, y1), (x2, y2), (34, 197, 94), 3)
            cv2.rectangle(annotated, (x1, max(0, y1 - 34)), (x1 + max(180, len(label) * 16), y1), (34, 197, 94), -1)
            cv2.putText(
                annotated,
                label or "NO_PLATE",
                (x1 + 6, max(22, y1 - 8)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.75,
                (15, 23, 42),
                2,
                cv2.LINE_AA,
            )

        day_folder = datetime.now().strftime("%Y-%m-%d")
        out_dir = Path(settings.CAPTURE_DIR) / day_folder
        out_dir.mkdir(parents=True, exist_ok=True)
        filename = f"{prefix}_{datetime.now().strftime('%H%M%S')}_{uuid.uuid4().hex[:6]}.jpg"
        out_path = out_dir / filename
        cv2.imwrite(str(out_path), annotated)
        return f"/captures/{day_folder}/{filename}"

    def recognize_bytes(self, image_bytes: bytes, prefix: str = "lpr") -> LPRResultSchema:
        """Điểm vào chính: Nhận bytes ảnh từ Camera/HTTP -> Trả kết quả LPR chuẩn hóa."""
        t0 = time.perf_counter()

        np_arr = np.frombuffer(image_bytes, dtype=np.uint8)
        image_bgr = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        if image_bgr is None:
            raise ValueError("Không thể giải mã tệp ảnh đầu vào (định dạng không hợp lệ).")

        # Bước 1: Phát hiện vùng biển số & phân loại 1 dòng / 2 dòng
        bbox, det_conf, engine_used, plate_layout = self._detect_plate(image_bgr)

        # Bước 2: Cắt vùng biển số có biên an toàn (padding 4%)
        h, w = image_bgr.shape[:2]
        x1, y1, x2, y2 = bbox
        pad_x = int((x2 - x1) * 0.04)
        pad_y = int((y2 - y1) * 0.04)
        cx1, cy1 = max(0, x1 - pad_x), max(0, y1 - pad_y)
        cx2, cy2 = min(w, x2 + pad_x), min(h, y2 + pad_y)
        plate_crop = image_bgr[cy1:cy2, cx1:cx2]

        # Bước 3: Đọc OCR theo đúng bố cục 1 dòng / 2 dòng
        raw_text, ocr_conf = self._read_text_from_crop(plate_crop, plate_layout=plate_layout)

        # Bước 4: Chuẩn hóa biển số VN
        plate_number, is_valid = normalize_vn_plate(raw_text)
        final_conf = round(float(det_conf * 0.4 + ocr_conf * 0.6), 4) if raw_text else round(float(det_conf * 0.4), 4)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        # Bước 5: Vehicle Attributes AI (Loại xe, Kiểu dáng, Hãng, Màu sơn) + Face Snapshot Matching AI
        vehicles, persons = detect_coco_vehicles_and_persons(image_bgr)
        attrs = classify_vehicle_attributes(
            image_bgr=image_bgr,
            plate_bbox=bbox,
            plate_number=plate_number or raw_text,
            plate_layout=plate_layout,
            vehicles=vehicles,
        )
        face_info = extract_driver_face_snapshot(
            image_bgr=image_bgr,
            plate_bbox=bbox,
            vehicle_bbox=attrs.get("vehicle_bbox"),
            persons=persons,
            prefix=f"face_{prefix}",
        )
        v_color_hex = attrs["color_hex"]
        v_color_name = attrs["color_name"]

        label_draw = f"{plate_number or raw_text or 'PLATE'} [{attrs['body_style']} | {v_color_name}]"
        image_url = self._save_annotated_capture(image_bgr, bbox, label_draw, prefix=prefix)

        return LPRResultSchema(
            raw_text=raw_text,
            plate_number=plate_number,
            plate_layout=plate_layout,
            confidence=final_conf,
            inference_ms=elapsed_ms,
            bbox=[int(x1), int(y1), int(x2), int(y2)],
            image_size=[int(w), int(h)],
            engine_used=engine_used,
            annotated_image_url=image_url,
            is_valid_vn_format=is_valid,
            detected_vehicle_type=attrs["vehicle_type"],
            vehicle_color=v_color_hex,
            vehicle_color_name=v_color_name,
            vehicle_body_style=attrs["body_style"],
            vehicle_brand=attrs["brand"],
            vehicle_bbox=attrs["vehicle_bbox"],
            face_image_url=face_info["face_image_url"],
            face_source=face_info["face_source"],
            face_embedding_json=face_info["face_embedding_json"],
        )


# Singleton tái sử dụng xuyên suốt ứng dụng
lpr_engine = LPREngine()
