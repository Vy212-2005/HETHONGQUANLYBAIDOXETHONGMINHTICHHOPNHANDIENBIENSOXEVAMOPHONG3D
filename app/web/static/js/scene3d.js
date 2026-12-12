/**
 * app/web/static/js/scene3d.js
 * ============================================================================
 * ENGINE MÔ PHỎNG 3D DIGITAL TWIN CHÍNH THỨC CHO GRAND_RIVER_CENTER (Option B)
 *
 * HỆ TỌA ĐỘ 1:1 MÉT THỰC TẾ (khớp tuyệt đối với GRC_OPTION_B_FINAL_CANDIDATE.blend):
 *  - Khối bãi xe Tây (P1–P3): X ∈ [20, 180], Z ∈ [-125, -25]
 *      + Tầng P1: Y = 0.05 m (120 ô tô + 192 xe máy)
 *      + Tầng P2: Y = 4.25 m (144 ô tô)
 *      + Tầng P3: Y = 8.45 m (136 ô tô)
 *  - Khu sạc EV ngoài trời (phía Nam): X ∈ [56, 69], Y = 0.16 m, Z = -18.25 m (4 ô EV)
 *  - 3 Cổng ALPR thực tế (Gate A Nam, Gate B Tây, Gate C Đông) có Barrier thật trong file GLB!
 *  - Khối TTTM GRAND RIVER CENTER (Đông): X ∈ [224, 285], Z ∈ [-121, -29], cao 18.6 m
 */

import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OBJLoader } from "three/addons/loaders/OBJLoader.js";
import { MTLLoader } from "three/addons/loaders/MTLLoader.js";
import { FBXLoader } from "three/addons/loaders/FBXLoader.js";
import { STLLoader } from "three/addons/loaders/STLLoader.js";

const STATUS_COLORS = {
  AVAILABLE: 0x22c55e,
  OCCUPIED: 0xef4444,
  RESERVED: 0xeab308,
  MAINTENANCE: 0x64748b,
};

// Tọa độ điểm xuất phát / thoát ra của xe ứng với 3 cổng thật của Grand River Center
const GATE_WAYPOINTS = {
  "CAM-A-IN":  new THREE.Vector3(96.5, 0.08, -14.0),
  "CAM-A-OUT": new THREE.Vector3(103.5, 0.08, -14.0),
  "CAM-B-IN":  new THREE.Vector3(11.0, 0.08, -71.5),
  "CAM-B-OUT": new THREE.Vector3(11.0, 0.08, -79.0),
  "CAM-C-IN":  new THREE.Vector3(188.0, 0.08, -79.0),
  "CAM-C-OUT": new THREE.Vector3(188.0, 0.08, -71.5),
};

// Các góc nhìn Camera cài sẵn cho khuôn viên 315 x 170 m của Grand River Center
const CAMERA_PRESETS = {
  ALL:    { pos: [100, 125, 45],  target: [130, 3, -75] },
  GARAGE: { pos: [100, 95, 25],   target: [100, 3, -75] },
  P1:     { pos: [100, 82, 15],   target: [100, 0.2, -75] },
  P2:     { pos: [100, 86, 15],   target: [100, 4.3, -75] },
  P3:     { pos: [100, 88, 15],   target: [100, 8.5, -75] },
  EV:     { pos: [72, 22, 6],     target: [68, 1.0, -21] },
  MALL:   { pos: [205, 65, 35],   target: [235, 6, -75] },
};

export class ParkingScene3D {
  constructor(containerEl, options = {}) {
    this.container = containerEl;
    this.onSlotCalibrated = options.onSlotCalibrated || (() => {});
    this.onSlotHover = options.onSlotHover || (() => {});

    this.calibrateMode = false;
    this.selectedCalibrateSlotId = null;
    this.activeFloorFilter = "ALL"; // ALL | P1 | P2 | P3 | G

    this.slotMeshes = new Map();     // slot_id -> { group, pad, padMat, data }
    this.vehicleMeshes = new Map();  // slot_id -> { mesh, targetPos, targetRotY, removing }
    this.buildingGroup = null;
    this.parkingStructureMeshes = []; // Lưu (mesh, minY, maxY) để bật/tắt Cutaway xem tầng P1/P2
    this.realBarriers = {};           // Ánh xạ tên cổng -> Object3D Barrier_Arm trong GRAND_RIVER_CENTER.glb
    this.barrierTimers = {};          // key -> openUntil timestamp

    this.raycaster = new THREE.Raycaster();
    this.mouse = new THREE.Vector2();

    // Tái sử dụng Geometry để 596 ô đỗ chạy mượt 60 FPS
    this._carPadGeo = new THREE.PlaneGeometry(2.25, 4.65);
    this._motoPadGeo = new THREE.PlaneGeometry(0.84, 1.78);
    this._beaconGeo = new THREE.SphereGeometry(0.22, 8, 8);

    this._initScene();
    this._bindEvents();
    this._animate();
  }

  _initScene() {
    const w = this.container.clientWidth || 800;
    const h = this.container.clientHeight || 560;

    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0x0b1220);
    this.scene.fog = new THREE.FogExp2(0x0b1220, 0.0014);

    this.camera = new THREE.PerspectiveCamera(45, w / h, 0.5, 1200);
    this.camera.position.set(...CAMERA_PRESETS.ALL.pos);

    this.renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
    this.renderer.setSize(w, h);
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.15;
    this.container.appendChild(this.renderer.domElement);

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.07;
    this.controls.maxPolarAngle = Math.PI / 2 - 0.03;
    this.controls.maxDistance = 420;
    this.controls.target.set(...CAMERA_PRESETS.ALL.target);
    this.controls.update();

    // Ánh sáng ban ngày tự nhiên cho toàn khu đất 315 x 170m
    const hemi = new THREE.HemisphereLight(0xe0f2fe, 0x1e293b, 1.05);
    this.scene.add(hemi);

    const sun = new THREE.DirectionalLight(0xfffbeb, 1.45);
    sun.position.set(160, 180, 90);
    sun.castShadow = true;
    sun.shadow.mapSize.set(2048, 2048);
    sun.shadow.camera.left = -220;
    sun.shadow.camera.right = 220;
    sun.shadow.camera.top = 180;
    sun.shadow.camera.bottom = -180;
    sun.shadow.camera.far = 550;
    this.scene.add(sun);

    const fill = new THREE.DirectionalLight(0x93c5fd, 0.45);
    fill.position.set(-120, 80, -180);
    this.scene.add(fill);

    // Mặt phẳng tiếp đất phụ phục vụ Raycaster khi bật chế độ Calibrate
    this.groundMesh = new THREE.Mesh(
      new THREE.PlaneGeometry(500, 350),
      new THREE.MeshBasicMaterial({ visible: false })
    );
    this.groundMesh.rotation.x = -Math.PI / 2;
    this.groundMesh.position.set(140, -0.05, -75);
    this.scene.add(this.groundMesh);
  }

  /**
   * Nạp trực tiếp file mô hình thực tế `GRAND_RIVER_CENTER.glb` ở tỷ lệ 1:1 mét
   * để mọi tọa độ 596 ô đỗ & 3 cổng A/B/C khớp chính xác từng centimet.
   */
  async loadGrandRiverCenterModel(modelInfo) {
    if (this.buildingGroup) {
      this.scene.remove(this.buildingGroup);
      this.buildingGroup = null;
    }
    this.parkingStructureMeshes = [];
    this.realBarriers = {};

    if (!modelInfo || !modelInfo.found) {
      return;
    }

    try {
      const ext = modelInfo.format.toLowerCase();
      let loadedObj = null;

      if (ext === "glb" || ext === "gltf") {
        const loader = new GLTFLoader();
        const gltf = await loader.loadAsync(modelInfo.url);
        loadedObj = gltf.scene;
      } else if (ext === "fbx") {
        const loader = new FBXLoader();
        loadedObj = await loader.loadAsync(modelInfo.url);
      } else if (ext === "obj") {
        const objLoader = new OBJLoader();
        if (modelInfo.mtl_url) {
          const mtlLoader = new MTLLoader();
          const materials = await mtlLoader.loadAsync(modelInfo.mtl_url);
          materials.preload();
          objLoader.setMaterials(materials);
        }
        loadedObj = await objLoader.loadAsync(modelInfo.url);
      } else if (ext === "stl") {
        const loader = new STLLoader();
        const geometry = await loader.loadAsync(modelInfo.url);
        loadedObj = new THREE.Mesh(
          geometry,
          new THREE.MeshStandardMaterial({ color: 0x94a3b8, roughness: 0.6 })
        );
      }

      if (!loadedObj) return;

      loadedObj.updateMatrixWorld(true);
      const box = new THREE.Box3();

      loadedObj.traverse((child) => {
        if (!child.isMesh) return;
        child.castShadow = false;
        child.receiveShadow = true;

        const name = child.name || "";

        // 1. Liên kết trực tiếp với các thanh chắn Barrier thật trong GRAND_RIVER_CENTER.glb
        if (name.startsWith("Barrier_Arm_Gate_")) {
          const baseRot = child.rotation.clone();
          child.userData.baseRot = baseRot;
          if (name.includes("Gate_A_IN")) this.realBarriers["CAM-A-IN"] = child;
          else if (name.includes("Gate_A_OUT")) this.realBarriers["CAM-A-OUT"] = child;
          else if (name.includes("Gate_B_IN")) this.realBarriers["CAM-B-IN"] = child;
          else if (name.includes("Gate_B_OUT")) this.realBarriers["CAM-B-OUT"] = child;
          else if (name.includes("Gate_C_IN")) this.realBarriers["CAM-C-IN"] = child;
          else if (name.includes("Gate_C_OUT")) this.realBarriers["CAM-C-OUT"] = child;
        }

        // 2. Phân loại cấu kiện nằm trong khối bãi đỗ xe Tây (X∈[19,181], Z∈[-126,-24]) để hỗ trợ Cutaway theo tầng
        box.setFromObject(child);
        const cx = (box.min.x + box.max.x) / 2;
        const cz = (box.min.z + box.max.z) / 2;
        if (cx >= 18 && cx <= 182 && cz >= -127 && cz <= -23) {
          this.parkingStructureMeshes.push({
            mesh: child,
            minY: box.min.y,
            maxY: box.max.y,
          });
        }
      });

      this.buildingGroup = loadedObj;
      this.scene.add(this.buildingGroup);
      this.setFloorView(this.activeFloorFilter);
    } catch (err) {
      console.error("Lỗi nạp file GRAND_RIVER_CENTER:", err);
    }
  }

  /**
   * Chuyển góc nhìn Camera & kích hoạt chế độ Cutaway ẩn sàn tầng trên
   * để quan sát rõ từng ô đỗ xe bên trong tầng P1 hoặc P2 của GRAND_RIVER_CENTER!
   */
  setFloorView(mode) {
    this.activeFloorFilter = mode;

    // 1. Ẩn/hiện cấu kiện tầng trên của khối bãi đỗ xe Tây khi xem P1 hoặc P2
    let cutY = Infinity;
    if (mode === "P1") cutY = 3.5;
    else if (mode === "P2") cutY = 7.7;

    for (const item of this.parkingStructureMeshes) {
      item.mesh.visible = item.minY < cutY;
    }

    // 2. Chỉ hiện lớp highlight ô đỗ của tầng đang chọn (hoặc tất cả khi ALL)
    for (const entry of this.slotMeshes.values()) {
      const lvl = entry.data.floor_level;
      if (mode === "ALL" || mode === "GARAGE" || mode === "MALL") {
        entry.group.visible = true;
      } else if (mode === "EV") {
        entry.group.visible = lvl === "G" || entry.data.is_ev_charger;
      } else {
        entry.group.visible = lvl === mode || (mode === "P1" && lvl === "G");
      }
    }

    // 3. Di chuyển Camera tới góc nhìn cài sẵn
    const preset = CAMERA_PRESETS[mode] || CAMERA_PRESETS.ALL;
    this.camera.position.set(...preset.pos);
    this.controls.target.set(...preset.target);
    this.controls.update();
  }

  /** Đồng bộ toàn bộ 596 ô đỗ từ API /api/slots lên mô hình 3D GRAND_RIVER_CENTER */
  syncSlots(slots) {
    for (const slot of slots) {
      let entry = this.slotMeshes.get(slot.id);
      if (!entry) {
        entry = this._createSlotVisual(slot);
        this.slotMeshes.set(slot.id, entry);
        this.scene.add(entry.group);
      }

      entry.data = slot;
      entry.group.position.set(slot.pos_x, slot.pos_y, slot.pos_z);
      entry.group.rotation.y = slot.rot_y;

      const color = STATUS_COLORS[slot.status] ?? 0x22c55e;
      entry.padMat.color.setHex(color);
      entry.padMat.opacity = slot.status === "OCCUPIED" ? 0.55 : 0.22;
      if (entry.beaconMat) {
        entry.beaconMat.color.setHex(color);
        entry.beaconMat.emissive.setHex(color);
      }

      if (slot.status === "OCCUPIED") {
        this._ensureVehicleAtSlot(slot, false);
      } else {
        this._removeVehicleFromSlot(slot.id, false);
      }
    }
  }

  _createSlotVisual(slot) {
    const isMoto = slot.vehicle_type_allowed === "MOTORBIKE";
    const group = new THREE.Group();
    group.userData = { slotId: slot.id };

    const padMat = new THREE.MeshBasicMaterial({
      color: STATUS_COLORS[slot.status] ?? 0x22c55e,
      transparent: true,
      opacity: 0.22,
      side: THREE.DoubleSide,
      depthWrite: false,
    });
    const pad = new THREE.Mesh(isMoto ? this._motoPadGeo : this._carPadGeo, padMat);
    pad.rotation.x = -Math.PI / 2;
    pad.position.y = 0.08;
    pad.userData = { slotId: slot.id };
    group.add(pad);

    // Đèn LED báo trạng thái cho ô ô tô & ô EV (giữ cực gọn nhẹ)
    let beaconMat = null;
    if (!isMoto) {
      beaconMat = new THREE.MeshStandardMaterial({
        color: STATUS_COLORS[slot.status] ?? 0x22c55e,
        emissive: STATUS_COLORS[slot.status] ?? 0x22c55e,
        emissiveIntensity: 0.9,
      });
      const beacon = new THREE.Mesh(this._beaconGeo, beaconMat);
      beacon.position.set(0, 0.35, -2.0);
      group.add(beacon);
    }

    return { group, pad, padMat, beaconMat, data: slot };
  }

  _buildVehicleMesh(vehicleType = "CAR") {
    const group = new THREE.Group();
    const palette = [0x38bdf8, 0xf97316, 0xa855f7, 0xfacc15, 0xec4899, 0xf8fafc, 0x14b8a6];
    const bodyColor = palette[Math.floor(Math.random() * palette.length)];

    if (vehicleType === "MOTORBIKE") {
      const body = new THREE.Mesh(
        new THREE.BoxGeometry(0.62, 0.8, 1.65),
        new THREE.MeshStandardMaterial({ color: bodyColor, metalness: 0.45, roughness: 0.35 })
      );
      body.position.y = 0.45;
      group.add(body);
      return group;
    }

    const chassis = new THREE.Mesh(
      new THREE.BoxGeometry(1.85, 0.65, 4.2),
      new THREE.MeshStandardMaterial({ color: bodyColor, metalness: 0.55, roughness: 0.3 })
    );
    chassis.position.y = 0.52;
    group.add(chassis);

    const cabin = new THREE.Mesh(
      new THREE.BoxGeometry(1.5, 0.55, 2.05),
      new THREE.MeshStandardMaterial({ color: 0x0f172a, metalness: 0.8, roughness: 0.15 })
    );
    cabin.position.set(0, 1.05, -0.15);
    group.add(cabin);

    return group;
  }

  _ensureVehicleAtSlot(slot, animateFromGate = true, gateCode = "CAM-A-IN") {
    let v = this.vehicleMeshes.get(slot.id);
    if (!v) {
      const mesh = this._buildVehicleMesh(slot.active_vehicle_type || slot.vehicle_type_allowed);
      if (animateFromGate) {
        const start = GATE_WAYPOINTS[gateCode] || GATE_WAYPOINTS["CAM-A-IN"];
        mesh.position.set(start.x, slot.pos_y, start.z);
      } else {
        mesh.position.set(slot.pos_x, slot.pos_y, slot.pos_z);
        mesh.rotation.y = slot.rot_y;
      }
      this.scene.add(mesh);
      v = {
        mesh,
        targetPos: new THREE.Vector3(slot.pos_x, slot.pos_y, slot.pos_z),
        targetRotY: slot.rot_y,
        removing: false,
      };
      this.vehicleMeshes.set(slot.id, v);
    } else {
      v.targetPos.set(slot.pos_x, slot.pos_y, slot.pos_z);
      v.targetRotY = slot.rot_y;
      v.removing = false;
    }
  }

  _removeVehicleFromSlot(slotId, animateToExit = true, gateCode = "CAM-A-OUT") {
    const v = this.vehicleMeshes.get(slotId);
    if (!v) return;
    if (!animateToExit) {
      this.scene.remove(v.mesh);
      this.vehicleMeshes.delete(slotId);
      return;
    }
    const exitPt = GATE_WAYPOINTS[gateCode] || GATE_WAYPOINTS["CAM-A-OUT"];
    v.targetPos.set(exitPt.x, v.mesh.position.y, exitPt.z);
    v.removing = true;
  }

  /** Xử lý sự kiện WebSocket từ FastAPI Backend -> Mở Barrier thật & di chuyển xe 3D */
  handleRealtimeEvent(event) {
    if (event.type === "VEHICLE_CHECKIN" && event.slot) {
      const gateKey = event.camera_code || "CAM-A-IN";
      this.barrierTimers[gateKey] = performance.now() + 5000;

      const entry = this.slotMeshes.get(event.slot.id);
      if (entry) {
        entry.data.status = "OCCUPIED";
        entry.data.active_plate = event.plate_number;
        entry.data.active_ticket = event.ticket_code;
        entry.data.active_vehicle_type = event.vehicle_type;
        this.syncSlots([entry.data]);
        this._ensureVehicleAtSlot(entry.data, true, gateKey);
      }
    } else if (event.type === "VEHICLE_CHECKOUT" && event.slot) {
      const gateKey = event.camera_code || "CAM-A-OUT";
      this.barrierTimers[gateKey] = performance.now() + 5000;

      const entry = this.slotMeshes.get(event.slot.id);
      if (entry) {
        entry.data.status = "AVAILABLE";
        entry.data.active_plate = null;
        entry.data.active_ticket = null;
        this.syncSlots([entry.data]);
        this._removeVehicleFromSlot(event.slot.id, true, gateKey);
      }
    } else if (event.type === "SLOT_TRANSFORM_UPDATED") {
      const entry = this.slotMeshes.get(event.slot_id);
      if (entry) {
        entry.data.pos_x = event.pos_x;
        entry.data.pos_y = event.pos_y;
        entry.data.pos_z = event.pos_z;
        entry.data.rot_y = event.rot_y;
        this.syncSlots([entry.data]);
      }
    }
  }

  setCalibrateMode(enabled, slotId) {
    this.calibrateMode = enabled;
    this.selectedCalibrateSlotId = slotId ? Number(slotId) : null;
  }

  rotateSelectedSlot() {
    const entry = this.slotMeshes.get(this.selectedCalibrateSlotId);
    if (!entry) return null;
    const newRot = (entry.data.rot_y + Math.PI / 4) % (Math.PI * 2);
    entry.data.rot_y = newRot;
    entry.group.rotation.y = newRot;
    return {
      slot_id: entry.data.id,
      pos_x: entry.data.pos_x,
      pos_y: entry.data.pos_y,
      pos_z: entry.data.pos_z,
      rot_y: newRot,
    };
  }

  resetCamera() {
    this.setFloorView("ALL");
  }

  /** Di chuyển Camera 3D mượt tới thẳng 1 ô đỗ cụ thể & tự bật Cutaway đúng tầng */
  focusOnSlotCode(slotCode) {
    for (const entry of this.slotMeshes.values()) {
      if (entry.data.slot_code === slotCode) {
        const lvl = entry.data.floor_level;
        if (lvl === "P1" || lvl === "P2" || lvl === "P3") {
          this.setFloorView(lvl);
        } else if (lvl === "G") {
          this.setFloorView("EV");
        }
        const { pos_x, pos_y, pos_z } = entry.data;
        this.camera.position.set(pos_x + 14, pos_y + 14, pos_z + 16);
        this.controls.target.set(pos_x, pos_y + 0.5, pos_z);
        this.controls.update();
        return;
      }
    }
  }

  _bindEvents() {
    window.addEventListener("resize", () => {
      const w = this.container.clientWidth;
      const h = this.container.clientHeight;
      if (!w || !h) return;
      this.camera.aspect = w / h;
      this.camera.updateProjectionMatrix();
      this.renderer.setSize(w, h);
    });

    this.renderer.domElement.addEventListener("pointermove", (e) => {
      const rect = this.renderer.domElement.getBoundingClientRect();
      this.mouse.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      this.mouse.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
      this.raycaster.setFromCamera(this.mouse, this.camera);

      const pads = [];
      for (const s of this.slotMeshes.values()) {
        if (s.group.visible) pads.push(s.pad);
      }
      const hits = this.raycaster.intersectObjects(pads, false);
      if (hits.length > 0) {
        const slotId = hits[0].object.userData.slotId;
        this.onSlotHover(this.slotMeshes.get(slotId)?.data || null);
      } else {
        this.onSlotHover(null);
      }
    });

    this.renderer.domElement.addEventListener("click", (e) => {
      if (!this.calibrateMode || !this.selectedCalibrateSlotId) return;
      const rect = this.renderer.domElement.getBoundingClientRect();
      this.mouse.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      this.mouse.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
      this.raycaster.setFromCamera(this.mouse, this.camera);

      const targets = [this.groundMesh];
      if (this.buildingGroup) targets.push(this.buildingGroup);
      const hits = this.raycaster.intersectObjects(targets, true);
      if (hits.length > 0) {
        const pt = hits[0].point;
        const entry = this.slotMeshes.get(this.selectedCalibrateSlotId);
        const rotY = entry ? entry.data.rot_y : 0;
        this.onSlotCalibrated({
          slot_id: this.selectedCalibrateSlotId,
          pos_x: pt.x,
          pos_y: Math.max(0.05, pt.y + 0.02),
          pos_z: pt.z,
          rot_y: rotY,
        });
      }
    });
  }

  _animate() {
    requestAnimationFrame(() => this._animate());
    const now = performance.now();

    // Nâng/hạ thanh chắn Barrier thật trong file GRAND_RIVER_CENTER.glb
    for (const [gateKey, barrierObj] of Object.entries(this.realBarriers)) {
      const openUntil = this.barrierTimers[gateKey] || 0;
      const baseRot = barrierObj.userData.baseRot;
      const isOpen = now < openUntil;
      const targetOffset = isOpen ? 1.25 : 0.0;
      // Nâng nhẹ theo trục Z/X tùy hướng cổng
      barrierObj.position.y += ((isOpen ? 1.8 : 0.89) - barrierObj.position.y) * 0.1;
      barrierObj.rotation.z += (baseRot.z + targetOffset - barrierObj.rotation.z) * 0.1;
    }

    // Di chuyển xe 3D mượt mà tới đúng ô đỗ trên P1/P2/P3/EV
    for (const [slotId, v] of this.vehicleMeshes.entries()) {
      v.mesh.position.lerp(v.targetPos, 0.06);
      v.mesh.rotation.y += (v.targetRotY - v.mesh.rotation.y) * 0.1;
      if (v.removing && v.mesh.position.distanceTo(v.targetPos) < 1.2) {
        this.scene.remove(v.mesh);
        this.vehicleMeshes.delete(slotId);
      }
    }

    this.controls.update();
    this.renderer.render(this.scene, this.camera);
  }
}
