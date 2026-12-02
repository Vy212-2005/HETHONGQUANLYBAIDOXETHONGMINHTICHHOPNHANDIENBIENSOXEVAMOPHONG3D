import os
from ultralytics import YOLO

def start_training():
    print("=== BẮT ĐẦU HUẤN LUYỆN YOLOV11 DETECTOR ===")
    
    # 1. Nạp mô hình base YOLOv11 Small
    model = YOLO("yolo11s.pt")
    
    # 2. Tiến hành Huấn luyện
    results = model.train(
        data="dataset.yaml",   # File cấu hình dữ liệu
        epochs=30,             # Số đợt huấn luyện (30 epochs cho chạy nhanh)
        imgsz=640,             # Kích thước ảnh đầu vào
        batch=8,               # Số ảnh xử lý mỗi lần
        workers=2,
        project="runs/detect",
        name="yolo11_alpr_vn",
        exist_ok=True,
        pretrained=True
    )
    
    print("\nHUẤN LUYỆN HOÀN TẤT!")
    print("File trọng số lưu tại: runs/detect/yolo11_alpr_vn/weights/best.pt")

if __name__ == "__main__":
    start_training()