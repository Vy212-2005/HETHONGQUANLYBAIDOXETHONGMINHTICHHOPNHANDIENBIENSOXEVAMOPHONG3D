# HƯỚNG DẪN ĐẶT FILE MÔ HÌNH 3D `GRAND_RIVER_CENTER`

Hệ thống mô phỏng 3D tự động quét và nạp file **`GRAND_RIVER_CENTER`** theo thứ tự ưu tiên định dạng:

1. `GRAND_RIVER_CENTER.glb` *(Khuyến nghị tốt nhất — gọn nhẹ, chứa sẵn vật liệu & texture, tải cực nhanh)*
2. `GRAND_RIVER_CENTER.gltf`
3. `GRAND_RIVER_CENTER.fbx`
4. `GRAND_RIVER_CENTER.obj` *(nếu có kèm `GRAND_RIVER_CENTER.mtl` đặt cùng thư mục này)*
5. `GRAND_RIVER_CENTER.stl`

## Cách đưa file vào hệ thống (chọn 1 trong 2 cách)

- **Cách 1 (Khuyên dùng):** Copy file `GRAND_RIVER_CENTER.*` của bạn vào đúng thư mục:
  `c:\SmartParking\assets\models\`
  Sau đó khởi động server (hoặc tải lại trang web), hệ thống sẽ tự động phát hiện và hiển thị ngay.
- **Cách 2 (Trực tiếp trên trình duyệt):** Mở giao diện web tại `http://127.0.0.1:8000`, bấm nút **"Tải lên file GRAND_RIVER_CENTER"** ở góc trên khung 3D — file sẽ tự động được lưu vào `assets/models/` và dựng ngay lên màn hình.

## Nếu file của bạn là định dạng khác (`.blend`, `.skp`, `.rvt`, `.dwg`, `.ifc`)
Mở file bằng **Blender** (miễn phí tại https://www.blender.org/) -> chọn `File -> Export -> glTF 2.0 (.glb/.gltf)` -> lưu thành `GRAND_RIVER_CENTER.glb` vào thư mục này.

## Hiệu chỉnh vị trí ô đỗ xe khớp 100% với mô hình
Trên giao diện web 3D, bật công tắc **"Hiệu chỉnh tọa độ ô 3D"** -> chọn mã ô đỗ (VD: `A-01`) -> **Click chuột trái trực tiếp lên mặt sàn bãi xe** của mô hình `GRAND_RIVER_CENTER` -> tọa độ `(pos_x, pos_y, pos_z, rot_y)` sẽ được lưu ngay vào Database!
