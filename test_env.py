import torch
import cv2
import numpy as np
from ultralytics import YOLO

def verify_setup():
    print("\n=== KIỂM TRA MÔI TRƯỜNG AI ===")
    print(f"PyTorch Version: {torch.__version__}")
    print(f"CUDA Available (GPU): {torch.cuda.is_available()}")
    if torch.cuda.is_available():
        print(f"Device Name: {torch.cuda.get_device_name(0)}")
    
    print("\nĐang khởi tạo thử mô hình YOLOv11...")
    model = YOLO("yolo11n.pt")
    print("\nSUCCESS: YOLOv11 và môi trường AI đã hoàn tất 100%!")

if __name__ == "__main__":
    verify_setup()