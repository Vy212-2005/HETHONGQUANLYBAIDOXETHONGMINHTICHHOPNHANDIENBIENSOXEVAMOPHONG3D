"""
scripts/export_grc_blend_to_glb.py
------------------------------------------------------------------------------
Chạy bằng Blender CLI (chế độ chỉ đọc — KHÔNG sửa file gốc .blend):
1. Đọc `C:\GRAND_RIVER_CENTER\GRC_OPTION_B_FINAL_CANDIDATE.blend`.
2. Trích xuất metadata thực tế: bounding box tòa nhà, tọa độ Gate A/B/C, khu sạc EV,
   danh sách các đối tượng sàn/mái theo cao độ Z để phục vụ chế độ Cutaway xem tầng P1/P2/P3.
3. Xuất file chuẩn glTF Binary `c:\SmartParking\assets\models\GRAND_RIVER_CENTER.glb`
   với `export_yup=True` (tự động đổi trục Blender Z-up -> Three.js Y-up: x=X, y=Z, z=-Y).
"""

import json
import sys
from pathlib import Path
import bpy

OUT_GLB = Path(r"c:\SmartParking\assets\models\GRAND_RIVER_CENTER.glb")
OUT_META = Path(r"c:\SmartParking\assets\models\grc_scene_metadata.json")
OUT_GLB.parent.mkdir(parents=True, exist_ok=True)

# 1. Khảo sát tọa độ các đối tượng quan trọng (Gate, EV, Parking bounds)
gates = []
ev_bays = []
parking_bounds = {"min_x": 1e9, "max_x": -1e9, "min_y": 1e9, "max_y": -1e9, "min_z": 1e9, "max_z": -1e9}
all_bounds = {"min_x": 1e9, "max_x": -1e9, "min_y": 1e9, "max_y": -1e9, "min_z": 1e9, "max_z": -1e9}

for obj in bpy.data.objects:
    if obj.type != "MESH":
        continue
    name = obj.name
    loc = obj.matrix_world.translation
    # Tính bounding box thực trong không gian thế giới
    from mathutils import Vector
    corners = [obj.matrix_world @ Vector(b) for b in obj.bound_box]
    xs = [c.x for c in corners]
    ys = [c.y for c in corners]
    zs = [c.z for c in corners]
    cx, cy, cz = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (min(zs) + max(zs)) / 2

    all_bounds["min_x"] = min(all_bounds["min_x"], min(xs))
    all_bounds["max_x"] = max(all_bounds["max_x"], max(xs))
    all_bounds["min_y"] = min(all_bounds["min_y"], min(ys))
    all_bounds["max_y"] = max(all_bounds["max_y"], max(ys))
    all_bounds["min_z"] = min(all_bounds["min_z"], min(zs))
    all_bounds["max_z"] = max(all_bounds["max_z"], max(zs))

    low = name.lower()
    if "gate" in low and ("barrier" in low or "booth" in low or "canopy" in low or "arm" in low or "gate_a" in low or "gate_b" in low or "gate_c" in low):
        gates.append({
            "name": name,
            "blender": [round(cx, 2), round(cy, 2), round(cz, 2)],
            "threejs": [round(cx, 2), round(cz, 2), round(-cy, 2)],
        })
    if "ev" in low and ("bay" in low or "slot" in low or "pad" in low or "stall" in low or "charger" in low):
        ev_bays.append({
            "name": name,
            "blender": [round(cx, 2), round(cy, 2), round(max(zs), 2)],
            "threejs": [round(cx, 2), round(max(zs), 2), round(-cy, 2)],
            "size": [round(max(xs) - min(xs), 2), round(max(ys) - min(ys), 2)],
        })
    if name.startswith("Bay_"):
        parking_bounds["min_x"] = min(parking_bounds["min_x"], min(xs))
        parking_bounds["max_x"] = max(parking_bounds["max_x"], max(xs))
        parking_bounds["min_y"] = min(parking_bounds["min_y"], min(ys))
        parking_bounds["max_y"] = max(parking_bounds["max_y"], max(ys))
        parking_bounds["min_z"] = min(parking_bounds["min_z"], min(zs))
        parking_bounds["max_z"] = max(parking_bounds["max_z"], max(zs))

meta = {
    "source_blend": bpy.data.filepath,
    "object_count": len(bpy.data.objects),
    "mesh_count": sum(1 for o in bpy.data.objects if o.type == "MESH"),
    "all_bounds_blender": {k: round(v, 2) for k, v in all_bounds.items()},
    "parking_bounds_blender": {k: round(v, 2) for k, v in parking_bounds.items()},
    "gates_sample": gates[:30],
    "ev_objects_sample": ev_bays[:30],
}
OUT_META.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"[INFO] Đã xuất metadata scene tại: {OUT_META}")

# 2. Xuất glTF Binary (.glb) CHỈ lấy các đối tượng đang hiển thị (use_visible=True)
# -> Loại bỏ hoàn toàn các lớp tham chiếu bị ẩn như 2D_*, Survey_*, Proto_* gây chồng mặt (Z-fighting)!
visible_meshes = [o for o in bpy.context.view_layer.objects if o.visible_get() and o.type == "MESH"]
print(f"[INFO] Tổng đối tượng hiển thị thực tế: {len(visible_meshes)} / {len(bpy.data.objects)}")
print(f"[INFO] Đang xuất {OUT_GLB} (use_visible=True) ...")
bpy.ops.export_scene.gltf(
    filepath=str(OUT_GLB),
    export_format="GLB",
    use_visible=True,
    export_yup=True,
    export_apply=True,
    export_materials="EXPORT",
    export_cameras=False,
    export_lights=False,
    export_draco_mesh_compression_enable=False,
)
print(f"[OK] Xuất thành công {OUT_GLB} ({OUT_GLB.stat().st_size / (1024*1024):.2f} MB)")
