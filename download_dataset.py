import os
import shutil
import zipfile
import urllib.request

DATASETS = {
    "vn_plate_official": {
        "desc": "Vietnamese License Plate Dataset (Roboflow Official Universe)",
        "zip_local": "roboflow_official.zip",
        "url": None,  # Tải file ZIP định dạng YOLOv8/v11 từ Roboflow Universe
    },
    "vn_plate_biiii": {
        "desc": "Vietnamese License Plates Open Dataset by Biiii (1,700+ ảnh)",
        "zip_local": "roboflow_biiii.zip",
        "url": None,  # Tải file ZIP định dạng YOLOv8/v11 từ Roboflow Universe
    },
    "vn_plate_trungdinh": {
        "desc": "License-Plate-Recognition Academic Benchmark (trungdinh22)",
        "zip_local": "trungdinh22_lp.zip",
        "url": "https://github.com/trungdinh22/License-Plate-Recognition/releases/download/v2.0/vietnam_license_plate_yolov8.zip",
    },
}


def prepare_all_datasets():
    subdirs = [
        "train/images", "train/labels",
        "val/images", "val/labels",
        "test/images", "test/labels",
    ]

    for folder_name, info in DATASETS.items():
        base_dir = os.path.join("datasets", folder_name)
        for sub in subdirs:
            os.makedirs(os.path.join(base_dir, sub), exist_ok=True)

        print(f"\n=== {info['desc']} ===")
        zip_file = info["zip_local"]

        # Tự động tải nếu có URL trực tiếp (bộ trungdinh22)
        if info["url"] and not os.listdir(os.path.join(base_dir, "train/images")):
            try:
                print(f"Đang tải tự động từ GitHub -> {zip_file}...")
                req = urllib.request.Request(info["url"], headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req) as resp, open(zip_file, "wb") as out:
                    out.write(resp.read())
            except Exception as e:
                print(f"Không thể tải tự động ({e}).")

        # Nếu có sẵn file ZIP trong thư mục gốc thì tự động giải nén vào đúng folder
        if os.path.exists(zip_file):
            print(f"Đang giải nén '{zip_file}' vào '{base_dir}'...")
            with zipfile.ZipFile(zip_file, "r") as zf:
                zf.extractall(base_dir)
            # Đổi tên thư mục 'valid' của Roboflow thành 'val' nếu cần
            valid_dir = os.path.join(base_dir, "valid")
            val_dir = os.path.join(base_dir, "val")
            if os.path.exists(valid_dir) and not os.listdir(os.path.join(val_dir, "images")):
                shutil.rmtree(val_dir)
                os.rename(valid_dir, val_dir)
            os.remove(zip_file)
            print(f"Hoàn tất nạp dữ liệu vào '{base_dir}'.")
        else:
            print(f"Đã tạo khung thư mục '{base_dir}'. Đặt file '{zip_file}' vào thư mục gốc và chạy lại để giải nén.")


if __name__ == "__main__":
    prepare_all_datasets()