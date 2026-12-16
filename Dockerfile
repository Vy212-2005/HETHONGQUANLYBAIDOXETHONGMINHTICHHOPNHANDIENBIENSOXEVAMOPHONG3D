# ==============================================================================
# Dockerfile tối ưu cho Hugging Face Spaces (Free 16GB RAM 24/7), Railway & VPS
# Chạy trọn bộ FastAPI + WebSocket + Three.js 3D + YOLO11s + EasyOCR (CPU)
# ==============================================================================
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    LPR_USE_GPU=false \
    PORT=7860

# Cài thư viện hệ thống cần thiết cho OpenCV & Ultralytics trên Linux slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender1 \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Tạo user non-root uid=1000 và cấp quyền đầy đủ cho /app theo chuẩn Hugging Face Spaces
RUN useradd -m -u 1000 user \
    && mkdir -p /app/data/captures /app/assets/models /app/weights \
    && chown -R user:user /app
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    YOLO_CONFIG_DIR=/home/user/.config/Ultralytics

WORKDIR /app

# Cài PyTorch bản CPU siêu gọn trước (nhẹ hơn ~2.5GB so với bản CUDA)
RUN pip install --user --no-cache-dir \
    torch torchvision --index-url https://download.pytorch.org/whl/cpu

# Cài toàn bộ thư viện Web, AI LPR, Database & JWT Auth
RUN pip install --user --no-cache-dir \
    fastapi>=0.115.0 \
    "uvicorn[standard]>=0.30.0" \
    websockets>=13.0 \
    python-multipart>=0.0.12 \
    Jinja2>=3.1.0 \
    pydantic>=2.8.0 \
    pydantic-settings>=2.4.0 \
    python-dotenv>=1.0.1 \
    SQLAlchemy>=2.0.30 \
    "python-jose[cryptography]>=3.3.0" \
    opencv-python-headless>=4.10.0 \
    pillow>=10.4.0 \
    numpy>=1.26.0 \
    ultralytics>=8.3.0 \
    easyocr>=1.7.1

# Tải sẵn trọng số EasyOCR tiếng Anh ngay khi build ảnh để lần quét đầu tiên không phải chờ
RUN python -c "import easyocr; easyocr.Reader(['en'], gpu=False, verbose=False)"

# Sao chép toàn bộ mã nguồn, mô hình 3D GRAND_RIVER_CENTER.glb & trọng số YOLO11s lpr_best.pt
COPY --chown=user:user . /app

# Đảm bảo các thư mục dữ liệu có quyền ghi
RUN mkdir -p /app/data/captures /app/assets/models /app/weights

EXPOSE 7860

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860} --proxy-headers --forwarded-allow-ips '*'"]
