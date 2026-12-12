"""
app/services/model3d_service.py
------------------------------------------------------------------------------
Dịch vụ tự động dò tìm, xác thực và phục vụ file mô hình 3D `GRAND_RIVER_CENTER`.
Hỗ trợ đa định dạng 3D phổ biến: .glb, .gltf, .fbx, .obj (+ .mtl), .stl.
"""

from pathlib import Path
from typing import Dict, Any, Optional

from app.config import BASE_DIR, settings

SUPPORTED_3D_EXTENSIONS = [".glb", ".gltf", ".fbx", ".obj", ".stl"]


def discover_grand_river_model() -> Dict[str, Any]:
    """
    Quét tự động file GRAND_RIVER_CENTER trong:
        1. c:/SmartParking/assets/models/
        2. Thư mục gốc c:/SmartParking/ (nếu người dùng đặt trực tiếp ở gốc)
    """
    models_dir = Path(settings.MODEL_3D_DIR)
    models_dir.mkdir(parents=True, exist_ok=True)
    target_stem = settings.MODEL_3D_BASENAME.lower()

    search_dirs = [models_dir, BASE_DIR]
    found_path: Optional[Path] = None
    in_models_dir = True

    # Ưu tiên khớp đúng tên GRAND_RIVER_CENTER theo thứ tự định dạng tốt nhất
    for directory in search_dirs:
        for ext in SUPPORTED_3D_EXTENSIONS:
            for candidate in directory.glob(f"*{ext}"):
                if candidate.stem.lower() == target_stem or target_stem in candidate.stem.lower():
                    found_path = candidate
                    in_models_dir = (directory.resolve() == models_dir.resolve())
                    break
            if found_path:
                break
        if found_path:
            break

    # Nếu chưa khớp tên chính xác nhưng có bất kỳ file 3D nào trong assets/models/, lấy file đầu tiên
    if not found_path:
        for ext in SUPPORTED_3D_EXTENSIONS:
            candidates = list(models_dir.glob(f"*{ext}"))
            if candidates:
                found_path = candidates[0]
                in_models_dir = True
                break

    if not found_path:
        return {
            "found": False,
            "expected_name": settings.MODEL_3D_BASENAME,
            "models_directory": str(models_dir),
            "supported_formats": SUPPORTED_3D_EXTENSIONS,
            "message": (
                f"Chưa thấy file {settings.MODEL_3D_BASENAME}.* trong {models_dir}. "
                "Đang hiển thị mô hình 3D Grand River Center dự phòng. "
                "Hãy copy file vào assets/models/ hoặc tải lên trực tiếp trên giao diện."
            ),
        }

    ext = found_path.suffix.lower().lstrip(".")
    url = f"/models/{found_path.name}" if in_models_dir else f"/root-model/{found_path.name}"

    mtl_url = None
    if ext == "obj":
        mtl_path = found_path.with_suffix(".mtl")
        if mtl_path.exists():
            mtl_url = f"/models/{mtl_path.name}" if in_models_dir else f"/root-model/{mtl_path.name}"

    return {
        "found": True,
        "filename": found_path.name,
        "format": ext,
        "size_mb": round(found_path.stat().st_size / (1024 * 1024), 2),
        "url": url,
        "mtl_url": mtl_url,
        "message": f"Đã nạp mô hình 3D thực tế: {found_path.name}",
    }


def save_uploaded_model(filename: str, content: bytes) -> Dict[str, Any]:
    """Lưu file mô hình 3D GRAND_RIVER_CENTER người dùng tải lên vào assets/models/."""
    safe_name = Path(filename).name
    ext = Path(safe_name).suffix.lower()
    if ext not in SUPPORTED_3D_EXTENSIONS and ext != ".mtl":
        raise ValueError(
            f"Định dạng '{ext}' chưa được hỗ trợ trực tiếp. Hãy dùng: {', '.join(SUPPORTED_3D_EXTENSIONS)}"
        )

    models_dir = Path(settings.MODEL_3D_DIR)
    models_dir.mkdir(parents=True, exist_ok=True)
    target_path = models_dir / safe_name
    target_path.write_bytes(content)
    return discover_grand_river_model()
