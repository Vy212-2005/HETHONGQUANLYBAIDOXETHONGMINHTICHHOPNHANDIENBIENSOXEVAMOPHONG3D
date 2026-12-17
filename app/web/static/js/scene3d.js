/**
 * app/web/static/js/scene3d.js
 * ============================================================================
 * ENGINE MÔ PHỎNG 3D DIGITAL TWIN — MÔ HÌNH TÂM ĐIỂM TTTM (GRAND RIVER CENTER HUB)
 *
 * KIẾN TRÚC QUY HOẠCH MỚI:
 *  - Đặt tòa nhà Trung tâm Thương mại GRAND RIVER CENTER (từ file .glb thật) ở chính giữa (0, 0, 0).
 *  - Bao quanh 4 mặt TTTM là 5 khu vực bãi đỗ xe mở rộng phân khu rõ ràng, rút ngắn tối đa
 *    quãng đường đi bộ vào 4 sảnh Bắc / Nam / Đông / Tây của TTTM:
 *      + Khu EV-VIP (12 ô sạc xe điện & VIP — sát Sảnh Chính Nam)
 *      + Khu A (64 ô Ô tô — Phía Bắc TTTM)
 *      + Khu B (48 ô Ô tô — Phía Tây TTTM)
 *      + Khu C (48 ô Ô tô — Phía Đông TTTM)
 *      + Khu D (96 ô Xe máy — Phía Nam TTTM)
 *  - 2 Phong cách đồ họa chuyển đổi tức thì: Phong cách Game 3D (Cel-Shaded Pastel) <-> Thực tế PBR.
 *  - Màn hình CCTV phòng bảo vệ tách riêng chạy song song độc lập với 6 mắt camera cổng A / B / C.
 *  - Nhân vật người đi bộ 3D đầy đủ tay-chân-giày-tóc-balo bước đi dọc 4 đại lộ đi bộ vào TTTM.
 */

import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OBJLoader } from "three/addons/loaders/OBJLoader.js";
import { MTLLoader } from "three/addons/loaders/MTLLoader.js";
import { FBXLoader } from "three/addons/loaders/FBXLoader.js";
import { STLLoader } from "three/addons/loaders/STLLoader.js";
import {
  attachWalkerUmbrella,
  buildARGuidanceArrows,
  buildDiverseVehicleMesh,
  buildWeatherSystem,
  createZoneLedCounter,
  smoothWaypointsWithCurves,
  updateZoneLedCounter,
} from "./scene3d_extras.js?v=27";

const STATUS_COLORS = {
  AVAILABLE: 0x22c55e,
  OCCUPIED: 0xef4444,
  RESERVED: 0xeab308,
  MAINTENANCE: 0x64748b,
};

// Ánh xạ mỗi Khu đỗ xe -> đúng Chốt kiểm soát ALPR riêng của khu đó (8 khu = 8 chốt!)
const ZONE_TO_GATE = {
  "CAR-1":   { in: "CAM-CAR1-IN",   out: "CAM-CAR1-OUT" },
  "CAR-2":   { in: "CAM-CAR2-IN",   out: "CAM-CAR2-OUT" },
  "EV-VIP":  { in: "CAM-EV-IN",     out: "CAM-EV-OUT" },
  "EV-MOTO": { in: "CAM-EVMOTO-IN", out: "CAM-EVMOTO-OUT" },
  "ZONE-A":  { in: "CAM-A-IN",      out: "CAM-A-OUT" },
  "ZONE-B":  { in: "CAM-B-IN",      out: "CAM-B-OUT" },
  "ZONE-C":  { in: "CAM-C-IN",      out: "CAM-C-OUT" },
  "ZONE-D":  { in: "CAM-D-IN",      out: "CAM-D-OUT" },
};

// 8 Chốt kiểm soát ALPR (16 làn VÀO / RA) đặt ngay cửa ngõ của từng Khu A, B, C, D, Ô tô 1, Ô tô 2, EV-VIP & Xe máy điện
const GATE_PATHS = {
  "CAM-CAR1-IN":   { outside: [-85.0, 0.08, 44.0],  gate: [-85.0, 0.08, 36.0],  stop: [-85.0, 0.08, 38.4],  inside: [-85.0, 0.08, 31.0] },
  "CAM-CAR1-OUT":  { outside: [-80.0, 0.08, 44.0],  gate: [-80.0, 0.08, 36.0],  stop: [-80.0, 0.08, 33.4],  inside: [-80.0, 0.08, 31.0] },
  "CAM-CAR2-IN":   { outside: [80.0, 0.08, 44.0],   gate: [80.0, 0.08, 36.0],   stop: [80.0, 0.08, 38.4],   inside: [80.0, 0.08, 31.0] },
  "CAM-CAR2-OUT":  { outside: [85.0, 0.08, 44.0],   gate: [85.0, 0.08, 36.0],   stop: [85.0, 0.08, 33.4],   inside: [85.0, 0.08, 31.0] },
  "CAM-EV-IN":     { outside: [-55.0, 0.08, 41.5],  gate: [-38.5, 0.08, 41.5],  stop: [-40.9, 0.08, 41.5],  inside: [-33.0, 0.08, 41.5] },
  "CAM-EV-OUT":    { outside: [-55.0, 0.08, 46.5],  gate: [-38.5, 0.08, 46.5],  stop: [-35.8, 0.08, 46.5],  inside: [-33.0, 0.08, 46.5] },
  "CAM-EVMOTO-IN": { outside: [55.0, 0.08, 46.5],   gate: [38.5, 0.08, 46.5],   stop: [40.9, 0.08, 46.5],   inside: [32.0, 0.08, 46.5] },
  "CAM-EVMOTO-OUT":{ outside: [55.0, 0.08, 41.5],   gate: [38.5, 0.08, 41.5],   stop: [35.8, 0.08, 41.5],   inside: [32.0, 0.08, 41.5] },
  "CAM-A-IN":      { outside: [-59.0, 0.08, -71.5], gate: [-45.5, 0.08, -71.5], stop: [-47.9, 0.08, -71.5], inside: [-38.5, 0.08, -71.5] },
  "CAM-A-OUT":     { outside: [-59.0, 0.08, -66.5], gate: [-45.5, 0.08, -66.5], stop: [-42.8, 0.08, -66.5], inside: [-38.5, 0.08, -66.5] },
  "CAM-B-IN":      { outside: [59.0, 0.08, -66.5],  gate: [45.5, 0.08, -66.5],  stop: [47.9, 0.08, -66.5],  inside: [38.5, 0.08, -66.5] },
  "CAM-B-OUT":     { outside: [59.0, 0.08, -71.5],  gate: [45.5, 0.08, -71.5],  stop: [42.8, 0.08, -71.5],  inside: [38.5, 0.08, -71.5] },
  "CAM-C-IN":      { outside: [-59.0, 0.08, 73.5],  gate: [-45.5, 0.08, 73.5],  stop: [-47.9, 0.08, 73.5],  inside: [-38.5, 0.08, 73.5] },
  "CAM-C-OUT":     { outside: [-59.0, 0.08, 78.5],  gate: [-45.5, 0.08, 78.5],  stop: [-42.8, 0.08, 78.5],  inside: [-38.5, 0.08, 78.5] },
  "CAM-D-IN":      { outside: [59.0, 0.08, 78.5],   gate: [45.5, 0.08, 78.5],   stop: [47.9, 0.08, 78.5],   inside: [38.5, 0.08, 78.5] },
  "CAM-D-OUT":     { outside: [59.0, 0.08, 73.5],   gate: [45.5, 0.08, 73.5],   stop: [42.8, 0.08, 73.5],   inside: [38.5, 0.08, 73.5] },
};

// Góc nhìn tổng thể & cận cảnh TTTM + 2 Khu Ô tô + EV-VIP + Khu Xe máy điện + 4 Khu Xe máy A–D
const CAMERA_PRESETS = {
  ALL:       { pos: [0, 148, 198],    target: [0, 4, 4] },
  MALL:      { pos: [46, 52, 92],     target: [0, 8, 0] },
  "CAR-1":   { pos: [-142, 62, 22],   target: [-82, 1, 0] },
  "CAR-2":   { pos: [142, 62, 22],    target: [82, 1, 0] },
  "EV-VIP":  { pos: [-38, 22, 76],    target: [-19, 1.5, 51] },
  "EV-MOTO": { pos: [38, 22, 76],     target: [18, 1.5, 51] },
  "ZONE-A":  { pos: [-38, 52, -118],  target: [-20, 1, -69] },
  "ZONE-B":  { pos: [38, 52, -118],   target: [20, 1, -69] },
  "ZONE-C":  { pos: [-38, 52, 122],   target: [-20, 1, 76] },
  "ZONE-D":  { pos: [38, 52, 122],    target: [20, 1, 76] },
};

// 16 Mắt Camera CCTV chiếu thẳng xuống thanh chắn Barrier & vạch dừng của cả 8 Chốt Khu
const CCTV_CAMERAS = {
  "CAM-CAR1-IN":   { pos: [-89.0, 4.2, 46.5],  target: [-85.0, 1.0, 35.0],  gateCode: "CAR1",   label: "CHỐT Ô TÔ 1 (TÂY) · LÀN VÀO" },
  "CAM-CAR1-OUT":  { pos: [-76.0, 4.2, 46.5],  target: [-80.0, 1.0, 33.4],  gateCode: "CAR1",   label: "CHỐT Ô TÔ 1 (TÂY) · LÀN RA" },
  "CAM-CAR2-IN":   { pos: [76.0, 4.2, 46.5],   target: [80.0, 1.0, 35.0],   gateCode: "CAR2",   label: "CHỐT Ô TÔ 2 (ĐÔNG) · LÀN VÀO" },
  "CAM-CAR2-OUT":  { pos: [89.0, 4.2, 46.5],   target: [85.0, 1.0, 33.4],   gateCode: "CAR2",   label: "CHỐT Ô TÔ 2 (ĐÔNG) · LÀN RA" },
  "CAM-EV-IN":     { pos: [-49.0, 4.2, 37.5],  target: [-37.5, 1.0, 41.5],  gateCode: "EV",     label: "CHỐT KHU EV-VIP · LÀN VÀO" },
  "CAM-EV-OUT":    { pos: [-49.0, 4.2, 50.5],  target: [-35.8, 1.0, 46.5],  gateCode: "EV",     label: "CHỐT KHU EV-VIP · LÀN RA" },
  "CAM-EVMOTO-IN": { pos: [49.0, 4.2, 50.5],   target: [37.5, 1.0, 46.5],   gateCode: "EVMOTO", label: "CHỐT XE MÁY ĐIỆN · LÀN VÀO" },
  "CAM-EVMOTO-OUT":{ pos: [49.0, 4.2, 37.5],   target: [35.8, 1.0, 41.5],   gateCode: "EVMOTO", label: "CHỐT XE MÁY ĐIỆN · LÀN RA" },
  "CAM-A-IN":      { pos: [-56.0, 4.2, -75.5], target: [-44.5, 1.0, -71.5], gateCode: "A",      label: "CHỐT KHU A (XE MÁY) · LÀN VÀO" },
  "CAM-A-OUT":     { pos: [-56.0, 4.2, -62.5], target: [-42.8, 1.0, -66.5], gateCode: "A",      label: "CHỐT KHU A (XE MÁY) · LÀN RA" },
  "CAM-B-IN":      { pos: [56.0, 4.2, -62.5],  target: [44.5, 1.0, -66.5],  gateCode: "B",      label: "CHỐT KHU B (XE MÁY) · LÀN VÀO" },
  "CAM-B-OUT":     { pos: [56.0, 4.2, -75.5],  target: [42.8, 1.0, -71.5],  gateCode: "B",      label: "CHỐT KHU B (XE MÁY) · LÀN RA" },
  "CAM-C-IN":      { pos: [-56.0, 4.2, 69.5],  target: [-44.5, 1.0, 73.5],  gateCode: "C",      label: "CHỐT KHU C (XE MÁY) · LÀN VÀO" },
  "CAM-C-OUT":     { pos: [-56.0, 4.2, 82.5],  target: [-42.8, 1.0, 78.5],  gateCode: "C",      label: "CHỐT KHU C (XE MÁY) · LÀN RA" },
  "CAM-D-IN":      { pos: [56.0, 4.2, 82.5],   target: [44.5, 1.0, 78.5],   gateCode: "D",      label: "CHỐT KHU D (XE MÁY) · LÀN VÀO" },
  "CAM-D-OUT":     { pos: [56.0, 4.2, 69.5],   target: [42.8, 1.0, 73.5],   gateCode: "D",      label: "CHỐT KHU D (XE MÁY) · LÀN RA" },
};

export class ParkingScene3D {
  constructor(containerEl, options = {}) {
    this.container = containerEl;
    this.onSlotCalibrated = options.onSlotCalibrated || (() => {});
    this.onSlotHover = options.onSlotHover || (() => {});
    this.onCctvChange = options.onCctvChange || (() => {});
    this.onCctvTelemetry = options.onCctvTelemetry || (() => {});

    // Màn hình CCTV phòng bảo vệ tách riêng chạy song song độc lập
    this.cctvCanvas = options.cctvCanvas || null;
    this.cctvCtx = this.cctvCanvas ? this.cctvCanvas.getContext("2d") : null;
    this.cctvMonitorEnabled = Boolean(this.cctvCanvas);
    this.cctvAutoSwitch = true;
    this.cctvLayoutMode = "SINGLE"; // SINGLE | QUAD_CAR | QUAD_MOTO
    this.activeCctvKey = "CAM-CAR1-IN";
    this._lastCctvBarrierState = null;
    this._lastCctvRender = 0;
    this.cctvAlerts = {};

    this.calibrateMode = false;
    this.selectedCalibrateSlotId = null;
    this.activeZoneFilter = "ALL";
    this.lightingTheme = "DAY"; // DAY | SUNSET | NIGHT
    this.renderStyle = "GAME";  // GAME (Cel-Shaded Pastel) | PBR (Thực tế)
    this.weatherMode = "SUNNY"; // SUNNY | RAIN
    this.driverPovEnabled = false;
    this.timelapseActive = false;
    this._savedLiveSlots = null;
    this._timelapseMeshes = [];
    this.autoFollowVehicle = true;
    this.showPedestrianLanes = true;
    this.showCanopies = true;
    this.userDraggingCamera = false;

    this.slotMeshes = new Map();
    this.vehicleMeshes = new Map();
    this._handledEvents = new Set();
    this.followSlotId = null;
    this.forceFollowExit = false;

    this.buildingGroup = null;
    this.canopyGroup = null;
    this.pedestrianGroup = null;
    this.campusRoadMesh = null;
    this.weatherSys = null;
    this.zoneLedCounters = {};
    this.mallDoors = [];
    this.pedestrianWalkers = [];
    this.ambientTraffic = [];
    this.waterMeshes = [];
    this.garageLights = [];
    this.realBarriers = {};
    this.barrierTimers = {};
    this.dynamicWalkers = []; // Chủ xe / hành khách bước xuống từ xe đỗ -> đi bộ vào TTTM & quay lại lấy xe!
    this.followWalker = null;

    // Trạng thái xe lái thử góc nhìn thứ nhất (Driver POV: W/A/S/D)
    this.driverCar = null;
    this.driverKeys = { w: false, s: false, a: false, d: false };
    this.driverSpeed = 0;
    this.driverSteer = 0;

    this.raycaster = new THREE.Raycaster();
    this.mouse = new THREE.Vector2();
    this._clock = new THREE.Clock();

    this._carPadGeo = new THREE.PlaneGeometry(2.55, 4.9);
    this._motoPadGeo = new THREE.PlaneGeometry(1.15, 2.05);
    this._beaconGeo = new THREE.SphereGeometry(0.24, 8, 8);

    this._initScene();
    this.weatherSys = buildWeatherSystem(this);
    this._buildRadialHubCampus();
    this._buildParkingCanopies();
    this._buildPedestrianAvenues();
    this._buildAmbientPerimeterTraffic();
    this._bindEvents();
    this._animate();
  }

  _initScene() {
    const w = this.container.clientWidth || 800;
    const h = this.container.clientHeight || 560;

    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0xdfeffc);
    this.scene.fog = new THREE.FogExp2(0xf3f0e2, 0.00055);

    this.camera = new THREE.PerspectiveCamera(44, w / h, 0.5, 1600);
    this.camera.position.set(...CAMERA_PRESETS.ALL.pos);

    this.cctvCamera = new THREE.PerspectiveCamera(54, 16 / 9, 0.4, 900);
    this._updateCctvCameraPose(this.activeCctvKey);

    this.renderer = new THREE.WebGLRenderer({
      antialias: true,
      logarithmicDepthBuffer: true,
      powerPreference: "high-performance",
    });
    this.renderer.setSize(w, h);
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.container.appendChild(this.renderer.domElement);
    this._pbrEnvTexture = null;

    // Bảng chuyển sắc Cel-Shading 3 bậc dịu ấm phong cách Untitled Goose Game
    const gradData = new Uint8Array([
      174, 174, 174, 255,
      216, 216, 216, 255,
      244, 244, 244, 255,
      255, 255, 255, 255,
    ]);
    this._toonGradientMap = new THREE.DataTexture(gradData, 4, 1, THREE.RGBAFormat);
    this._toonGradientMap.minFilter = THREE.NearestFilter;
    this._toonGradientMap.magFilter = THREE.NearestFilter;
    this._toonGradientMap.generateMipmaps = false;
    this._toonGradientMap.needsUpdate = true;

    this._outlineMat = new THREE.LineBasicMaterial({
      color: 0x333945,
      transparent: true,
      opacity: 0.42,
    });
    this._toonMatCache = new Map();

    // Vòm trời 3D chuyển sắc (Sky Dome)
    this._skyUniforms = {
      topColor: { value: new THREE.Color(0x60a5fa) },
      bottomColor: { value: new THREE.Color(0xfef3c7) },
      offset: { value: 30 },
      exponent: { value: 0.55 },
    };
    const skyGeo = new THREE.SphereGeometry(760, 32, 20);
    const skyMat = new THREE.ShaderMaterial({
      uniforms: this._skyUniforms,
      side: THREE.BackSide,
      depthWrite: false,
      vertexShader: `
        varying vec3 vWorldPosition;
        void main() {
          vec4 worldPosition = modelMatrix * vec4(position, 1.0);
          vWorldPosition = worldPosition.xyz;
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }
      `,
      fragmentShader: `
        uniform vec3 topColor;
        uniform vec3 bottomColor;
        uniform float offset;
        uniform float exponent;
        varying vec3 vWorldPosition;
        void main() {
          float h = normalize(vWorldPosition + vec3(0.0, offset, 0.0)).y;
          gl_FragColor = vec4(mix(bottomColor, topColor, max(pow(max(h, 0.0), exponent), 0.0)), 1.0);
        }
      `,
    });
    this.skyDome = new THREE.Mesh(skyGeo, skyMat);
    this.scene.add(this.skyDome);

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.07;
    this.controls.maxPolarAngle = Math.PI / 2 - 0.03;
    this.controls.maxDistance = 440;
    this.controls.target.set(...CAMERA_PRESETS.ALL.target);
    this.controls.addEventListener("start", () => {
      this.userDraggingCamera = true;
      this.followSlotId = null;
      this.followWalker = null;
      this.forceFollowExit = false;
    });
    this.controls.addEventListener("end", () => {
      this.userDraggingCamera = false;
    });
    this.controls.update();

    // Ánh sáng 3 nguồn + đèn quảng trường & 4 mặt bãi xe
    this.hemiLight = new THREE.HemisphereLight(0xfffdf5, 0xd6cec0, 1.35);
    this.scene.add(this.hemiLight);

    this.sunLight = new THREE.DirectionalLight(0xfff5d6, 1.25);
    this.sunLight.position.set(160, 210, 140);
    this.sunLight.castShadow = true;
    this.sunLight.shadow.mapSize.set(2048, 2048);
    this.sunLight.shadow.bias = -0.0004;
    this.sunLight.shadow.camera.left = -180;
    this.sunLight.shadow.camera.right = 180;
    this.sunLight.shadow.camera.top = 180;
    this.sunLight.shadow.camera.bottom = -180;
    this.sunLight.shadow.camera.far = 550;
    this.scene.add(this.sunLight);

    this.fillLight = new THREE.DirectionalLight(0xe0f2fe, 0.55);
    this.fillLight.position.set(-140, 100, -160);
    this.scene.add(this.fillLight);

    const lampCoords = [
      [0, 10, 48], [0, 10, -68], [-82, 10, 0], [82, 10, 0],
      [0, 10, 76], [0, 10, 102], [-112, 10, 0], [112, 10, 0],
    ];
    for (const [lx, ly, lz] of lampCoords) {
      const pl = new THREE.PointLight(0xfffbeb, 16, 95, 1.4);
      pl.position.set(lx, ly, lz);
      this.scene.add(pl);
      this.garageLights.push(pl);
    }

    // Thảm cỏ công viên rộng bao quanh khuôn viên
    const surroundPbr = new THREE.MeshStandardMaterial({ color: 0x3b4d3e, roughness: 0.95, metalness: 0.02 });
    const surroundToon = new THREE.MeshToonMaterial({ color: 0x92c97a, gradientMap: this._toonGradientMap });
    this.surroundGround = new THREE.Mesh(
      new THREE.PlaneGeometry(1400, 1400),
      this.renderStyle === "GAME" ? surroundToon : surroundPbr
    );
    this.surroundGround.userData.pbrMaterial = surroundPbr;
    this.surroundGround.userData.toonMaterial = surroundToon;
    this.surroundGround.rotation.x = -Math.PI / 2;
    this.surroundGround.position.y = -0.18;
    this.surroundGround.receiveShadow = true;
    this.scene.add(this.surroundGround);

    // Mặt phẳng vô hình phục vụ chế độ Calibrate tọa độ ô bằng click chuột
    this.groundMesh = new THREE.Mesh(
      new THREE.PlaneGeometry(320, 280),
      new THREE.MeshBasicMaterial({ visible: false })
    );
    this.groundMesh.rotation.x = -Math.PI / 2;
    this.groundMesh.position.y = 0.02;
    this.scene.add(this.groundMesh);

    this.setRenderStyle(this.renderStyle);
  }

  /** Tạo chất liệu Cel-Shaded Pastel từ vật liệu gốc */
  _createToonMaterialFrom(srcMat, lowMeshName = "") {
    if (!srcMat) return srcMat;
    const mName = (srcMat.name || "").toLowerCase();
    let bucket = "default";
    if (mName.includes("glass") || mName.includes("lowe") || lowMeshName.includes("glass")) bucket = "glass";
    else if (mName.includes("water") || lowMeshName.includes("water") || lowMeshName.includes("pool")) bucket = "water";
    else if (lowMeshName.includes("tree") || lowMeshName.includes("foliage") || lowMeshName.includes("bush") || lowMeshName.includes("grass")) bucket = "foliage";
    else if (lowMeshName.includes("asphalt") || lowMeshName.includes("road")) bucket = "asphalt";
    else if (lowMeshName.includes("slab") || lowMeshName.includes("mall") || lowMeshName.includes("facade") || lowMeshName.includes("plaza") || lowMeshName.includes("curb")) bucket = "stone";
    else if (lowMeshName.includes("led") || lowMeshName.includes("sign") || mName.includes("emissive")) bucket = "emissive";

    const cacheKey = `${srcMat.uuid}|${bucket}`;
    if (this._toonMatCache.has(cacheKey)) return this._toonMatCache.get(cacheKey);

    const col = srcMat.color ? srcMat.color.clone() : new THREE.Color(0xeae2d3);
    const hsl = { h: 0, s: 0, l: 0 };
    col.getHSL(hsl);

    let transparent = Boolean(srcMat.transparent);
    let opacity = srcMat.opacity !== undefined ? srcMat.opacity : 1.0;

    if (bucket === "glass") {
      col.setHex(0x9bd3f5);
      transparent = true;
      opacity = Math.min(opacity, 0.72);
    } else if (bucket === "water") {
      col.setHex(0x6fd0eb);
    } else if (bucket === "foliage") {
      col.setHSL(0.35, Math.max(hsl.s, 0.48), Math.min(Math.max(hsl.l, 0.44), 0.56));
    } else if (bucket === "asphalt") {
      col.setHex(0x7c828c);
    } else if (bucket === "stone") {
      if (hsl.s < 0.14) {
        col.setHSL(0.11, 0.14, Math.min(Math.max(hsl.l + 0.08, 0.6), 0.9));
      } else {
        col.setHSL(hsl.h, Math.min(hsl.s + 0.12, 0.85), Math.min(hsl.l + 0.05, 0.86));
      }
    } else if (bucket !== "emissive") {
      if (hsl.s >= 0.12) {
        col.setHSL(hsl.h, Math.min(hsl.s + 0.15, 0.88), Math.min(Math.max(hsl.l + 0.04, 0.45), 0.85));
      } else {
        col.setHSL(0.11, 0.08, Math.min(hsl.l + 0.06, 0.92));
      }
    }

    const toonMat = new THREE.MeshToonMaterial({
      color: col,
      gradientMap: this._toonGradientMap,
      map: srcMat.map || null,
      transparent,
      opacity,
      depthWrite: srcMat.depthWrite !== undefined ? srcMat.depthWrite : true,
      side: srcMat.side ?? THREE.FrontSide,
      alphaTest: srcMat.alphaTest || 0,
      emissive: srcMat.emissive ? srcMat.emissive.clone() : new THREE.Color(0x000000),
      emissiveIntensity: bucket === "emissive" ? Math.max(srcMat.emissiveIntensity || 0.4, 0.85) : (srcMat.emissiveIntensity || 0) * 0.65,
      polygonOffset: Boolean(srcMat.polygonOffset),
      polygonOffsetFactor: srcMat.polygonOffsetFactor || 0,
    });
    this._toonMatCache.set(cacheKey, toonMat);
    return toonMat;
  }

  _attachDualMaterial(mesh, pbrMat, lowName = "", addOutline = false) {
    const toonMat = Array.isArray(pbrMat)
      ? pbrMat.map((m) => this._createToonMaterialFrom(m, lowName))
      : this._createToonMaterialFrom(pbrMat, lowName);
    mesh.userData.pbrMaterial = pbrMat;
    mesh.userData.toonMaterial = toonMat;
    mesh.material = this.renderStyle === "GAME" ? toonMat : pbrMat;

    if (addOutline && mesh.geometry) {
      const posAttr = mesh.geometry.attributes?.position;
      if (posAttr && posAttr.count <= 2800) {
        const edges = new THREE.EdgesGeometry(mesh.geometry, 32);
        const line = new THREE.LineSegments(edges, this._outlineMat);
        line.userData.isStylizedOutline = true;
        line.visible = this.renderStyle === "GAME";
        mesh.add(line);
      }
    }
  }

  setRenderStyle(style) {
    this.renderStyle = style === "PBR" ? "PBR" : "GAME";
    const isGame = this.renderStyle === "GAME";
    this.scene.environment = isGame ? null : this._pbrEnvTexture;
    this.renderer.toneMapping = isGame ? THREE.NoToneMapping : THREE.ACESFilmicToneMapping;

    this.scene.traverse((obj) => {
      if (obj.isMesh && obj.userData.pbrMaterial && obj.userData.toonMaterial) {
        obj.material = isGame ? obj.userData.toonMaterial : obj.userData.pbrMaterial;
      } else if (obj.userData && obj.userData.isStylizedOutline) {
        obj.visible = isGame;
      }
    });
    this.setLightingTheme(this.lightingTheme);
  }

  setLightingTheme(theme) {
    this.lightingTheme = theme;
    const isGame = this.renderStyle === "GAME";

    if (theme === "DAY") {
      if (isGame) {
        this._skyUniforms.topColor.value.setHex(0x60a5fa);
        this._skyUniforms.bottomColor.value.setHex(0xfef3c7);
        this.scene.background.setHex(0xdfeffc);
        this.scene.fog.color.setHex(0xf3f0e2);
        this.scene.fog.density = 0.0005;
        this.hemiLight.color.setHex(0xfffdf5);
        this.hemiLight.groundColor.setHex(0xd6cec0);
        this.hemiLight.intensity = 1.35;
        this.sunLight.color.setHex(0xfff5d6);
        this.sunLight.intensity = 1.25;
        this.sunLight.position.set(160, 210, 140);
        this.fillLight.color.setHex(0xe0f2fe);
        this.fillLight.intensity = 0.55;
        this.renderer.toneMappingExposure = 1.0;
        for (const pl of this.garageLights) pl.intensity = 12;
      } else {
        this._skyUniforms.topColor.value.setHex(0x1d4ed8);
        this._skyUniforms.bottomColor.value.setHex(0xe0f2fe);
        this.scene.background.setHex(0xcbe7ff);
        this.scene.fog.color.setHex(0xdbeafe);
        this.scene.fog.density = 0.00065;
        this.hemiLight.color.setHex(0xf0f9ff);
        this.hemiLight.groundColor.setHex(0x94a3b8);
        this.hemiLight.intensity = 1.2;
        this.sunLight.color.setHex(0xfffbeb);
        this.sunLight.intensity = 1.65;
        this.sunLight.position.set(160, 210, 140);
        this.fillLight.color.setHex(0xbae6fd);
        this.fillLight.intensity = 0.65;
        this.renderer.toneMappingExposure = 1.1;
        for (const pl of this.garageLights) pl.intensity = 18;
      }
    } else if (theme === "SUNSET") {
      this._skyUniforms.topColor.value.setHex(isGame ? 0x6366f1 : 0x312e81);
      this._skyUniforms.bottomColor.value.setHex(isGame ? 0xfdba74 : 0xfb923c);
      this.scene.background.setHex(0xfdba74);
      this.scene.fog.color.setHex(0xfed7aa);
      this.scene.fog.density = isGame ? 0.0007 : 0.0009;
      this.hemiLight.color.setHex(0xffedd5);
      this.hemiLight.groundColor.setHex(isGame ? 0xa89f91 : 0x475569);
      this.hemiLight.intensity = isGame ? 1.15 : 0.95;
      this.sunLight.color.setHex(isGame ? 0xfca560 : 0xfb923c);
      this.sunLight.intensity = isGame ? 1.45 : 2.0;
      this.sunLight.position.set(-160, 75, 160);
      this.fillLight.color.setHex(0xa5b4fc);
      this.fillLight.intensity = 0.55;
      this.renderer.toneMappingExposure = 1.05;
      for (const pl of this.garageLights) pl.intensity = 42;
    } else {
      this._skyUniforms.topColor.value.setHex(isGame ? 0x1e1b4b : 0x020617);
      this._skyUniforms.bottomColor.value.setHex(isGame ? 0x312e81 : 0x0f172a);
      this.scene.background.setHex(isGame ? 0x1e1b4b : 0x020617);
      this.scene.fog.color.setHex(isGame ? 0x252354 : 0x0b1220);
      this.scene.fog.density = 0.001;
      this.hemiLight.color.setHex(isGame ? 0x93c5fd : 0x38bdf8);
      this.hemiLight.groundColor.setHex(isGame ? 0x334155 : 0x1e293b);
      this.hemiLight.intensity = isGame ? 0.8 : 0.55;
      this.sunLight.color.setHex(0xbfdbfe);
      this.sunLight.intensity = isGame ? 0.65 : 0.55;
      this.sunLight.position.set(160, 180, 90);
      this.fillLight.color.setHex(0x818cf8);
      this.fillLight.intensity = 0.45;
      this.renderer.toneMappingExposure = 1.2;
      for (const pl of this.garageLights) pl.intensity = 85;
    }
  }

  /**
   * Nạp tòa nhà Trung tâm Thương mại thật từ GRAND_RIVER_CENTER.glb và đặt làm TÂM ĐIỂM tại (0, 0, 0),
   * xoay Sảnh Chính hướng về phía Nam (+Z) để đón khách từ cả 5 khu bãi xe bao quanh!
   */
  async loadGrandRiverCenterModel(modelInfo) {
    if (this.buildingGroup) {
      this.scene.remove(this.buildingGroup);
      this.buildingGroup = null;
    }
    if (!modelInfo || !modelInfo.found) return;

    try {
      const ext = modelInfo.format.toLowerCase();
      let loadedObj = null;
      if (ext === "glb" || ext === "gltf") {
        const gltf = await new GLTFLoader().loadAsync(modelInfo.url);
        loadedObj = gltf.scene;
      } else if (ext === "fbx") {
        loadedObj = await new FBXLoader().loadAsync(modelInfo.url);
      } else if (ext === "obj") {
        const objLoader = new OBJLoader();
        if (modelInfo.mtl_url) {
          const materials = await new MTLLoader().loadAsync(modelInfo.mtl_url);
          materials.preload();
          objLoader.setMaterials(materials);
        }
        loadedObj = await objLoader.loadAsync(modelInfo.url);
      } else if (ext === "stl") {
        const geometry = await new STLLoader().loadAsync(modelInfo.url);
        loadedObj = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({ color: 0x94a3b8, roughness: 0.6 }));
      }
      if (!loadedObj) return;

      const maxAniso = this.renderer.capabilities.getMaxAnisotropy();

      // Chỉ giữ lại cụm Trung tâm Thương mại (Mall_* & WestFacade_*), ẩn tòa nhà đỗ xe cũ để nhường chỗ cho 5 khu đỗ xe bao quanh!
      loadedObj.traverse((child) => {
        if (!child.isMesh) return;
        const name = child.name || "";
        const isMallPart = name.startsWith("Mall_") || name.startsWith("WestFacade_");
        if (!isMallPart) {
          child.visible = false;
          return;
        }

        const lowName = name.toLowerCase();
        child.castShadow = true;
        child.receiveShadow = true;

        const mats = Array.isArray(child.material) ? child.material : [child.material];
        for (const m of mats) {
          if (!m) continue;
          if (m.map) m.map.anisotropy = maxAniso;
          const mName = (m.name || "").toLowerCase();
          if (mName.includes("glass") || mName.includes("lowe") || lowName.includes("glass")) {
            m.envMapIntensity = 1.8;
            if (m.roughness !== undefined) m.roughness = Math.min(m.roughness, 0.14);
          } else if (lowName.includes("led") || lowName.includes("sign") || mName.includes("emissive")) {
            if (m.emissiveIntensity !== undefined) m.emissiveIntensity = Math.max(m.emissiveIntensity || 0, 1.35);
          }
        }

        const wantOutline =
          lowName.includes("canopy") ||
          lowName.includes("parapet") ||
          lowName.includes("skylight_curb") ||
          lowName.includes("central_spine") ||
          lowName.includes("hvac");
        this._attachDualMaterial(child, child.material, lowName, wantOutline);
      });

      // Đưa tâm TTTM thật (254.5, 0, -75) về gốc (0, 0, 0) & xoay +90° để Sảnh Chính hướng về phía Nam (+Z)
      const mallHub = new THREE.Group();
      loadedObj.position.set(-254.5, 0.12, 75.0);
      mallHub.add(loadedObj);
      mallHub.rotation.y = Math.PI / 2;

      this.buildingGroup = mallHub;
      this.scene.add(this.buildingGroup);
    } catch (err) {
      console.error("Lỗi nạp mô hình TTTM GRAND_RIVER_CENTER:", err);
    }
  }

  /**
   * Tạo bảng hiệu 3D 2 MẶT ĐỘC LẬP (mặt trước + mặt sau xoay 180° dùng FrontSide):
   * - Đảm bảo nhìn từ BẤT KỲ hướng nào chữ cũng XUÔI CHIỀU 100%, không bao giờ bị lật ngược!
   * - Nền Canvas trong suốt ở 4 góc bo tròn, không có viền đen ở góc.
   */
  _createSignBoard(title, subtitle, bgColor, textColor = "#ffffff", w = 10, h = 3.2) {
    const canvas = document.createElement("canvas");
    canvas.width = 512;
    canvas.height = 164;
    const ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, 512, 164);

    ctx.fillStyle = bgColor;
    ctx.beginPath();
    ctx.roundRect(8, 8, 496, 148, 24);
    ctx.fill();
    ctx.lineWidth = 8;
    ctx.strokeStyle = "#ffffff";
    ctx.stroke();

    ctx.fillStyle = textColor;
    ctx.font = "900 52px Segoe UI, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(title, 256, subtitle ? 62 : 84);

    if (subtitle) {
      ctx.font = "700 28px Segoe UI, sans-serif";
      ctx.fillStyle = "rgba(255,255,255,0.95)";
      ctx.fillText(subtitle, 256, 118);
    }

    const tex = new THREE.CanvasTexture(canvas);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.anisotropy = this.renderer?.capabilities?.getMaxAnisotropy?.() || 4;

    const faceMat = new THREE.MeshBasicMaterial({
      map: tex,
      transparent: true,
      side: THREE.FrontSide,
    });
    const coreMat = new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.6 });

    const signGroup = new THREE.Group();
    const core = new THREE.Mesh(new THREE.BoxGeometry(w - 0.35, h - 0.35, 0.16), coreMat);
    signGroup.add(core);

    const frontFace = new THREE.Mesh(new THREE.PlaneGeometry(w, h), faceMat);
    frontFace.position.z = 0.1;
    signGroup.add(frontFace);

    const backFace = new THREE.Mesh(new THREE.PlaneGeometry(w, h), faceMat);
    backFace.position.z = -0.1;
    backFace.rotation.y = Math.PI;
    signGroup.add(backFace);

    return signGroup;
  }

  /**
   * Dựng toàn bộ quy hoạch khu phức hợp TTTM ở chính giữa + 5 khu đỗ xe A/B/C/D/EV-VIP bao quanh,
   * 3 cổng kiểm soát ALPR có thanh chắn Barrier thật, trụ sạc EV, cây xanh & quảng trường.
   */
  _buildRadialHubCampus() {
    const hub = new THREE.Group();

    // 1. Nền nhựa đường khuôn viên bao quanh TTTM (236m × 214m)
    const asphaltMat = new THREE.MeshStandardMaterial({ color: 0x4b5563, roughness: 0.9, metalness: 0.04 });
    const campusRoad = new THREE.Mesh(new THREE.BoxGeometry(236, 0.14, 214), asphaltMat);
    campusRoad.position.set(0, -0.07, 0);
    campusRoad.receiveShadow = true;
    this._attachDualMaterial(campusRoad, asphaltMat, "asphalt", false);
    this.campusRoadMesh = campusRoad;
    hub.add(campusRoad);

    // 2. Quảng trường đi bộ lát đá kem ấm ôm sát 4 mặt TTTM (106m × 76m)
    const plazaMat = new THREE.MeshStandardMaterial({ color: 0xede5d4, roughness: 0.85 });
    const plaza = new THREE.Mesh(new THREE.BoxGeometry(106, 0.16, 76), plazaMat);
    plaza.position.set(0, 0.04, 0);
    plaza.receiveShadow = true;
    this._attachDualMaterial(plaza, plazaMat, "plaza", true);
    hub.add(plaza);

    // 2 hồ nước cảnh quan pastel đối xứng hai bên Sảnh Chính Nam TTTM
    const waterMat = new THREE.MeshStandardMaterial({ color: 0x38bdf8, roughness: 0.08, metalness: 0.25 });
    for (const wx of [-24, 24]) {
      const basin = new THREE.Mesh(
        new THREE.BoxGeometry(18, 0.24, 5.2),
        new THREE.MeshStandardMaterial({ color: 0xd8cfc0, roughness: 0.8 })
      );
      basin.position.set(wx, 0.14, 34.4);
      this._attachDualMaterial(basin, basin.material, "plaza_curb", true);
      hub.add(basin);

      const water = new THREE.Mesh(new THREE.PlaneGeometry(17.2, 4.4), waterMat);
      water.rotation.x = -Math.PI / 2;
      water.position.set(wx, 0.27, 34.4);
      this._attachDualMaterial(water, waterMat, "water", false);
      this.waterMeshes.push(water);
      hub.add(water);
    }

    // 4 cụm CỬA RA VÀO TTTM đầy đủ khung sảnh, kính trượt tự động, đèn nội thất ấm, thảm đón khách & bồn cây (không đặt biển lớn trên mái!)
    this._buildMallEntrancePortals(hub);

    // 3. 5 KHU VỰC ĐỖ XE BAO QUANH 4 MẶT TTTM (Mỗi khu có nền màu pastel riêng + cột biển hiệu 3D lớn!)
    const addZonePad = (x, z, w, d, colorHex) => {
      const mat = new THREE.MeshStandardMaterial({ color: colorHex, roughness: 0.88 });
      const pad = new THREE.Mesh(new THREE.PlaneGeometry(w, d), mat);
      pad.rotation.x = -Math.PI / 2;
      pad.position.set(x, 0.02, z);
      pad.receiveShadow = true;
      this._attachDualMaterial(pad, mat, "zone_pad", false);
      hub.add(pad);
    };

    const addZoneTotem = (x, z, rotY, title, sub, bgHex) => {
      const g = new THREE.Group();
      const postMat = new THREE.MeshStandardMaterial({ color: 0x475569, roughness: 0.6 });
      for (const px of [-3.4, 3.4]) {
        const post = new THREE.Mesh(new THREE.CylinderGeometry(0.18, 0.22, 6.2, 8), postMat);
        post.position.set(px, 3.1, 0);
        post.castShadow = true;
        this._attachDualMaterial(post, postMat, "pole", false);
        g.add(post);
      }
      const board = this._createSignBoard(title, sub, bgHex, "#ffffff", 9.6, 3.0);
      board.position.set(0, 6.0, 0);
      g.add(board);
      g.position.set(x, 0, z);
      g.rotation.y = rotY;
      hub.add(g);
    };

    // --- 4 KHU RIÊNG CHO XE MÁY (KHU A, B PHÍA BẮC · KHU C, D PHÍA NAM) ---
    // Khu A — Xe máy Bắc-Tây (Xanh trời pastel)
    addZonePad(-20.5, -56.5, 27.5, 11.5, 0xbae6fd);
    addZonePad(-20.5, -81.5, 27.5, 11.5, 0xbae6fd);
    addZoneTotem(-20.5, -48.5, 0, "KHU A", "XE MÁY · BẮC TÂY", "#0284c7");

    // Khu B — Xe máy Bắc-Đông (Vàng bơ pastel)
    addZonePad(20.5, -56.5, 27.5, 11.5, 0xfef08a);
    addZonePad(20.5, -81.5, 27.5, 11.5, 0xfef08a);
    addZoneTotem(20.5, -48.5, 0, "KHU B", "XE MÁY · BẮC ĐÔNG", "#ca8a04");

    // Khu C — Xe máy Nam-Tây (Cam san hô pastel)
    addZonePad(-20.5, 68.5, 27.5, 9.2, 0xfed7aa);
    addZonePad(-20.5, 83.5, 27.5, 9.2, 0xfed7aa);
    addZoneTotem(-20.5, 62.5, 0, "KHU C", "XE MÁY · NAM TÂY", "#ea580c");

    // Khu D — Xe máy Nam-Đông (Xanh bạc hà pastel)
    addZonePad(20.5, 68.5, 27.5, 9.2, 0xbbf7d0);
    addZonePad(20.5, 83.5, 27.5, 9.2, 0xbbf7d0);
    addZoneTotem(20.5, 62.5, 0, "KHU D", "XE MÁY · NAM ĐÔNG", "#059669");

    // --- 2 KHU TÁCH BIỆT RIÊNG CHO XE HƠI (CÁNH TÂY & CÁNH ĐÔNG) + KHU EV-VIP ---
    // Khu Ô tô 1 — Cánh Tây TTTM (Xanh lam đậm pastel)
    addZonePad(-71.25, -17.5, 13.8, 21.5, 0x93c5fd);
    addZonePad(-71.25, 17.5, 13.8, 21.5, 0x93c5fd);
    addZonePad(-93.75, -17.5, 13.8, 21.5, 0x93c5fd);
    addZonePad(-93.75, 17.5, 13.8, 21.5, 0x93c5fd);
    addZoneTotem(-65.0, 34.5, 0, "KHU Ô TÔ 1", "XE HƠI · CÁNH TÂY", "#1d4ed8");

    // Khu Ô tô 2 — Cánh Đông TTTM (Tím oải hương pastel)
    addZonePad(71.25, -17.5, 13.8, 21.5, 0xddd6fe);
    addZonePad(71.25, 17.5, 13.8, 21.5, 0xddd6fe);
    addZonePad(93.75, -17.5, 13.8, 21.5, 0xddd6fe);
    addZonePad(93.75, 17.5, 13.8, 21.5, 0xddd6fe);
    addZoneTotem(65.0, 34.5, 0, "KHU Ô TÔ 2", "XE HƠI · CÁNH ĐÔNG", "#7c3aed");

    // Khu EV-VIP — 8 ô Ô tô điện & VIP (Cánh Tây Sảnh Chính Nam)
    addZonePad(-19.0, 52.5, 27.2, 7.6, 0x6ee7b7);
    addZoneTotem(-35.2, 53.0, 0, "KHU EV-VIP", "Ô TÔ ĐIỆN · TÂY NAM", "#047857");

    const chargerMat = new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.4 });
    const chargerLedMat = new THREE.MeshStandardMaterial({ color: 0x10b981, emissive: 0x10b981, emissiveIntensity: 1.5 });
    for (let i = 0; i < 8; i++) {
      const ex = -30.5 + i * 3.3;
      const pillar = new THREE.Mesh(new THREE.BoxGeometry(0.45, 1.85, 0.36), chargerMat);
      pillar.position.set(ex, 0.95, 55.6);
      pillar.castShadow = true;
      this._attachDualMaterial(pillar, chargerMat, "ev_fastcharger", true);
      hub.add(pillar);

      const led = new THREE.Mesh(new THREE.BoxGeometry(0.32, 0.45, 0.4), chargerLedMat);
      led.position.set(ex, 1.4, 55.6);
      hub.add(led);
    }

    // Khu EV-MOTO — 20 ô Sạc Xe máy điện (Cánh Đông Sảnh Chính Nam, đối xứng hoàn hảo với Khu EV-VIP!)
    addZonePad(18.1, 52.5, 24.4, 7.6, 0x67e8f9);
    addZoneTotem(35.2, 53.0, 0, "XE MÁY ĐIỆN", "TRẠM SẠC · ĐÔNG NAM", "#0891b2");

    const eMotoLedMat = new THREE.MeshStandardMaterial({ color: 0x06b6d4, emissive: 0x06b6d4, emissiveIntensity: 1.8 });
    for (let i = 0; i < 10; i++) {
      const mx = 8.2 + i * 2.2;
      // 10 trụ sạc đôi xe máy điện đặt dọc trục giữa Z=52.5 (sạc đồng thời cả 2 hàng trước & sau!)
      const post = new THREE.Mesh(new THREE.BoxGeometry(0.32, 1.38, 0.28), chargerMat);
      post.position.set(mx, 0.7, 52.5);
      post.castShadow = true;
      this._attachDualMaterial(post, chargerMat, "ev_moto_charger", true);
      hub.add(post);

      const mLed = new THREE.Mesh(new THREE.BoxGeometry(0.22, 0.36, 0.32), eMotoLedMat);
      mLed.position.set(mx, 1.05, 52.5);
      hub.add(mLed);
    }

    // 4. Vạch kẻ đường đứt nét dọc các đường vòng nội bộ & đường vành đai
    const dashMat = new THREE.MeshBasicMaterial({ color: 0xfef9c3 });
    const addDashedLine = (x1, z1, x2, z2) => {
      const dx = x2 - x1;
      const dz = z2 - z1;
      const len = Math.hypot(dx, dz);
      const count = Math.floor(len / 7.0);
      const angle = Math.atan2(dx, dz);
      for (let i = 0; i < count; i++) {
        const t = (i + 0.5) / count;
        const dash = new THREE.Mesh(new THREE.PlaneGeometry(0.28, 3.2), dashMat);
        dash.rotation.x = -Math.PI / 2;
        dash.rotation.z = -angle;
        dash.position.set(x1 + dx * t, 0.03, z1 + dz * t);
        hub.add(dash);
      }
    };
    addDashedLine(-102, -94, 102, -94);
    addDashedLine(-102, 94, 102, 94);
    addDashedLine(-106, -90, -106, 90);
    addDashedLine(106, -90, 106, 90);
    addDashedLine(-56, -44, 56, -44);
    addDashedLine(-56, 44, 56, 44);
    addDashedLine(-59, -40, -59, 40);
    addDashedLine(59, -40, 59, 40);
    addDashedLine(-52, -69, 52, -69);
    addDashedLine(-82.5, -38, -82.5, 38);
    addDashedLine(82.5, -38, 82.5, 38);

    // 5. 8 CHỐT KIỂM SOÁT ALPR RIÊNG BIỆT — MỖI KHU 1 CHỐT ĐỒNG MÀU (16 Barrier, 16 Camera & 8 Bảng LED đếm ô trống!)
    this._buildGateStructure(hub, -82.5, 36.0, 0,           "CHỐT Ô TÔ 1",     "XE HƠI · CÁNH TÂY",  "CAM-CAR1-IN",   "CAM-CAR1-OUT",   0x1d4ed8, "CAR-1");
    this._buildGateStructure(hub, 82.5,  36.0, 0,           "CHỐT Ô TÔ 2",     "XE HƠI · CÁNH ĐÔNG", "CAM-CAR2-IN",   "CAM-CAR2-OUT",   0x7c3aed, "CAR-2");
    this._buildGateStructure(hub, -38.5, 44.0, -Math.PI / 2,"CHỐT EV-VIP",     "Ô TÔ ĐIỆN · VIP",    "CAM-EV-IN",     "CAM-EV-OUT",     0x047857, "EV-VIP");
    this._buildGateStructure(hub, 38.5,  44.0,  Math.PI / 2,"CHỐT XE MÁY ĐIỆN","TRẠM SẠC · E-BIKE",   "CAM-EVMOTO-IN", "CAM-EVMOTO-OUT", 0x0891b2, "EV-MOTO");
    this._buildGateStructure(hub, -45.5, -69.0,-Math.PI / 2,"CHỐT KHU A",      "XE MÁY · BẮC TÂY",   "CAM-A-IN",      "CAM-A-OUT",      0x0284c7, "ZONE-A");
    this._buildGateStructure(hub, 45.5,  -69.0, Math.PI / 2,"CHỐT KHU B",      "XE MÁY · BẮC ĐÔNG",  "CAM-B-IN",      "CAM-B-OUT",      0xca8a04, "ZONE-B");
    this._buildGateStructure(hub, -45.5, 76.0, -Math.PI / 2,"CHỐT KHU C",      "XE MÁY · NAM TÂY",   "CAM-C-IN",      "CAM-C-OUT",      0xea580c, "ZONE-C");
    this._buildGateStructure(hub, 45.5,  76.0,  Math.PI / 2,"CHỐT KHU D",      "XE MÁY · NAM ĐÔNG",  "CAM-D-IN",      "CAM-D-OUT",      0x059669, "ZONE-D");

    // 6. Cây xanh phong cách Game 3D bao quanh viền khuôn viên & 4 góc quảng trường
    this._buildStylizedTrees(hub);

    this.scene.add(hub);
  }

  /**
   * Dựng 4 cụm Cửa Ra Vào Trung tâm Thương mại (Sảnh Nam, Bắc, Tây, Đông):
   * - Khung sảnh kiến trúc, nền nội thất sáng ấm bên trong, 2 cánh cửa kính trượt tự động có tay nắm
   * - Tự động trượt mở khi nhân vật 3D đi tới gần cửa!
   * - Mái sảnh có cột chống, thảm đỏ đón khách & 2 chậu cây cảnh đối xứng hai bên cửa.
   */
  _buildMallEntrancePortals(parent) {
    const frameMat = new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.45, metalness: 0.4 });
    const goldMat = new THREE.MeshStandardMaterial({ color: 0xd9a05b, roughness: 0.35, metalness: 0.5 });
    const interiorGlowMat = new THREE.MeshBasicMaterial({ color: 0xfef3c7 });
    const doorGlassMat = new THREE.MeshStandardMaterial({
      color: 0x93c5fd,
      roughness: 0.12,
      metalness: 0.2,
      transparent: true,
      opacity: 0.58,
    });
    const carpetMat = new THREE.MeshStandardMaterial({ color: 0xdc4c46, roughness: 0.9 });
    const potMat = new THREE.MeshStandardMaterial({ color: 0xc29b75, roughness: 0.8 });
    const shrubMat = new THREE.MeshStandardMaterial({ color: 0x52b768, roughness: 0.75 });
    const canopyGlassMat = new THREE.MeshStandardMaterial({
      color: 0x7dd3fc,
      roughness: 0.2,
      transparent: true,
      opacity: 0.72,
    });

    const entrances = [
      { pos: [0, 0.12, 30.15],  rotY: 0,           hasOwnCanopy: false, width: 11.4 }, // Sảnh Chính Nam (có sẵn Mall_Entrance_Canopy GLB)
      { pos: [0, 0.12, -30.15], rotY: Math.PI,     hasOwnCanopy: true,  width: 10.4 }, // Sảnh Bắc
      { pos: [-45.15, 0.12, 0], rotY: -Math.PI / 2,hasOwnCanopy: true,  width: 10.4 }, // Sảnh Tây
      { pos: [45.15, 0.12, 0],  rotY: Math.PI / 2, hasOwnCanopy: true,  width: 10.4 }, // Sảnh Đông
    ];

    for (const ent of entrances) {
      const g = new THREE.Group();
      g.position.set(...ent.pos);
      g.rotation.y = ent.rotY;

      const w = ent.width;
      const h = 4.6;
      const doorOpenW = 5.4;

      // 1. Nền ánh sáng vàng ấm bên trong sảnh đón (tạo chiều sâu nhìn xuyên qua cửa kính)
      const interiorBack = new THREE.Mesh(new THREE.PlaneGeometry(w - 0.8, h - 0.4), interiorGlowMat);
      interiorBack.position.set(0, h / 2, 0.08);
      g.add(interiorBack);

      // 2. Khung cổng sảnh kiên cố (2 trụ đứng, dầm trên viền vàng đồng & 2 vách kính cố định hai bên)
      const pillarL = new THREE.Mesh(new THREE.BoxGeometry(0.65, h, 1.0), frameMat);
      pillarL.position.set(-w / 2 + 0.32, h / 2, 0.35);
      pillarL.castShadow = true;
      this._attachDualMaterial(pillarL, frameMat, "mall_door_frame", true);
      g.add(pillarL);

      const pillarR = new THREE.Mesh(new THREE.BoxGeometry(0.65, h, 1.0), frameMat);
      pillarR.position.set(w / 2 - 0.32, h / 2, 0.35);
      pillarR.castShadow = true;
      this._attachDualMaterial(pillarR, frameMat, "mall_door_frame", true);
      g.add(pillarR);

      const lintel = new THREE.Mesh(new THREE.BoxGeometry(w + 0.4, 0.72, 1.15), frameMat);
      lintel.position.set(0, h + 0.12, 0.4);
      lintel.castShadow = true;
      this._attachDualMaterial(lintel, frameMat, "mall_door_frame", true);
      g.add(lintel);

      const goldStrip = new THREE.Mesh(new THREE.BoxGeometry(w + 0.46, 0.14, 1.2), goldMat);
      goldStrip.position.set(0, h + 0.48, 0.42);
      this._attachDualMaterial(goldStrip, goldMat, "mall_trim", false);
      g.add(goldStrip);

      // Kính cố định hai bên cửa trượt
      const sideW = (w - 1.3 - doorOpenW) / 2;
      for (const side of [-1, 1]) {
        const sx = side * (doorOpenW / 2 + sideW / 2);
        const sideGlass = new THREE.Mesh(new THREE.BoxGeometry(sideW, h - 0.3, 0.14), doorGlassMat);
        sideGlass.position.set(sx, (h - 0.3) / 2, 0.45);
        this._attachDualMaterial(sideGlass, doorGlassMat, "glass", true);
        g.add(sideGlass);
      }

      // 3. 2 Cánh cửa kính trượt tự động (trượt ngang theo trục X khi người đi bộ đến gần!)
      const leafW = doorOpenW / 2;
      const leafH = h - 0.55;
      const buildDoorLeaf = (side) => {
        const leaf = new THREE.Group();
        const closedX = side * (leafW / 2);
        leaf.position.set(closedX, leafH / 2, 0.58);

        const glass = new THREE.Mesh(new THREE.BoxGeometry(leafW - 0.08, leafH, 0.1), doorGlassMat);
        this._attachDualMaterial(glass, doorGlassMat, "glass", true);
        leaf.add(glass);

        // Viền chân cửa + tay nắm kim loại
        const botBar = new THREE.Mesh(new THREE.BoxGeometry(leafW - 0.06, 0.24, 0.14), frameMat);
        botBar.position.y = -leafH / 2 + 0.12;
        leaf.add(botBar);

        const handle = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.035, 0.85, 8), goldMat);
        handle.position.set(-side * (leafW / 2 - 0.22), -0.1, 0.09);
        leaf.add(handle);

        g.add(leaf);
        return { leaf, closedX, openX: closedX + side * (leafW * 0.78) };
      };

      const leftDoor = buildDoorLeaf(-1);
      const rightDoor = buildDoorLeaf(1);

      // 4. Mái sảnh kính có 2 cột chống (cho 3 sảnh Bắc / Tây / Đông)
      if (ent.hasOwnCanopy) {
        const canopy = new THREE.Mesh(new THREE.BoxGeometry(w + 2.2, 0.26, 4.6), canopyGlassMat);
        canopy.position.set(0, h + 0.62, 2.5);
        canopy.castShadow = true;
        this._attachDualMaterial(canopy, canopyGlassMat, "glass", true);
        g.add(canopy);

        const canopyRim = new THREE.Mesh(new THREE.BoxGeometry(w + 2.3, 0.3, 0.22), frameMat);
        canopyRim.position.set(0, h + 0.62, 4.78);
        this._attachDualMaterial(canopyRim, frameMat, "mall_door_frame", false);
        g.add(canopyRim);

        for (const cx of [-w / 2 - 0.6, w / 2 + 0.6]) {
          const col = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.18, h + 0.5, 8), frameMat);
          col.position.set(cx, (h + 0.5) / 2, 4.4);
          col.castShadow = true;
          this._attachDualMaterial(col, frameMat, "pole", false);
          g.add(col);
        }
      }

      // 5. Thảm đón khách + 2 bồn cây cảnh xinh xắn đặt hai bên cửa ra vào
      const carpet = new THREE.Mesh(new THREE.PlaneGeometry(doorOpenW + 0.6, 4.4), carpetMat);
      carpet.rotation.x = -Math.PI / 2;
      carpet.position.set(0, 0.03, 2.4);
      this._attachDualMaterial(carpet, carpetMat, "carpet", false);
      g.add(carpet);

      for (const side of [-1, 1]) {
        const px = side * (w / 2 + 1.25);
        const pot = new THREE.Mesh(new THREE.BoxGeometry(1.1, 0.65, 1.1), potMat);
        pot.position.set(px, 0.32, 1.8);
        pot.castShadow = true;
        this._attachDualMaterial(pot, potMat, "planter", true);
        g.add(pot);

        const bush = new THREE.Mesh(new THREE.DodecahedronGeometry(0.68, 1), shrubMat);
        bush.position.set(px, 1.02, 1.8);
        bush.castShadow = true;
        this._attachDualMaterial(bush, shrubMat, "foliage", false);
        g.add(bush);
      }

      parent.add(g);
      this.mallDoors.push({
        worldPos: new THREE.Vector3(...ent.pos),
        leftDoor,
        rightDoor,
        openFactor: 0,
      });
    }
  }

  /**
   * Dựng hệ thống Mái che bãi đỗ xe hiện đại (bán trong suốt để vẫn nhìn rõ ô đỗ & xe bên dưới từ trên cao)
   * phủ đủ cả 7 khu: Khu Ô tô 1, Khu Ô tô 2, Khu EV-VIP và 4 Khu Xe máy A / B / C / D.
   */
  _buildParkingCanopies() {
    const group = new THREE.Group();
    const pillarMat = new THREE.MeshStandardMaterial({ color: 0xf1f5f9, roughness: 0.45, metalness: 0.35 });
    const ribMat = new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.5, metalness: 0.3 });

    const addCanopy = ({ cx, cz, w, d, h = 3.3, roofColor, trimColor, spineAxis = "X", tilt = 0.055, ledColor = null }) => {
      const c = new THREE.Group();
      c.position.set(cx, 0, cz);

      // 1. Trụ thép chống giữa dãy (không chắn lối xe ra vào 2 bên!)
      const colGeo = new THREE.CylinderGeometry(0.13, 0.16, h, 8);
      if (spineAxis === "X") {
        const count = Math.max(2, Math.round(w / 7.5) + 1);
        for (let i = 0; i < count; i++) {
          const px = -w / 2 + 1.8 + (i / Math.max(1, count - 1)) * (w - 3.6);
          const pz = ledColor ? d / 2 - 0.5 : 0; // Khu EV đặt cột sát hàng trụ sạc phía sau
          const col = new THREE.Mesh(colGeo, pillarMat);
          col.position.set(px, h / 2, pz);
          col.castShadow = true;
          this._attachDualMaterial(col, pillarMat, "pole", false);
          c.add(col);
        }
      } else {
        const count = Math.max(2, Math.round(d / 6.8) + 1);
        for (let i = 0; i < count; i++) {
          const pz = -d / 2 + 1.8 + (i / Math.max(1, count - 1)) * (d - 3.6);
          const col = new THREE.Mesh(colGeo, pillarMat);
          col.position.set(0, h / 2, pz);
          col.castShadow = true;
          this._attachDualMaterial(col, pillarMat, "pole", false);
          c.add(col);
        }
      }

      // 2. Khung mái nghiêng nhẹ thoát nước + tấm lợp bán trong suốt đồng màu khu
      const roofPivot = new THREE.Group();
      roofPivot.position.y = h + 0.12;
      if (spineAxis === "X") roofPivot.rotation.x = tilt;
      else roofPivot.rotation.z = tilt;

      const panelMat = new THREE.MeshStandardMaterial({
        color: roofColor,
        roughness: 0.3,
        metalness: 0.15,
        transparent: true,
        opacity: 0.62,
        side: THREE.DoubleSide,
      });
      const panel = new THREE.Mesh(new THREE.BoxGeometry(w, 0.12, d), panelMat);
      panel.castShadow = true;
      panel.receiveShadow = true;
      this._attachDualMaterial(panel, panelMat, "canopy_roof", true);
      roofPivot.add(panel);

      // Thanh viền màu phân khu bao quanh mép mái che
      const trimMat = new THREE.MeshStandardMaterial({ color: trimColor, roughness: 0.45 });
      const frontTrim = new THREE.Mesh(new THREE.BoxGeometry(w + 0.14, 0.24, 0.18), trimMat);
      frontTrim.position.set(0, -0.02, d / 2);
      this._attachDualMaterial(frontTrim, trimMat, "canopy_trim", false);
      roofPivot.add(frontTrim);

      const backTrim = new THREE.Mesh(new THREE.BoxGeometry(w + 0.14, 0.24, 0.18), trimMat);
      backTrim.position.set(0, -0.02, -d / 2);
      this._attachDualMaterial(backTrim, trimMat, "canopy_trim", false);
      roofPivot.add(backTrim);

      const leftTrim = new THREE.Mesh(new THREE.BoxGeometry(0.18, 0.24, d + 0.14), trimMat);
      leftTrim.position.set(-w / 2, -0.02, 0);
      this._attachDualMaterial(leftTrim, trimMat, "canopy_trim", false);
      roofPivot.add(leftTrim);

      const rightTrim = new THREE.Mesh(new THREE.BoxGeometry(0.18, 0.24, d + 0.14), trimMat);
      rightTrim.position.set(w / 2, -0.02, 0);
      this._attachDualMaterial(rightTrim, trimMat, "canopy_trim", false);
      roofPivot.add(rightTrim);

      // Xà gồ ngang tạo họa tiết mái che hiện đại
      if (spineAxis === "X") {
        const ribCount = Math.max(3, Math.floor(w / 5.5));
        for (let i = 1; i < ribCount; i++) {
          const rx = -w / 2 + (i / ribCount) * w;
          const rib = new THREE.Mesh(new THREE.BoxGeometry(0.12, 0.16, d - 0.1), ribMat);
          rib.position.set(rx, -0.08, 0);
          roofPivot.add(rib);
        }
      } else {
        const ribCount = Math.max(3, Math.floor(d / 5.2));
        for (let i = 1; i < ribCount; i++) {
          const rz = -d / 2 + (i / ribCount) * d;
          const rib = new THREE.Mesh(new THREE.BoxGeometry(w - 0.1, 0.16, 0.12), ribMat);
          rib.position.set(0, -0.08, rz);
          roofPivot.add(rib);
        }
      }

      // Dải đèn LED xanh ngọc cho mái che Khu sạc EV-VIP
      if (ledColor) {
        const ledMat = new THREE.MeshStandardMaterial({ color: ledColor, emissive: ledColor, emissiveIntensity: 1.6 });
        const ledBar = new THREE.Mesh(new THREE.BoxGeometry(w - 0.4, 0.1, 0.12), ledMat);
        ledBar.position.set(0, -0.14, -d / 2 + 0.04);
        roofPivot.add(ledBar);
      }

      c.add(roofPivot);
      group.add(c);
    };

    // 1. Mái che Khu Ô tô 1 (Cánh Tây — 4 cụm mái che năng lượng mặt trời)
    for (const cx of [-71.25, -93.75]) {
      for (const cz of [-17.5, 17.5]) {
        addCanopy({ cx, cz, w: 13.0, d: 21.2, h: 3.6, roofColor: 0x93c5fd, trimColor: 0x1d4ed8, spineAxis: "Z", tilt: 0.05 });
      }
    }

    // 2. Mái che Khu Ô tô 2 (Cánh Đông — 4 cụm mái che)
    for (const cx of [71.25, 93.75]) {
      for (const cz of [-17.5, 17.5]) {
        addCanopy({ cx, cz, w: 13.0, d: 21.2, h: 3.6, roofColor: 0xc4b5fd, trimColor: 0x7c3aed, spineAxis: "Z", tilt: -0.05 });
      }
    }

    // 3. Mái che Khu EV-VIP (Tây Sảnh Nam — LED xanh ngọc) & Khu Xe máy điện (Đông Sảnh Nam — LED xanh cyan)
    addCanopy({ cx: -19.0, cz: 52.5, w: 27.0, d: 7.4, h: 3.7, roofColor: 0x6ee7b7, trimColor: 0x047857, spineAxis: "X", tilt: 0.055, ledColor: 0x10b981 });
    addCanopy({ cx: 18.1,  cz: 52.5, w: 24.4, d: 7.4, h: 3.2, roofColor: 0x67e8f9, trimColor: 0x0891b2, spineAxis: "X", tilt: 0.055, ledColor: 0x06b6d4 });

    // 4. Mái che 4 Khu Xe máy (Khu A, B Phía Bắc · Khu C, D Phía Nam)
    for (const cz of [-56.5, -81.5]) {
      addCanopy({ cx: -20.5, cz, w: 27.2, d: 11.0, h: 3.05, roofColor: 0x7dd3fc, trimColor: 0x0284c7, spineAxis: "X", tilt: -0.05 });
      addCanopy({ cx: 20.5,  cz, w: 27.2, d: 11.0, h: 3.05, roofColor: 0xfde047, trimColor: 0xca8a04, spineAxis: "X", tilt: -0.05 });
    }
    for (const cz of [68.5, 83.5]) {
      addCanopy({ cx: -20.5, cz, w: 27.2, d: 9.0, h: 3.05, roofColor: 0xfdba74, trimColor: 0xea580c, spineAxis: "X", tilt: 0.05 });
      addCanopy({ cx: 20.5,  cz, w: 27.2, d: 9.0, h: 3.05, roofColor: 0x86efac, trimColor: 0x059669, spineAxis: "X", tilt: 0.05 });
    }

    this.canopyGroup = group;
    this.canopyGroup.visible = this.showCanopies;
    this.scene.add(group);
  }

  setShowCanopies(enabled) {
    this.showCanopies = Boolean(enabled);
    if (this.canopyGroup) this.canopyGroup.visible = this.showCanopies;
  }

  /** Dựng cụm 1 Chốt ALPR riêng cho từng khu: Chòi bảo vệ, mái che đồng màu, 2 Barrier, 2 Camera, biển 2 mặt & Bảng LED đếm ô trống */
  _buildGateStructure(parent, gx, gz, rotY, title, subtitle, inKey, outKey, accentHex = 0x2563eb, zoneCode = null) {
    const g = new THREE.Group();
    g.position.set(gx, 0, gz);
    g.rotation.y = rotY;

    const hexStr = `#${accentHex.toString(16).padStart(6, "0")}`;
    const boothMat = new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.6 });
    const boothRoofMat = new THREE.MeshStandardMaterial({ color: accentHex, roughness: 0.45 });
    const boothGlassMat = new THREE.MeshStandardMaterial({ color: 0x93c5fd, transparent: true, opacity: 0.72, roughness: 0.15 });

    // Chòi bảo vệ gọn đẹp đặt giữa 2 làn VÀO / RA (X=0)
    const booth = new THREE.Mesh(new THREE.BoxGeometry(1.75, 2.6, 3.2), boothMat);
    booth.position.set(0, 1.3, 0);
    booth.castShadow = true;
    this._attachDualMaterial(booth, boothMat, "guardbooth", true);
    g.add(booth);

    const glass = new THREE.Mesh(new THREE.BoxGeometry(1.82, 1.05, 2.4), boothGlassMat);
    glass.position.set(0, 1.75, 0);
    this._attachDualMaterial(glass, boothGlassMat, "glass", false);
    g.add(glass);

    const roof = new THREE.Mesh(new THREE.BoxGeometry(9.2, 0.34, 4.0), boothRoofMat);
    roof.position.set(0, 4.15, 0);
    roof.castShadow = true;
    this._attachDualMaterial(roof, boothRoofMat, "gate_canopy", true);
    g.add(roof);

    for (const px of [-4.3, 4.3]) {
      const col = new THREE.Mesh(new THREE.CylinderGeometry(0.15, 0.17, 4.05, 8), boothMat);
      col.position.set(px, 2.02, 0);
      this._attachDualMaterial(col, boothMat, "pole", false);
      g.add(col);
    }

    const sign = this._createSignBoard(title, subtitle, hexStr, "#ffffff", 7.8, 1.85);
    sign.position.set(0, 5.15, 0);
    g.add(sign);

    // Bảng LED điện tử đếm số ô trống thực tế gắn ngay trên mái chốt (cập nhật tự động mỗi khi có xe ra/vào!)
    if (zoneCode) {
      const led = createZoneLedCounter(title);
      led.group.position.set(0, 6.75, 0);
      g.add(led.group);
      this.zoneLedCounters[zoneCode] = led;
    }

    // 2 Thanh chắn Barrier 3D xoay nâng hạ (Làn VÀO bên trái X=-2.5, Làn RA bên phải X=+2.5)
    const cabMat = new THREE.MeshStandardMaterial({ color: 0xf59e0b, roughness: 0.45 });
    const armMat = new THREE.MeshStandardMaterial({ color: 0xef4444, roughness: 0.4 });
    const stripeMat = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.4 });
    const stopMat = new THREE.MeshBasicMaterial({ color: 0xffffff });

    const makeBarrier = (cabX, armDir, gateKey, stopZ) => {
      const cab = new THREE.Mesh(new THREE.BoxGeometry(0.54, 1.08, 0.54), cabMat);
      cab.position.set(cabX, 0.54, 0);
      cab.castShadow = true;
      this._attachDualMaterial(cab, cabMat, "barrier_cabinet", true);
      g.add(cab);

      const pivot = new THREE.Group();
      pivot.position.set(cabX, 0.9, 0);
      const armLen = 2.85;
      const arm = new THREE.Mesh(new THREE.BoxGeometry(armLen, 0.13, 0.11), armMat);
      arm.position.set(armDir * (armLen / 2), 0, 0);
      this._attachDualMaterial(arm, armMat, "barrier_arm", true);
      pivot.add(arm);

      for (const frac of [0.25, 0.55, 0.82]) {
        const stripe = new THREE.Mesh(new THREE.BoxGeometry(0.36, 0.14, 0.12), stripeMat);
        stripe.position.set(armDir * armLen * frac, 0, 0);
        pivot.add(stripe);
      }

      pivot.userData.baseRot = pivot.rotation.clone();
      pivot.userData.openSign = armDir;
      this.realBarriers[gateKey] = pivot;
      g.add(pivot);

      const stopLine = new THREE.Mesh(new THREE.PlaneGeometry(2.7, 0.4), stopMat);
      stopLine.rotation.x = -Math.PI / 2;
      stopLine.position.set(cabX + armDir * 1.45, 0.04, stopZ);
      g.add(stopLine);

      const camPole = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.08, 2.5, 8), new THREE.MeshStandardMaterial({ color: 0x334155 }));
      camPole.position.set(cabX, 1.25, stopZ * 0.72);
      g.add(camPole);
      const camHead = new THREE.Mesh(new THREE.BoxGeometry(0.28, 0.22, 0.42), new THREE.MeshStandardMaterial({ color: 0xf8fafc }));
      camHead.position.set(cabX, 2.55, stopZ * 0.72);
      g.add(camHead);
    };

    makeBarrier(-4.0, 1, inKey, 2.2);
    makeBarrier(4.0, -1, outKey, -2.2);

    parent.add(g);
  }

  /** Trồng các cụm cây xanh bóng tròn phong cách Game 3D dọc viền khuôn viên & quanh quảng trường */
  _buildStylizedTrees(parent) {
    const trunkMat = new THREE.MeshStandardMaterial({ color: 0x8b5a2b, roughness: 0.85 });
    const leafMat1 = new THREE.MeshStandardMaterial({ color: 0x4ead5b, roughness: 0.75 });
    const leafMat2 = new THREE.MeshStandardMaterial({ color: 0x67c268, roughness: 0.75 });

    const treeSpots = [
      // 4 góc quảng trường TTTM
      [-49, -35], [49, -35], [-49, 35], [49, 35],
      [-37, 35], [37, 35], [-37, -35], [37, -35],
      // 4 góc giữa các khu đỗ xe A / B / C / D
      [-50, -52], [50, -52], [-50, -86], [50, -86],
      [-50, 52], [50, 52], [-50, 86], [50, 86],
      [-65, -37], [-98, -37], [-65, 37], [-98, 37],
      [65, -37], [98, -37], [65, 37], [98, 37],
      // Viền công viên phía ngoài
      [-115, -80], [-115, -45], [-115, 45], [-115, 80],
      [115, -80], [115, -45], [115, 45], [115, 80],
      [-75, -103], [-35, -103], [35, -103], [75, -103],
      [-75, 103], [-35, 103], [35, 103], [75, 103],
    ];

    for (let i = 0; i < treeSpots.length; i++) {
      const [tx, tz] = treeSpots[i];
      const t = new THREE.Group();
      const scale = 0.88 + (i % 3) * 0.16;

      const trunk = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.38, 2.4, 7), trunkMat);
      trunk.position.y = 1.2;
      trunk.castShadow = true;
      this._attachDualMaterial(trunk, trunkMat, "tree_trunk", false);
      t.add(trunk);

      const canopy1 = new THREE.Mesh(new THREE.DodecahedronGeometry(2.1 * scale, 1), i % 2 === 0 ? leafMat1 : leafMat2);
      canopy1.position.set(0, 3.6 * scale, 0);
      canopy1.castShadow = true;
      this._attachDualMaterial(canopy1, canopy1.material, "foliage", false);
      t.add(canopy1);

      const canopy2 = new THREE.Mesh(new THREE.DodecahedronGeometry(1.4 * scale, 1), leafMat2);
      canopy2.position.set(0.9 * scale, 4.4 * scale, 0.4 * scale);
      this._attachDualMaterial(canopy2, leafMat2, "foliage", false);
      t.add(canopy2);

      t.position.set(tx, 0, tz);
      parent.add(t);
    }
  }

  /**
   * Dựng 4 đại lộ làn đường đi bộ an toàn nối thẳng từ Khu A, B, C, D & EV-VIP vào 4 cửa TTTM
   * kèm 8 nhân vật 3D có đủ khớp tay-chân-giày-tóc-balo bước đi tự nhiên!
   */
  _buildPedestrianAvenues() {
    const group = new THREE.Group();
    const laneMat = new THREE.MeshStandardMaterial({
      color: 0x10b981,
      emissive: 0x059669,
      emissiveIntensity: 0.18,
      roughness: 0.78,
      transparent: true,
      opacity: 0.9,
    });
    const borderMat = new THREE.MeshBasicMaterial({ color: 0xf8fafc });
    const zebraMat = new THREE.MeshBasicMaterial({ color: 0xfef08a });
    const postMat = new THREE.MeshStandardMaterial({ color: 0xfacc15, roughness: 0.5 });

    const addWalkway = (x1, z1, x2, z2, width = 3.2, isZebra = false) => {
      const dx = x2 - x1;
      const dz = z2 - z1;
      const len = Math.hypot(dx, dz);
      const cx = (x1 + x2) / 2;
      const cz = (z1 + z2) / 2;
      const angle = Math.atan2(dx, dz);

      const seg = new THREE.Group();
      seg.position.set(cx, 0.055, cz);
      seg.rotation.y = angle;

      const base = new THREE.Mesh(new THREE.PlaneGeometry(width, len), laneMat);
      base.rotation.x = -Math.PI / 2;
      seg.add(base);

      for (const side of [-1, 1]) {
        const b = new THREE.Mesh(new THREE.PlaneGeometry(0.16, len), borderMat);
        b.rotation.x = -Math.PI / 2;
        b.position.set(side * (width / 2 - 0.1), 0.008, 0);
        seg.add(b);
      }

      if (isZebra) {
        const count = Math.max(4, Math.floor(len / 1.1));
        for (let i = 0; i < count; i++) {
          const zOff = -len / 2 + (i + 0.5) * (len / count);
          const bar = new THREE.Mesh(new THREE.PlaneGeometry(width - 0.5, 0.45), zebraMat);
          bar.rotation.x = -Math.PI / 2;
          bar.position.set(0, 0.014, zOff);
          seg.add(bar);
        }
      }
      group.add(seg);
    };

    // 4 đại lộ đi bộ trực tiếp từ 5 khu đỗ xe thẳng vào 4 sảnh TTTM (quãng đường cực ngắn!)
    // 1. Trục Nam (Khu D + Khu EV-VIP -> Sảnh Chính Nam)
    addWalkway(0, 89.5, 0, 48.0, 4.2, false);
    addWalkway(0, 48.0, 0, 38.0, 4.8, true);  // Vạch ngựa vằn cắt qua đường vòng Nam
    // 2. Trục Bắc (Khu A -> Sảnh Bắc)
    addWalkway(0, -89.5, 0, -48.0, 4.2, false);
    addWalkway(0, -48.0, 0, -38.0, 4.8, true);
    // 3. Trục Tây (Khu B -> Sảnh Tây)
    addWalkway(-101.5, 0, -63.0, 0, 4.2, false);
    addWalkway(-63.0, 0, -53.0, 0, 4.8, true);
    // 4. Trục Đông (Khu C -> Sảnh Đông)
    addWalkway(101.5, 0, 63.0, 0, 4.2, false);
    addWalkway(63.0, 0, 53.0, 0, 4.8, true);

    // Cọc tiêu bảo vệ tại 4 cửa sảnh
    const bollardGeo = new THREE.CylinderGeometry(0.09, 0.1, 0.8, 8);
    const bollardCoords = [
      [-2.8, 38.2], [2.8, 38.2], [-2.8, 48.0], [2.8, 48.0],
      [-2.8, -38.2], [2.8, -38.2], [-2.8, -48.0], [2.8, -48.0],
      [-53.2, -2.8], [-53.2, 2.8], [53.2, -2.8], [53.2, 2.8],
    ];
    for (const [bx, bz] of bollardCoords) {
      const p = new THREE.Mesh(bollardGeo, postMat);
      p.position.set(bx, 0.4, bz);
      this._attachDualMaterial(p, postMat, "bollard", false);
      group.add(p);
    }

    // 8 nhân vật người đi bộ 3D đầy đủ tay-chân-giày-tóc-mắt-balo đi dọc 4 trục vào TTTM
    const walkerSpecs = [
      { start: [-1.1, 0.08, 84],  end: [-1.1, 0.14, 34],  speed: 1.6, phase: 0.15, shirt: 0x4ea8de, pants: 0x3b4d6b, hair: 0x4a3525, shoe: 0xf43f5e, bag: 0xfbbf24 },
      { start: [1.1, 0.14, 34],   end: [1.1, 0.08, 84],   speed: 1.45, phase: 0.55, shirt: 0xf47265, pants: 0x2d3748, hair: 0xd9a05b, shoe: 0xf8fafc, bag: 0x38bdf8 },
      { start: [-1.1, 0.08, -84], end: [-1.1, 0.14, -34], speed: 1.5, phase: 0.25, shirt: 0xf7c948, pants: 0x475569, hair: 0x2b2118, shoe: 0x22c55e, bag: null },
      { start: [1.1, 0.14, -34],  end: [1.1, 0.08, -84],  speed: 1.35, phase: 0.72, shirt: 0xa88beb, pants: 0x334155, hair: 0x6b3e26, shoe: 0xfb923c, bag: 0xec87c0 },
      { start: [-96, 0.08, -1.1], end: [-49, 0.14, -1.1], speed: 1.4, phase: 0.2,  shirt: 0x52c48c, pants: 0x3f4e63, hair: 0xc68642, shoe: 0xfef08a, bag: 0x60a5fa },
      { start: [-49, 0.14, 1.1],  end: [-96, 0.08, 1.1],  speed: 1.3, phase: 0.65, shirt: 0xf59e56, pants: 0x2c3e50, hair: 0x1e293b, shoe: 0xf43f5e, bag: null },
      { start: [96, 0.08, 1.1],   end: [49, 0.14, 1.1],   speed: 1.5, phase: 0.35, shirt: 0xec87c0, pants: 0x3b4d6b, hair: 0x5c3a21, shoe: 0x38bdf8, bag: 0xfde047 },
      { start: [49, 0.14, -1.1],  end: [96, 0.08, -1.1],  speed: 1.4, phase: 0.8,  shirt: 0x38bdf8, pants: 0x334155, hair: 0x1e293b, shoe: 0x22c55e, bag: 0xf47265 },
    ];

    for (const spec of walkerSpecs) {
      const built = this._createArticulatedWalker(spec);
      const startVec = new THREE.Vector3(...spec.start);
      const endVec = new THREE.Vector3(...spec.end);
      built.mesh.position.lerpVectors(startVec, endVec, spec.phase);
      built.mesh.lookAt(endVec);

      group.add(built.mesh);
      this.pedestrianWalkers.push({
        ...built,
        start: startVec,
        end: endVec,
        t: spec.phase,
        dir: 1,
        speed: spec.speed,
        walkPhase: spec.phase * 12,
      });
    }

    this.pedestrianGroup = group;
    this.scene.add(group);
  }

  /** Tạo nhân vật 3D đầy đủ tay-chân-giày-tóc-mắt-balo + ô che mưa (dùng chung cho người đi bộ & chủ xe xuống xe!) */
  _createArticulatedWalker(spec = {}) {
    const person = new THREE.Group();
    const skinMat = new THREE.MeshStandardMaterial({ color: spec.skin ?? 0xfde0c5, roughness: 0.55 });
    const shirtMat = new THREE.MeshStandardMaterial({ color: spec.shirt ?? 0x3b82f6, roughness: 0.65 });
    const pantsMat = new THREE.MeshStandardMaterial({ color: spec.pants ?? 0x334155, roughness: 0.75 });
    const shoeMat = new THREE.MeshStandardMaterial({ color: spec.shoe ?? 0xf8fafc, roughness: 0.6 });
    const hairMat = new THREE.MeshStandardMaterial({ color: spec.hair ?? 0x2b2118, roughness: 0.7 });
    const eyeMat = new THREE.MeshBasicMaterial({ color: 0x1e293b });

    const torso = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.56, 0.26), shirtMat);
    torso.position.set(0, 1.08, 0);
    torso.castShadow = true;
    this._attachDualMaterial(torso, shirtMat, "walker", true);
    person.add(torso);

    if (spec.bag) {
      const bagMat = new THREE.MeshStandardMaterial({ color: spec.bag, roughness: 0.65 });
      const bag = new THREE.Mesh(new THREE.BoxGeometry(0.32, 0.38, 0.16), bagMat);
      bag.position.set(0, 1.08, -0.2);
      this._attachDualMaterial(bag, bagMat, "walker", true);
      person.add(bag);
    }

    const headGroup = new THREE.Group();
    headGroup.position.set(0, 1.56, 0);
    const head = new THREE.Mesh(new THREE.SphereGeometry(0.18, 12, 12), skinMat);
    head.castShadow = true;
    this._attachDualMaterial(head, skinMat, "walker", false);
    headGroup.add(head);

    const hair = new THREE.Mesh(new THREE.SphereGeometry(0.19, 12, 10, 0, Math.PI * 2, 0, Math.PI * 0.58), hairMat);
    hair.position.set(0, 0.02, -0.02);
    hair.rotation.x = -0.25;
    this._attachDualMaterial(hair, hairMat, "walker", false);
    headGroup.add(hair);

    for (const ex of [-0.06, 0.06]) {
      const eye = new THREE.Mesh(new THREE.SphereGeometry(0.024, 6, 6), eyeMat);
      eye.position.set(ex, 0.02, 0.165);
      headGroup.add(eye);
    }
    person.add(headGroup);

    const makeArm = (side) => {
      const pivot = new THREE.Group();
      pivot.position.set(side * 0.28, 1.32, 0);
      const sleeve = new THREE.Mesh(new THREE.CylinderGeometry(0.068, 0.06, 0.24, 8), shirtMat);
      sleeve.position.y = -0.11;
      this._attachDualMaterial(sleeve, shirtMat, "walker", false);
      pivot.add(sleeve);
      const forearm = new THREE.Mesh(new THREE.CylinderGeometry(0.056, 0.048, 0.26, 8), skinMat);
      forearm.position.y = -0.34;
      this._attachDualMaterial(forearm, skinMat, "walker", false);
      pivot.add(forearm);
      const hand = new THREE.Mesh(new THREE.SphereGeometry(0.055, 8, 8), skinMat);
      hand.position.y = -0.49;
      this._attachDualMaterial(hand, skinMat, "walker", false);
      pivot.add(hand);
      return pivot;
    };

    const makeLeg = (side) => {
      const pivot = new THREE.Group();
      pivot.position.set(side * 0.11, 0.8, 0);
      const leg = new THREE.Mesh(new THREE.CylinderGeometry(0.082, 0.068, 0.68, 8), pantsMat);
      leg.position.y = -0.34;
      leg.castShadow = true;
      this._attachDualMaterial(leg, pantsMat, "walker", false);
      pivot.add(leg);
      const shoe = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.11, 0.24), shoeMat);
      shoe.position.set(0, -0.73, 0.045);
      this._attachDualMaterial(shoe, shoeMat, "walker", false);
      pivot.add(shoe);
      return pivot;
    };

    const leftArm = makeArm(-1);
    const rightArm = makeArm(1);
    const leftLeg = makeLeg(-1);
    const rightLeg = makeLeg(1);
    person.add(leftArm, rightArm, leftLeg, rightLeg);

    const umbrella = attachWalkerUmbrella(this, person, spec.shirt ?? 0x3b82f6);
    umbrella.visible = this.weatherMode === "RAIN";
    return { mesh: person, leftArm, rightArm, leftLeg, rightLeg, umbrella };
  }

  /**
   * Tính tuyến đường đi bộ tự nhiên từ sát cửa xe/xe máy -> làn đi bộ xanh -> vạch ngựa vằn -> cửa kính trượt TTTM gần nhất!
   */
  _buildWalkToMallWaypoints(slot, lateralSign = 1) {
    const x = slot.pos_x;
    const z = slot.pos_z;
    const y = 0.08;
    const zone = slot.zone_code || "";
    const isMoto = slot.vehicle_type_allowed === "MOTORBIKE" || slot.vehicle_type_allowed === "E_MOTORBIKE";
    const stepOff = isMoto ? 0.95 : 1.45;
    const rot = slot.rot_y || 0;
    const doorX = x + Math.cos(rot) * stepOff * lateralSign;
    const doorZ = z - Math.sin(rot) * stepOff * lateralSign;

    const pts = [];
    this._pushPt(pts, doorX, y, doorZ);

    if (zone === "EV-VIP" || zone === "EV-MOTO") {
      // Sảnh Nam ngay phía trước!
      const laneX = x < 0 ? -1.0 : 1.0;
      this._pushPt(pts, doorX, y, 47.0);
      this._pushPt(pts, laneX, y, 47.0);
      this._pushPt(pts, laneX, 0.12, 36.5);
      this._pushPt(pts, 0, 0.16, 30.2);
      this._pushPt(pts, 0, 0.16, 26.2); // Bước vào bên trong Sảnh Nam TTTM
    } else if (zone === "ZONE-C" || zone === "ZONE-D") {
      const laneX = x < 0 ? -1.0 : 1.0;
      const aisleZ = z > 76 ? 76.0 : 61.5;
      this._pushPt(pts, doorX, y, aisleZ);
      this._pushPt(pts, laneX, y, aisleZ);
      this._pushPt(pts, laneX, y, 47.0);
      this._pushPt(pts, laneX, 0.12, 36.5);
      this._pushPt(pts, 0, 0.16, 30.2);
      this._pushPt(pts, 0, 0.16, 26.2);
    } else if (zone === "ZONE-A" || zone === "ZONE-B") {
      const laneX = x < 0 ? -1.0 : 1.0;
      const aisleZ = z < -70 ? -69.0 : -47.0;
      this._pushPt(pts, doorX, y, aisleZ);
      this._pushPt(pts, laneX, y, aisleZ);
      this._pushPt(pts, laneX, y, -47.0);
      this._pushPt(pts, laneX, 0.12, -36.5);
      this._pushPt(pts, 0, 0.16, -30.2);
      this._pushPt(pts, 0, 0.16, -26.2); // Bước vào bên trong Sảnh Bắc TTTM
    } else if (zone === "CAR-1") {
      // Khu Ô tô Cánh Tây -> Trục đi bộ Tây -> Cửa Sảnh Tây TTTM
      const laneZ = z < 0 ? -1.0 : 1.0;
      const aisleX = x < -82.5 ? -82.5 : -62.5;
      this._pushPt(pts, aisleX, y, doorZ);
      this._pushPt(pts, aisleX, y, laneZ);
      this._pushPt(pts, -62.5, y, laneZ);
      this._pushPt(pts, -51.0, 0.12, laneZ);
      this._pushPt(pts, -45.2, 0.16, 0);
      this._pushPt(pts, -41.2, 0.16, 0); // Bước vào bên trong Sảnh Tây TTTM
    } else {
      // Khu Ô tô Cánh Đông (CAR-2) -> Trục đi bộ Đông -> Cửa Sảnh Đông TTTM
      const laneZ = z < 0 ? -1.0 : 1.0;
      const aisleX = x > 82.5 ? 82.5 : 62.5;
      this._pushPt(pts, aisleX, y, doorZ);
      this._pushPt(pts, aisleX, y, laneZ);
      this._pushPt(pts, 62.5, y, laneZ);
      this._pushPt(pts, 51.0, 0.12, laneZ);
      this._pushPt(pts, 45.2, 0.16, 0);
      this._pushPt(pts, 41.2, 0.16, 0); // Bước vào bên trong Sảnh Đông TTTM
    }
    return pts;
  }

  /** Sau khi xe đỗ xong: người lái (và hành khách nếu có) bước xuống xe & đi bộ vào cửa kính trượt TTTM! */
  _spawnDriverWalkToMall(slot, profile = null, followCamera = false) {
    if (!slot) return;
    const p = profile || { shirt: 0x3b82f6, pants: 0x334155, hair: 0x2b2118, skin: 0xfde0c5, shoe: 0xf8fafc, bag: null };
    const spawnOne = (spec, latSign, speed, startDelay = 0, shouldFollow = false) => {
      const waypoints = this._buildWalkToMallWaypoints(slot, latSign);
      if (waypoints.length < 2) return null;
      const built = this._createArticulatedWalker(spec);
      built.mesh.position.copy(waypoints[0]);
      built.mesh.lookAt(waypoints[1].x, waypoints[0].y, waypoints[1].z);
      built.mesh.visible = startDelay <= 0;
      this.scene.add(built.mesh);

      const dw = {
        ...built,
        waypoints,
        wpIndex: 1,
        speed,
        walkPhase: Math.random() * 6,
        delayLeft: startDelay,
        onArrive: null,
      };
      this.dynamicWalkers.push(dw);
      if (shouldFollow && this.autoFollowVehicle && !this.driverPovEnabled && !this.userDraggingCamera) {
        this.followSlotId = null;
        this.followWalker = dw;
      }
      return dw;
    };

    // Chủ xe bước ra cửa lái (+1) đi thẳng vào TTTM
    spawnOne(
      { shirt: p.shirt, pants: p.pants, hair: p.hair, skin: p.skin, shoe: p.shoe, bag: p.bag },
      1,
      6.8,
      0.15,
      followCamera
    );

    // Nếu ô tô có hành khách ngồi ghế phụ -> bước ra cửa phụ (-1) đi cùng vào TTTM!
    if (p.hasPassenger && p.passShirt) {
      spawnOne(
        { shirt: p.passShirt, pants: p.passPants || 0x334155, hair: p.passHair || 0x4a3525, skin: p.passSkin || 0xfde0c5, shoe: 0xf8fafc, bag: 0xfbbf24 },
        -1,
        6.4,
        0.55,
        false
      );
    }
  }

  /** Khi Check-out: Chủ xe đi bộ từ sảnh TTTM quay trở lại cửa xe -> lên ngồi ghế lái rồi mới đánh xe ra! */
  _spawnDriverReturnFromMall(slot, v) {
    const rig = v?.mesh?.userData?.rig;
    const p = rig?.occupantProfile || { shirt: 0x3b82f6, pants: 0x334155, hair: 0x2b2118, skin: 0xfde0c5, shoe: 0xf8fafc, bag: null };
    const forwardPts = this._buildWalkToMallWaypoints(slot, 1);
    const reversePts = forwardPts.slice().reverse();
    // Lấy tối đa ~20m cuối hướng từ cửa TTTM / làn đi bộ quay lại đúng cửa xe để trải nghiệm nhanh mượt (~2 giây)
    const trimmed = [reversePts[reversePts.length - 1].clone()];
    let accum = 0;
    for (let i = reversePts.length - 2; i >= 0; i--) {
      const seg = reversePts[i].distanceTo(reversePts[i + 1]);
      if (accum + seg >= 18.0) {
        const remain = Math.max(0.5, 18.0 - accum);
        const dir = new THREE.Vector3().subVectors(reversePts[i], reversePts[i + 1]).normalize();
        trimmed.unshift(reversePts[i + 1].clone().addScaledVector(dir, remain));
        break;
      }
      trimmed.unshift(reversePts[i].clone());
      accum += seg;
    }

    const built = this._createArticulatedWalker({
      shirt: p.shirt,
      pants: p.pants,
      hair: p.hair,
      skin: p.skin,
      shoe: p.shoe,
      bag: p.bag,
    });
    built.mesh.position.copy(trimmed[0]);
    if (trimmed.length > 1) built.mesh.lookAt(trimmed[1].x, trimmed[0].y, trimmed[1].z);
    this.scene.add(built.mesh);

    v.waitingForDriver = true;
    const dw = {
      ...built,
      waypoints: trimmed,
      wpIndex: 1,
      speed: 9.8,
      walkPhase: 0,
      delayLeft: 0,
      onArrive: () => {
        if (rig?.occupantGroup) rig.occupantGroup.visible = true;
        v.waitingForDriver = false;
      },
    };
    this.dynamicWalkers.push(dw);
  }

  /** Dòng xe chạy bên ngoài đường bao đại lộ xung quanh khu phức hợp */
  _buildAmbientPerimeterTraffic() {
    const routes = [
      { start: [-122, 0.08, 122], end: [122, 0.08, 122],   speed: 12.0, t: 0.15, type: "CAR" },
      { start: [122, 0.08, 127],  end: [-122, 0.08, 127],  speed: 11.0, t: 0.6,  type: "MOTORBIKE" },
      { start: [132, 0.08, 115],  end: [132, 0.08, -115],  speed: 10.5, t: 0.3,  type: "CAR" },
      { start: [-132, 0.08, -115],end: [-132, 0.08, 115],  speed: 10.0, t: 0.75, type: "CAR" },
    ];
    for (const r of routes) {
      const mesh = this._buildVehicleMesh(r.type, "");
      const s = new THREE.Vector3(...r.start);
      const e = new THREE.Vector3(...r.end);
      mesh.position.lerpVectors(s, e, r.t);
      mesh.rotation.order = "YXZ";
      mesh.rotation.set(0, Math.atan2(e.x - s.x, e.z - s.z), 0);
      this.scene.add(mesh);
      this.ambientTraffic.push({ mesh, start: s, end: e, speed: r.speed, t: r.t });
    }
  }

  setShowPedestrianLanes(enabled) {
    this.showPedestrianLanes = enabled;
    if (this.pedestrianGroup) this.pedestrianGroup.visible = enabled;
  }

  /** Chuyển góc nhìn sang Toàn khuôn viên / TTTM / Khu A / Khu B / Khu C / Khu D / Khu EV-VIP */
  setFloorView(mode, moveCamera = true) {
    this.activeZoneFilter = mode;
    if (moveCamera) {
      this.followSlotId = null;
      const preset = CAMERA_PRESETS[mode] || CAMERA_PRESETS.ALL;
      this.camera.position.set(...preset.pos);
      this.controls.target.set(...preset.target);
      this.controls.update();
    }
  }

  _updateCctvCameraPose(camKey) {
    const cam = CCTV_CAMERAS[camKey];
    if (!cam || !this.cctvCamera) return;
    this.cctvCamera.position.set(...cam.pos);
    this.cctvCamera.lookAt(...cam.target);
  }

  setCctvView(camKey, syncGateDropdown = true) {
    const cam = CCTV_CAMERAS[camKey];
    if (!cam) return;
    this.activeCctvKey = camKey;
    this._lastCctvBarrierState = null;
    this._updateCctvCameraPose(camKey);
    this.onCctvChange({
      active: true,
      camKey,
      label: cam.label,
      gateCode: syncGateDropdown ? cam.gateCode : null,
    });
  }

  setCctvMonitorEnabled(enabled) {
    this.cctvMonitorEnabled = Boolean(enabled && this.cctvCanvas);
  }

  setCctvAutoSwitch(enabled) {
    this.cctvAutoSwitch = Boolean(enabled);
  }

  setAutoFollow(enabled) {
    this.autoFollowVehicle = enabled;
    if (!enabled) {
      this.followSlotId = null;
      this.followWalker = null;
      this.forceFollowExit = false;
    }
  }

  /** Ép camera 3D lia mượt tới & bám theo xe đang rời bãi (kể cả khi vừa tắt autoFollow sau giờ cao điểm) */
  trackExitingSlot(slotId) {
    if (this.driverPovEnabled || slotId == null) return;
    this.followWalker = null;
    this.followSlotId = slotId;
    this.forceFollowExit = true;
    this.userDraggingCamera = false;
  }

  /** Tính vị trí camera bám theo phía mặt ngoài khu vực để tòa TTTM ở giữa KHÔNG bao giờ che khuất xe */
  _computeFollowCameraPos(p) {
    if (p.z < -25) {
      // Khu A / B phía Bắc -> nhìn từ phía Bắc vào
      return new THREE.Vector3(p.x + (p.x >= 0 ? 18 : -18), p.y + 24, p.z - 28);
    }
    if (p.x < -45) {
      // Khu Ô tô 1 phía Tây -> nhìn từ phía Tây vào
      return new THREE.Vector3(p.x - 28, p.y + 24, p.z + (p.z >= 0 ? 18 : -18));
    }
    if (p.x > 45) {
      // Khu Ô tô 2 phía Đông -> nhìn từ phía Đông vào
      return new THREE.Vector3(p.x + 28, p.y + 24, p.z + (p.z >= 0 ? 18 : -18));
    }
    // Khu EV-VIP, EV-MOTO, Khu C / D phía Nam -> nhìn từ phía Nam vào
    return new THREE.Vector3(p.x + (p.x >= 0 ? 18 : -18), p.y + 24, p.z + 28);
  }

  /** Đồng bộ 268 ô đỗ từ Backend Database lên bản đồ 3D */
  syncSlots(slots) {
    for (const slot of slots) {
      let entry = this.slotMeshes.get(slot.id);
      if (!entry) {
        const group = new THREE.Group();
        const isMoto = slot.vehicle_type_allowed === "MOTORBIKE" || slot.vehicle_type_allowed === "E_MOTORBIKE";
        const padGeo = isMoto ? this._motoPadGeo : this._carPadGeo;

        const padMat = new THREE.MeshBasicMaterial({
          color: STATUS_COLORS[slot.status] || STATUS_COLORS.AVAILABLE,
          transparent: true,
          opacity: slot.status === "OCCUPIED" ? 0.58 : 0.28,
          side: THREE.DoubleSide,
          polygonOffset: true,
          polygonOffsetFactor: -2,
        });
        const pad = new THREE.Mesh(padGeo, padMat);
        pad.rotation.x = -Math.PI / 2;
        pad.position.y = 0.04;
        pad.userData = { slotId: slot.id };
        group.add(pad);

        // Khung viền sơn trắng sắc nét quanh ô đỗ
        const borderGeo = new THREE.EdgesGeometry(padGeo);
        const borderLine = new THREE.LineSegments(borderGeo, new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.72 }));
        borderLine.rotation.x = -Math.PI / 2;
        borderLine.position.y = 0.048;
        group.add(borderLine);

        let beaconMat = null;
        if (!isMoto) {
          beaconMat = new THREE.MeshStandardMaterial({
            color: STATUS_COLORS[slot.status] || STATUS_COLORS.AVAILABLE,
            emissive: STATUS_COLORS[slot.status] || STATUS_COLORS.AVAILABLE,
            emissiveIntensity: 0.65,
          });
          const beacon = new THREE.Mesh(this._beaconGeo, beaconMat);
          beacon.position.set(0, 0.35, -2.1);
          group.add(beacon);
        }

        this.scene.add(group);
        entry = { group, pad, padMat, beaconMat, data: slot };
        this.slotMeshes.set(slot.id, entry);
      }

      entry.data = slot;
      entry.group.position.set(slot.pos_x, slot.pos_y, slot.pos_z);
      entry.group.rotation.y = slot.rot_y || 0;

      const col = STATUS_COLORS[slot.status] || STATUS_COLORS.AVAILABLE;
      entry.padMat.color.setHex(col);
      entry.padMat.opacity = slot.status === "OCCUPIED" ? 0.58 : 0.28;
      if (entry.beaconMat) {
        entry.beaconMat.color.setHex(col);
        entry.beaconMat.emissive.setHex(col);
      }

      if (slot.status === "OCCUPIED") {
        if (!this.vehicleMeshes.has(slot.id)) {
          this._spawnVehicleAtSlot(slot, false);
        } else {
          this.vehicleMeshes.get(slot.id).unauthorizedTest = false;
        }
      } else {
        const existing = this.vehicleMeshes.get(slot.id);
        if (existing && !existing.removing && !existing.unauthorizedTest) {
          this._removeVehicleImmediately(slot.id);
        }
      }
    }
    this._refreshAllZoneLedCounters();
  }

  /** Cập nhật số ô trống thực tế lên cả 7 bảng LED điện tử gắn trên 7 chốt kiểm soát */
  _refreshAllZoneLedCounters() {
    const stats = {};
    for (const entry of this.slotMeshes.values()) {
      const zc = entry.data.zone_code;
      if (!stats[zc]) stats[zc] = { avail: 0, total: 0 };
      stats[zc].total += 1;
      if (entry.data.status === "AVAILABLE") stats[zc].avail += 1;
    }
    for (const [zc, led] of Object.entries(this.zoneLedCounters)) {
      const st = stats[zc] || { avail: 0, total: 0 };
      updateZoneLedCounter(led, st.avail, st.total);
    }
  }

  _createPlateSprite(plateText, isMoto = false) {
    const canvas = document.createElement("canvas");
    canvas.width = 256;
    canvas.height = 76;
    const ctx = canvas.getContext("2d");

    ctx.fillStyle = "#ffffff";
    ctx.strokeStyle = "#0f172a";
    ctx.lineWidth = 8;
    ctx.beginPath();
    ctx.roundRect(6, 6, 244, 64, 12);
    ctx.fill();
    ctx.stroke();

    ctx.fillStyle = "#0f172a";
    ctx.font = "bold 34px Consolas, Segoe UI, monospace";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(plateText || "GRC", 128, 38);

    const tex = new THREE.CanvasTexture(canvas);
    const mat = new THREE.SpriteMaterial({ map: tex, depthTest: false });
    const sprite = new THREE.Sprite(mat);
    sprite.scale.set(isMoto ? 2.1 : 3.2, isMoto ? 0.6 : 0.9, 1);
    sprite.position.set(0, isMoto ? 2.28 : 2.42, 0);
    return sprite;
  }

  /** Dựng 6 mẫu xe 3D đa dạng (Sedan, SUV, Hatchback, VinFast EV, Xe tay ga, Xe số) kèm khớp đánh lái & màu AI */
  _buildVehicleMesh(vehicleType = "CAR", plateNumber = "", options = {}) {
    return buildDiverseVehicleMesh(this, vehicleType, plateNumber, options);
  }

  _pushPt(pts, x, y, z) {
    const v = new THREE.Vector3(x, y, z);
    if (pts.length > 0 && pts[pts.length - 1].distanceTo(v) < 0.25) return;
    pts.push(v);
  }

  /**
   * Trả về điểm làn đường tiếp cận vuông góc (aislePt) & nút đường vành đai gần nhất (ringPt)
   * cho từng ô đỗ thuộc 5 khu: EV-VIP, ZONE-A, ZONE-B, ZONE-C, ZONE-D.
   */
  _getSlotApproachInfo(slot) {
    const x = slot.pos_x;
    const z = slot.pos_z;
    const y = 0.08;
    const zone = slot.zone_code || "";

    if (zone === "EV-VIP" || slot.is_ev_charger) {
      return {
        aislePt: [x, y, 44.0],
        ringEntry: [x < 0 ? -59.0 : 59.0, y, 44.0],
        outerEntry: [x < 0 ? -59.0 : 59.0, y, 94.0],
      };
    }
    if (zone === "ZONE-A" || zone === "ZONE-B") {
      // 2 khu Xe máy Phía Bắc (Khu A bên Tây, Khu B bên Đông)
      let az = -44.0;
      if (z < -81) az = -94.0;
      else if (z < -56) az = -69.0;
      const sideX = x < 0 ? -59.0 : 59.0;
      return {
        aislePt: [x, y, az],
        ringEntry: [sideX, y, az],
        outerEntry: [az === -94.0 ? x : sideX, y, -94.0],
      };
    }
    if (zone === "CAR-1") {
      // Khu Ô tô 1 — Cánh Tây TTTM (tách biệt hoàn toàn khu xe máy)
      let ax = -59.0;
      if (x < -93) ax = -106.0;
      else if (x < -71) ax = -82.5;
      const sideZ = z < 0 ? -44.0 : 44.0;
      return {
        aislePt: [ax, y, z],
        ringEntry: [ax, y, sideZ],
        outerEntry: [-106.0, y, sideZ],
      };
    }
    if (zone === "CAR-2") {
      // Khu Ô tô 2 — Cánh Đông TTTM (tách biệt hoàn toàn khu xe máy)
      let ax = 59.0;
      if (x > 93) ax = 106.0;
      else if (x > 71) ax = 82.5;
      const sideZ = z < 0 ? -44.0 : 44.0;
      return {
        aislePt: [ax, y, z],
        ringEntry: [ax, y, sideZ],
        outerEntry: [106.0, y, sideZ],
      };
    }
    // ZONE-C & ZONE-D (2 khu Xe máy Phía Nam: Khu C bên Tây, Khu D bên Đông)
    let az = 60.5;
    if (z > 83) az = 94.0;
    else if (z > 68) az = 76.0;
    const sideX = x < 0 ? -59.0 : 59.0;
    return {
      aislePt: [x, y, az],
      ringEntry: [sideX, y, az],
      outerEntry: [az === 94.0 ? x : sideX, y, 94.0],
    };
  }

  /**
   * Định tuyến vuông góc 100% dọc theo đường vành đai ngoài (X=±106, Z=±94) để nối 2 điểm bất kỳ
   * mà TUYỆT ĐỐI KHÔNG BAO GIỜ đi xéo hay đâm xuyên TTTM ở trung tâm!
   */
  _appendOuterRingPath(pts, fromX, fromZ, toX, toZ, y = 0.08) {
    // Đưa điểm đầu & cuối lên đường vành đai ngoài nếu đang ở trục nhánh
    this._pushPt(pts, fromX, y, fromZ);
    if (Math.abs(fromZ - toZ) < 0.8 && Math.abs(Math.abs(fromZ) - 94.0) < 1.5) {
      this._pushPt(pts, toX, y, toZ);
      return;
    }
    if (Math.abs(fromX - toX) < 0.8 && Math.abs(Math.abs(fromX) - 106.0) < 1.5) {
      this._pushPt(pts, toX, y, toZ);
      return;
    }

    // 4 góc vành đai ngoài: NW(-106,-94), NE(106,-94), SE(106,94), SW(-106,94)
    const ringNodes = [
      { x: -106, z: -94 },
      { x: 106, z: -94 },
      { x: 106, z: 94 },
      { x: -106, z: 94 },
    ];
    const edgeIdx = (px, pz) => {
      if (Math.abs(pz + 94) < 2) return 0;      // Cạnh Bắc
      if (Math.abs(px - 106) < 2) return 1;     // Cạnh Đông
      if (Math.abs(pz - 94) < 2) return 2;      // Cạnh Nam
      return 3;                                  // Cạnh Tây
    };
    const eStart = edgeIdx(fromX, fromZ);
    const eEnd = edgeIdx(toX, toZ);

    if (eStart === eEnd) {
      this._pushPt(pts, toX, y, toZ);
      return;
    }

    // So sánh quãng đường đi theo chiều kim đồng hồ (CW) vs ngược chiều (CCW) để chọn đường ngắn nhất
    const buildDir = (step) => {
      const seq = [];
      let cur = eStart;
      let cx = fromX;
      let cz = fromZ;
      let dist = 0;
      for (let k = 0; k < 4 && cur !== eEnd; k++) {
        const corner = step === 1 ? ringNodes[(cur + 1) % 4] : ringNodes[cur];
        dist += Math.hypot(corner.x - cx, corner.z - cz);
        seq.push(corner);
        cx = corner.x;
        cz = corner.z;
        cur = (cur + step + 4) % 4;
      }
      dist += Math.hypot(toX - cx, toZ - cz);
      return { seq, dist };
    };

    const cw = buildDir(1);
    const ccw = buildDir(-1);
    const best = cw.dist <= ccw.dist ? cw.seq : ccw.seq;
    for (const c of best) this._pushPt(pts, c.x, y, c.z);
    this._pushPt(pts, toX, y, toZ);
  }

  /** Lấy đúng mã Chốt kiểm soát (IN / OUT) tương ứng với khu chứa ô đỗ */
  _resolveZoneGateKey(slot, isEntry = true) {
    const map = ZONE_TO_GATE[slot.zone_code] || ZONE_TO_GATE["CAR-1"];
    return isEntry ? map.in : map.out;
  }

  /**
   * Tính lộ trình vuông góc chuẩn 100% đi thẳng qua đúng CHỐT KIỂM SOÁT của từng Khu:
   *  - Khu Ô tô 1 / Ô tô 2: từ đường vòng Nam (Z=44) -> thẳng qua Chốt Ô tô 1/2 (Z=36) -> làn khu -> rẽ 90° vào ô.
   *  - Khu EV-VIP: từ vòng Tây -> thẳng qua Chốt EV-VIP (X=-38.5, Z=44) -> trước mặt ô EV -> rẽ 90° vào ô sạc.
   *  - Khu A, B, C, D (Xe máy): từ đường vòng Tây/Đông -> thẳng qua Chốt Khu A/B/C/D -> làn hàng -> rẽ 90° vào ô.
   */
  _buildWaypoints(slot, _gateCode, isEntry = true) {
    const gateKey = this._resolveZoneGateKey(slot, isEntry);
    const g = GATE_PATHS[gateKey] || GATE_PATHS["CAM-CAR1-IN"];
    const outside = new THREE.Vector3(...g.outside);
    const gatePt = new THREE.Vector3(...g.gate);
    const stopPt = new THREE.Vector3(...g.stop);
    const inside = new THREE.Vector3(...g.inside);
    const target = new THREE.Vector3(slot.pos_x, slot.pos_y, slot.pos_z);
    const zone = slot.zone_code || "CAR-1";
    const y = 0.08;
    const pts = [];

    // Điểm đường nối nội khu giữa inside của chốt và ô đỗ (vuông góc tuyệt đối, không đâm qua ô khác)
    const buildInnerRoute = (toBay) => {
      const inner = [];
      if (zone === "CAR-1" || zone === "CAR-2") {
        const sign = zone === "CAR-1" ? -1 : 1;
        const absX = Math.abs(slot.pos_x);
        const aisleX = absX > 93 ? sign * 106.0 : absX > 71 ? sign * 82.5 : sign * 59.0;
        const edgeZ = 31.0; // Hành lang nối ngang ngay sau Chốt Ô tô 1/2
        if (toBay) {
          this._pushPt(inner, aisleX, y, edgeZ);
          this._pushPt(inner, aisleX, y, slot.pos_z);
        } else {
          this._pushPt(inner, aisleX, y, slot.pos_z);
          this._pushPt(inner, aisleX, y, edgeZ);
        }
      } else if (zone === "EV-VIP") {
        const laneZ = toBay ? 41.5 : 46.5;
        this._pushPt(inner, slot.pos_x, y, laneZ);
      } else if (zone === "EV-MOTO") {
        // Hàng Bắc (Z=50.4) truy cập từ làn Z=46.5/41.5, hàng Nam (Z=54.6) vòng nhẹ qua X=32 -> Z=60.5 -> X=slot
        if (slot.pos_z < 52.5) {
          const laneZ = toBay ? 46.5 : 41.5;
          this._pushPt(inner, slot.pos_x, y, laneZ);
        } else if (toBay) {
          this._pushPt(inner, 32.0, y, 60.0);
          this._pushPt(inner, slot.pos_x, y, 60.0);
        } else {
          this._pushPt(inner, slot.pos_x, y, 60.0);
          this._pushPt(inner, 32.0, y, 60.0);
        }
      } else if (zone === "ZONE-A" || zone === "ZONE-B") {
        const sideX = zone === "ZONE-A" ? -38.5 : 38.5;
        let aisleZ = -44.0;
        if (slot.pos_z < -81) aisleZ = -94.0;
        else if (slot.pos_z < -56) aisleZ = -69.0;
        if (toBay) {
          this._pushPt(inner, sideX, y, aisleZ);
          this._pushPt(inner, slot.pos_x, y, aisleZ);
        } else {
          this._pushPt(inner, slot.pos_x, y, aisleZ);
          this._pushPt(inner, sideX, y, aisleZ);
        }
      } else {
        // ZONE-C & ZONE-D (Xe máy Phía Nam)
        const sideX = zone === "ZONE-C" ? -38.5 : 38.5;
        let aisleZ = 60.5;
        if (slot.pos_z > 83) aisleZ = 94.0;
        else if (slot.pos_z > 68) aisleZ = 76.0;
        if (toBay) {
          this._pushPt(inner, sideX, y, aisleZ);
          this._pushPt(inner, slot.pos_x, y, aisleZ);
        } else {
          this._pushPt(inner, slot.pos_x, y, aisleZ);
          this._pushPt(inner, sideX, y, aisleZ);
        }
      }
      return inner;
    };

    if (isEntry) {
      this._pushPt(pts, outside.x, y, outside.z);
      this._pushPt(pts, gatePt.x, y, gatePt.z);
      this._pushPt(pts, inside.x, y, inside.z);
      for (const p of buildInnerRoute(true)) this._pushPt(pts, p.x, p.y, p.z);
      this._pushPt(pts, target.x, target.y, target.z);
      return pts;
    }

    // Check-out: Lùi 90° ra làn -> chạy về đúng vạch dừng StopLine trước Barrier chốt của khu -> mở Barrier -> ra đường vòng!
    this._pushPt(pts, target.x, target.y, target.z);
    for (const p of buildInnerRoute(false)) this._pushPt(pts, p.x, p.y, p.z);
    this._pushPt(pts, inside.x, y, inside.z);
    pts.push(stopPt.clone(), gatePt.clone(), outside.clone());
    return pts;
  }

  _createGuideLine(waypoints, colorHex = 0x38bdf8) {
    const grp = new THREE.Group();
    const elevated = waypoints.map((p) => new THREE.Vector3(p.x, p.y + 0.22, p.z));
    const geo = new THREE.BufferGeometry().setFromPoints(elevated);
    const mat = new THREE.LineBasicMaterial({ color: colorHex, transparent: true, opacity: 0.72 });
    grp.add(new THREE.Line(geo, mat));

    // Chuỗi mũi tên chỉ dẫn AR phát sáng lơ lửng dọc đường chạy xe
    const ar = buildARGuidanceArrows(waypoints, colorHex);
    grp.add(ar.group);
    grp.userData.arArrows = ar.arrows;
    this.scene.add(grp);
    return grp;
  }

  _removeGuideLine(v) {
    if (v && v.guideLine) {
      this.scene.remove(v.guideLine);
      v.guideLine.traverse((o) => {
        if (o.geometry) o.geometry.dispose();
        if (o.material) o.material.dispose();
      });
      v.guideLine = null;
    }
  }

  _createScanRing(colorHex = 0xfacc15) {
    const ringGeo = new THREE.RingGeometry(2.1, 2.55, 32);
    const ringMat = new THREE.MeshBasicMaterial({ color: colorHex, side: THREE.DoubleSide, transparent: true, opacity: 0.92 });
    const ring = new THREE.Mesh(ringGeo, ringMat);
    ring.rotation.x = -Math.PI / 2;
    ring.position.y = 0.2;
    return ring;
  }

  _removeScanRing(v) {
    if (v && v.scanRing) {
      v.mesh.remove(v.scanRing);
      v.scanRing.geometry.dispose();
      v.scanRing.material.dispose();
      v.scanRing = null;
    }
  }

  _removeVehicleImmediately(slotId) {
    const v = this.vehicleMeshes.get(slotId);
    if (!v) return;
    this._removeGuideLine(v);
    this._removeScanRing(v);
    this.scene.remove(v.mesh);
    this.vehicleMeshes.delete(slotId);
    if (this.followSlotId === slotId) {
      this.followSlotId = null;
      this.forceFollowExit = false;
    }
  }

  _spawnVehicleAtSlot(slot, animateFromGate = true, gateCode = "CAM-CAR1-IN", colorHex = null) {
    this._removeVehicleImmediately(slot.id);

    const vtype = slot.active_vehicle_type || slot.vehicle_type_allowed || "CAR";
    const mesh = this._buildVehicleMesh(vtype, slot.active_plate || "", {
      isEv: Boolean(slot.is_ev_charger),
      colorHex: colorHex || slot.active_vehicle_color || null,
    });
    const targetRotY = slot.rot_y || 0;

    if (animateFromGate) {
      const rawPts = this._buildWaypoints(slot, gateCode, true);
      const smoothed = smoothWaypointsWithCurves(rawPts, 0);
      const waypoints = smoothed.points;
      mesh.position.copy(waypoints[0]);
      mesh.rotation.order = "YXZ";
      if (waypoints.length > 1) {
        mesh.rotation.set(0, Math.atan2(waypoints[1].x - waypoints[0].x, waypoints[1].z - waypoints[0].z), 0);
      }
      this.scene.add(mesh);

      const guideLine = this._createGuideLine(waypoints, 0x22c55e);
      this.vehicleMeshes.set(slot.id, {
        mesh,
        slotData: { ...slot },
        waypoints,
        wpIndex: 1,
        speed: vtype === "MOTORBIKE" || vtype === "E_MOTORBIKE" ? 23.0 : 19.5,
        curSpeed: 0,
        targetRotY,
        removing: false,
        waitingForDriver: false,
        reverseEndIdx: 0,
        guideLine,
      });
    } else {
      mesh.position.set(slot.pos_x, slot.pos_y, slot.pos_z);
      mesh.rotation.order = "YXZ";
      mesh.rotation.set(0, targetRotY, 0);
      // Xe đã đỗ sẵn trên ô -> chủ xe đã xuống vào TTTM rồi (ẩn người ngồi trên xe)
      if (mesh.userData?.rig?.occupantGroup) {
        mesh.userData.rig.occupantGroup.visible = false;
      }
      this.scene.add(mesh);
      this.vehicleMeshes.set(slot.id, {
        mesh,
        slotData: { ...slot },
        waypoints: [],
        wpIndex: 0,
        speed: 19.5,
        curSpeed: 0,
        targetRotY,
        removing: false,
        waitingForDriver: false,
        reverseEndIdx: 0,
        guideLine: null,
      });
    }
  }

  _animateVehicleExit(slot, gateCode = "CAM-CAR1-OUT", denied = false) {
    let v = this.vehicleMeshes.get(slot.id);
    if (!v) {
      this._spawnVehicleAtSlot(slot, false, gateCode);
      v = this.vehicleMeshes.get(slot.id);
    }
    this._removeGuideLine(v);
    this._removeScanRing(v);
    const rawPts = this._buildWaypoints(slot, gateCode, false);
    const smoothed = smoothWaypointsWithCurves(rawPts, 3);
    const waypoints = smoothed.points;
    v.waypoints = waypoints;
    v.wpIndex = 1;
    v.speed = 19.5;
    v.curSpeed = 0;
    v.removing = !denied;
    v.gateKey = gateCode;
    v.checkpointWpIndex = Math.max(1, smoothed.checkpointIdx);
    v.checkpointState = denied ? "DENIED_APPROACH" : "WAITING_STOP";
    v.verifyUntil = 0;
    v.reverseEndIdx = 2; // 2 đoạn đầu tiên lùi chuồng ra khỏi ô đỗ (bật đèn lùi trắng!)
    v.guideLine = this._createGuideLine(waypoints, denied ? 0xef4444 : 0xf59e0b);

    // Nếu xe đang đỗ trống (chủ xe đang ở trong TTTM) -> cho chủ xe đi bộ từ TTTM ra xe rồi lên lái!
    const occ = v.mesh.userData?.rig?.occupantGroup;
    if (occ && !occ.visible) {
      this._spawnDriverReturnFromMall(slot, v);
    }
  }

  handleRealtimeEvent(event) {
    if (!event || !event.type) return;
    const dedupKey = `${event.type}:${event.ticket_code || event.slot_id || ""}:${event.timestamp || ""}`;
    if (this._handledEvents.has(dedupKey)) return;
    this._handledEvents.add(dedupKey);
    if (this._handledEvents.size > 200) this._handledEvents.clear();

    if (event.type === "VEHICLE_CHECKIN" && event.slot) {
      const entry = this.slotMeshes.get(event.slot.id);
      const gateKey = entry ? this._resolveZoneGateKey(entry.data, true) : (event.camera_code || "CAM-CAR1-IN");
      this.barrierTimers[gateKey] = performance.now() + 7500;

      if (entry) {
        entry.data.status = "OCCUPIED";
        entry.data.active_plate = event.plate_number;
        entry.data.active_ticket = event.ticket_code;
        entry.data.active_vehicle_type = event.vehicle_type;
        entry.data.active_vehicle_color = event.vehicle_color || null;

        entry.padMat.color.setHex(STATUS_COLORS.OCCUPIED);
        entry.padMat.opacity = 0.58;
        if (entry.beaconMat) {
          entry.beaconMat.color.setHex(STATUS_COLORS.OCCUPIED);
          entry.beaconMat.emissive.setHex(STATUS_COLORS.OCCUPIED);
        }
        this._spawnVehicleAtSlot(entry.data, true, gateKey, event.vehicle_color || null);
        this._refreshAllZoneLedCounters();
        if (this.autoFollowVehicle && !this.driverPovEnabled) {
          this.followWalker = null;
          this.followSlotId = entry.data.id;
        }
        if (this.cctvAutoSwitch && CCTV_CAMERAS[gateKey]) this.setCctvView(gateKey, false);
        this.onCctvTelemetry({
          plateText: `ALPR VÀO: ${event.plate_number} → Ô ${event.slot_code} (${entry.data.zone_code})`,
        });
      }
    } else if (event.type === "VEHICLE_CHECKOUT" && event.slot) {
      const entry = this.slotMeshes.get(event.slot.id);
      const gateKey = entry ? this._resolveZoneGateKey(entry.data, false) : (event.camera_code || "CAM-CAR1-OUT");
      if (entry) {
        entry.data.status = "AVAILABLE";
        entry.data.active_plate = null;
        entry.data.active_ticket = null;
        entry.padMat.color.setHex(STATUS_COLORS.AVAILABLE);
        entry.padMat.opacity = 0.28;
        if (entry.beaconMat) {
          entry.beaconMat.color.setHex(STATUS_COLORS.AVAILABLE);
          entry.beaconMat.emissive.setHex(STATUS_COLORS.AVAILABLE);
        }
        this._animateVehicleExit(entry.data, gateKey, false);
        this._refreshAllZoneLedCounters();
        if (!event.is_rush_hour && !this.driverPovEnabled) {
          this.trackExitingSlot(entry.data.id);
        } else if (this.autoFollowVehicle && !this.driverPovEnabled) {
          this.followWalker = null;
          this.followSlotId = entry.data.id;
        }
        if (this.cctvAutoSwitch && CCTV_CAMERAS[gateKey]) this.setCctvView(gateKey, false);
        if (event.payment_confirmed) {
          this.barrierTimers[gateKey] = performance.now() + 10000;
          this.onCctvTelemetry({
            barrierState: "OPEN",
            plateText: `WEBHOOK ${event.payment_provider || "VIETQR"}: ĐÃ THANH TOÁN ${Number(event.fee_amount || 0).toLocaleString("vi-VN")}đ → MỞ BARRIER!`,
          });
        } else {
          this.onCctvTelemetry({
            plateText: `ALPR RA: ${event.plate_number} (ĐANG DỪNG QUÉT HỢP LỆ...)`,
          });
        }
      }
    } else if (event.type === "EXIT_SECURITY_ALERT") {
      let gateKey = event.camera_code || "CAM-CAR1-OUT";
      for (const entry of this.slotMeshes.values()) {
        if (entry.data.active_ticket && entry.data.active_ticket === event.ticket_code) {
          gateKey = this._resolveZoneGateKey(entry.data, false);
          this.barrierTimers[gateKey] = 0;
          this.cctvAlerts[gateKey] = performance.now() + 8000;
          this._animateVehicleExit(entry.data, gateKey, true);
          if (!this.driverPovEnabled) this.trackExitingSlot(entry.data.id);
          break;
        }
      }
      if (this.cctvAutoSwitch && CCTV_CAMERAS[gateKey]) this.setCctvView(gateKey, false);
      this.onCctvTelemetry({
        plateText: `CẢNH BÁO: SAI BIỂN SỐ (${event.plate_out} ≠ ${event.plate_in})!`,
      });
    } else if (event.type === "SLOTS_CLEARED") {
      for (const sid of Array.from(this.vehicleMeshes.keys())) {
        this._removeVehicleImmediately(sid);
      }
      for (const dw of this.dynamicWalkers) this.scene.remove(dw.mesh);
      this.dynamicWalkers = [];
      this.followWalker = null;
      this.followSlotId = null;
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
    if (this.driverPovEnabled) this.setDriverPov(false);
    this.setFloorView("ALL", true);
  }

  /** Chuyển đổi thời tiết động: SUNNY (Nắng đẹp + Mây trôi) <-> RAIN (Mưa nhẹ + Đường ướt + Người đi bộ bung ô!) */
  setWeather(mode) {
    this.weatherMode = mode === "RAIN" ? "RAIN" : "SUNNY";
    const isRain = this.weatherMode === "RAIN";
    if (this.weatherSys?.rainPoints) this.weatherSys.rainPoints.visible = isRain;

    // Người đi bộ & chủ xe xuống xe tự động bung ô che mưa dễ thương khi trời mưa!
    for (const w of this.pedestrianWalkers) {
      if (w.umbrella) w.umbrella.visible = isRain;
    }
    for (const dw of this.dynamicWalkers) {
      if (dw.umbrella) dw.umbrella.visible = isRain;
    }

    // Mặt đường ẩm ướt phản chiếu hơn khi trời mưa
    if (this.campusRoadMesh?.userData?.pbrMaterial) {
      const pm = this.campusRoadMesh.userData.pbrMaterial;
      pm.roughness = isRain ? 0.22 : 0.9;
      pm.metalness = isRain ? 0.35 : 0.04;
      pm.color.setHex(isRain ? 0x334155 : 0x4b5563);
    }
    if (this.campusRoadMesh?.userData?.toonMaterial) {
      this.campusRoadMesh.userData.toonMaterial.color.setHex(isRain ? 0x5c6675 : 0x7c828c);
    }

    if (isRain) {
      this.scene.fog.color.setHex(0x94a3b8);
      this.scene.fog.density = 0.0012;
      this._skyUniforms.topColor.value.setHex(0x475569);
      this._skyUniforms.bottomColor.value.setHex(0xcbd5e1);
    } else {
      this.setLightingTheme(this.lightingTheme);
    }
  }

  /** Chế độ màn hình CCTV tách riêng: SINGLE (1 Cam) | QUAD_CAR (4 Cam Ô tô) | QUAD_MOTO (4 Cam Xe máy A-D) */
  setCctvLayoutMode(mode) {
    this.cctvLayoutMode = mode;
  }

  /** Chế độ Lái xe Góc nhìn Thứ nhất (Driver POV — dùng phím W/A/S/D hoặc mũi tên lái thử quanh TTTM & qua 7 Chốt!) */
  setDriverPov(enabled) {
    this.driverPovEnabled = Boolean(enabled);
    if (this.driverPovEnabled) {
      this.controls.enabled = false;
      this.followSlotId = null;
      this.followWalker = null;
      if (!this.driverCar) {
        this.driverCar = this._buildVehicleMesh("CAR", "TEST-POV", { isEv: true, colorHex: "#38bdf8" });
        this.driverCar.position.set(-59.0, 0.08, 44.0);
        this.driverCar.rotation.y = Math.PI / 2; // Quay mũi về phía Đông dọc đường vòng Nam trước Sảnh TTTM
        this.scene.add(this.driverCar);
      }
      this.driverCar.visible = true;
      this.driverSpeed = 0;
      this.driverSteer = 0;
    } else {
      this.controls.enabled = true;
      if (this.driverCar) this.driverCar.visible = false;
      this.setFloorView("ALL", true);
    }
  }

  /** Tua lại lịch sử (Time-lapse Playback) tại phút `minuteOfDay` (0..1439) */
  applyTimelapseSnapshot(minuteOfDay, events = []) {
    if (!this.timelapseActive) {
      this.timelapseActive = true;
      // Ẩn tạm xe live thật để phát lại lịch sử sạch sẽ
      for (const v of this.vehicleMeshes.values()) v.mesh.visible = false;
    }
    // Xóa xe timelapse khung cũ
    for (const m of this._timelapseMeshes) this.scene.remove(m);
    this._timelapseMeshes = [];

    const activeSlotMap = new Map();
    for (const ev of events) {
      if (minuteOfDay >= ev.entry_minute && minuteOfDay <= ev.exit_minute) {
        activeSlotMap.set(ev.slot_id, ev);
      }
    }

    for (const [slotId, entry] of this.slotMeshes.entries()) {
      const ev = activeSlotMap.get(slotId);
      const col = ev ? STATUS_COLORS.OCCUPIED : STATUS_COLORS.AVAILABLE;
      entry.padMat.color.setHex(col);
      entry.padMat.opacity = ev ? 0.62 : 0.24;
      if (entry.beaconMat) {
        entry.beaconMat.color.setHex(col);
        entry.beaconMat.emissive.setHex(col);
      }
      if (ev) {
        const m = this._buildVehicleMesh(ev.vehicle_type, ev.plate, { isEv: entry.data.is_ev_charger });
        m.position.set(entry.data.pos_x, entry.data.pos_y, entry.data.pos_z);
        m.rotation.y = entry.data.rot_y || 0;
        this.scene.add(m);
        this._timelapseMeshes.push(m);
      }
    }
    return activeSlotMap.size;
  }

  exitTimelapse() {
    if (!this.timelapseActive) return;
    this.timelapseActive = false;
    for (const m of this._timelapseMeshes) this.scene.remove(m);
    this._timelapseMeshes = [];
    for (const v of this.vehicleMeshes.values()) v.mesh.visible = true;
    // Khôi phục lại màu thật theo dữ liệu DB hiện tại
    for (const entry of this.slotMeshes.values()) {
      const col = STATUS_COLORS[entry.data.status] || STATUS_COLORS.AVAILABLE;
      entry.padMat.color.setHex(col);
      entry.padMat.opacity = entry.data.status === "OCCUPIED" ? 0.58 : 0.28;
      if (entry.beaconMat) {
        entry.beaconMat.color.setHex(col);
        entry.beaconMat.emissive.setHex(col);
      }
    }
  }

  focusOnSlotCode(slotCode) {
    for (const entry of this.slotMeshes.values()) {
      if (entry.data.slot_code === slotCode) {
        this.followSlotId = null;
        this.followWalker = null;
        const { pos_x, pos_y, pos_z } = entry.data;
        this.camera.position.set(pos_x + 18, pos_y + 22, pos_z + 24);
        this.controls.target.set(pos_x, pos_y + 0.5, pos_z);
        this.controls.update();
        return;
      }
    }
  }

  /**
   * Vẽ tuyến đi bộ 3D AR phát sáng màu xanh cyan từ Sảnh TTTM tới đúng ô xe đang đỗ (tích hợp Find My Car!)
   */
  showFindMyCarPath3D(slotCode) {
    if (this._findCarGuideLine) {
      this.scene.remove(this._findCarGuideLine);
      this._findCarGuideLine = null;
    }
    for (const entry of this.slotMeshes.values()) {
      if (entry.data.slot_code === slotCode) {
        const wps = this._buildWalkToMallWaypoints(entry.data, 1).reverse();
        if (wps.length >= 2) {
          this._findCarGuideLine = this._createGuideLine(wps, 0x06b6d4);
          setTimeout(() => {
            if (this._findCarGuideLine) {
              this.scene.remove(this._findCarGuideLine);
              this._findCarGuideLine = null;
            }
          }, 22000);
        }
        this.focusOnSlotCode(slotCode);
        return true;
      }
    }
    return false;
  }

  _bindEvents() {
    window.addEventListener("resize", () => {
      const w = this.container.clientWidth || 800;
      const h = this.container.clientHeight || 560;
      this.camera.aspect = w / h;
      this.camera.updateProjectionMatrix();
      this.renderer.setSize(w, h);
    });

    // Bắt phím W/A/S/D hoặc Mũi tên cho chế độ Lái thử Góc nhìn Thứ nhất (Driver POV)
    const setKey = (e, down) => {
      if (!this.driverPovEnabled) return;
      const k = e.key.toLowerCase();
      if (k === "w" || k === "arrowup") { this.driverKeys.w = down; e.preventDefault(); }
      else if (k === "s" || k === "arrowdown") { this.driverKeys.s = down; e.preventDefault(); }
      else if (k === "a" || k === "arrowleft") { this.driverKeys.a = down; e.preventDefault(); }
      else if (k === "d" || k === "arrowright") { this.driverKeys.d = down; e.preventDefault(); }
    };
    window.addEventListener("keydown", (e) => setKey(e, true));
    window.addEventListener("keyup", (e) => setKey(e, false));

    this.renderer.domElement.addEventListener("mousemove", (e) => {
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

      const hits = this.raycaster.intersectObjects([this.groundMesh], true);
      if (hits.length > 0) {
        const pt = hits[0].point;
        const entry = this.slotMeshes.get(this.selectedCalibrateSlotId);
        const rotY = entry ? entry.data.rot_y : 0;
        this.onSlotCalibrated({
          slot_id: this.selectedCalibrateSlotId,
          pos_x: pt.x,
          pos_y: 0.06,
          pos_z: pt.z,
          rot_y: rotY,
        });
      }
    });
  }

  _animate() {
    requestAnimationFrame(() => this._animate());
    const dt = Math.min(this._clock.getDelta(), 0.08);
    const now = performance.now();

    // 1. Nâng / hạ thanh chắn Barrier 3D mượt mà tại cả 3 cổng A / B / C
    for (const [gateKey, pivot] of Object.entries(this.realBarriers)) {
      const openUntil = this.barrierTimers[gateKey] || 0;
      const isOpen = now < openUntil;
      const openSign = pivot.userData.openSign || 1;
      const targetAngle = isOpen ? openSign * (Math.PI * 0.44) : 0;
      pivot.rotation.z += (targetAngle - pivot.rotation.z) * 0.14;
    }

    // 2. Vật lý & Chuyển động xe 3D: Bo cua Spline, bánh quay, đánh lái, xi-nhan, đèn lùi trắng, nghiêng thân (pitch) & chống va chạm!
    const blinkOn = Math.floor(now / 320) % 2 === 0;
    for (const [slotId, v] of this.vehicleMeshes.entries()) {
      const rig = v.mesh.userData.rig;

      // Hiệu ứng sóng chạy cho chuỗi mũi tên AR trên tuyến đường xe
      if (v.guideLine?.userData?.arArrows) {
        const arrows = v.guideLine.userData.arArrows;
        const wavePos = (now * 0.008) % Math.max(1, arrows.length);
        for (const a of arrows) {
          const distW = Math.abs(a.idx - wavePos);
          const pulse = Math.max(0.28, 1.0 - Math.min(distW, 3.0) * 0.24);
          a.mat.opacity = pulse;
          a.mesh.position.y = 0.36 + pulse * 0.14;
        }
      }

      // Reset đèn lùi & xi-nhan về tắt trước khi tính trạng thái khung hiện tại
      if (rig) {
        for (const m of rig.reverseLights) m.emissiveIntensity = 0.0;
        for (const m of rig.leftBlinkers) m.emissiveIntensity = 0.0;
        for (const m of rig.rightBlinkers) m.emissiveIntensity = 0.0;
        for (const m of rig.brakeLights) m.emissiveIntensity = 1.0;
      }

      if (v.checkpointState === "VERIFYING") {
        if (rig) for (const m of rig.brakeLights) m.emissiveIntensity = 3.2;
        if (v.scanRing) {
          v.scanRing.rotation.z += dt * 3.5;
          const pulse = 1.0 + Math.sin(now * 0.012) * 0.12;
          v.scanRing.scale.set(pulse, pulse, 1);
        }
        if (now >= v.verifyUntil) {
          v.checkpointState = "PASSED";
          if (v.scanRing) v.scanRing.material.color.setHex(0x22c55e);
          this.barrierTimers[v.gateKey || "CAM-CAR1-OUT"] = now + 4500;
        }
        continue;
      }

      if (v.checkpointState === "DENIED_HOLD") {
        if (rig) {
          for (const m of rig.brakeLights) m.emissiveIntensity = 3.5;
          // Bật đèn hazard cảnh báo nhấp nháy 2 bên khi bị khóa Barrier!
          for (const m of rig.leftBlinkers) m.emissiveIntensity = blinkOn ? 2.8 : 0.0;
          for (const m of rig.rightBlinkers) m.emissiveIntensity = blinkOn ? 2.8 : 0.0;
        }
        if (v.scanRing) {
          v.scanRing.rotation.z -= dt * 5.0;
          v.scanRing.material.opacity = Math.sin(now * 0.018) > 0 ? 0.95 : 0.25;
        }
        continue;
      }

      if (v.waitingForDriver) {
        continue;
      }

      if (v.waypoints.length > 0 && v.wpIndex < v.waypoints.length) {
        const target = v.waypoints[v.wpIndex];
        const delta = new THREE.Vector3().subVectors(target, v.mesh.position);
        const dist = delta.length();
        const isReversing = v.wpIndex <= (v.reverseEndIdx || 0);

        // Chống va chạm nhiều xe (Multi-vehicle Queueing): chỉ nhường xe ĐANG DI CHUYỂN cùng làn phía trước
        // (bỏ qua xe đã đỗ yên trong ô bên cạnh & tự giải tỏa chống deadlock sau 2 giây!)
        let blockedAhead = false;
        let blockedByBarrier = false;
        const isFinalBayTurn = !v.removing && v.wpIndex >= v.waypoints.length - 2;
        if (dist > 0.1 && !isFinalBayTurn) {
          const moveDir = delta.clone().normalize();
          const safeDist = rig?.isMoto ? 2.6 : 5.4;
          const maxLateral = rig?.isMoto ? 1.05 : 2.1;
          for (const [otherId, ov] of this.vehicleMeshes.entries()) {
            if (otherId === slotId || !ov.mesh.visible) continue;
            // Không bao giờ phanh chờ xe đã đỗ yên trong ô hoặc đang chờ chủ xe quay lại!
            const otherMoving = ov.waypoints && ov.waypoints.length > 0 && ov.wpIndex < ov.waypoints.length && !ov.waitingForDriver;
            const otherAtGate = ov.checkpointState === "VERIFYING" || ov.checkpointState === "DENIED_HOLD";
            if (!otherMoving && !otherAtGate) continue;

            const toOther = new THREE.Vector3().subVectors(ov.mesh.position, v.mesh.position);
            const dOther = toOther.length();
            if (dOther <= 0.2 || dOther >= safeDist) continue;

            const fwdProj = toOther.dot(moveDir);
            if (fwdProj <= 0) continue;
            const lateralSq = Math.max(0, dOther * dOther - fwdProj * fwdProj);
            if (lateralSq > maxLateral * maxLateral) continue;

            // Tránh kẹt đối đầu (head-on deadlock): chỉ nhường xe đi cùng chiều hoặc xe đang dừng quét Barrier
            if (otherMoving && !otherAtGate) {
              const oTarget = ov.waypoints[ov.wpIndex];
              const oDelta = new THREE.Vector3().subVectors(oTarget, ov.mesh.position);
              if (oDelta.lengthSq() > 0.01 && oDelta.normalize().dot(moveDir) < 0.2) continue;
            }

            blockedAhead = true;
            if (otherAtGate) blockedByBarrier = true;
            break;
          }
        }

        if (blockedAhead) {
          v.blockedTime = (v.blockedTime || 0) + dt;
          // Cơ chế tự giải tỏa kẹt xe: nếu không phải đang xếp hàng chờ Barrier mà bị kẹt > 2.0s -> tự nhích đi tiếp!
          if (!blockedByBarrier && v.blockedTime > 2.0) {
            blockedAhead = false;
            v.blockedTime = 0;
          }
        } else {
          v.blockedTime = 0;
        }

        if (blockedAhead) {
          v.curSpeed = Math.max(0, (v.curSpeed || 0) - 28 * dt);
          if (rig) for (const m of rig.brakeLights) m.emissiveIntensity = 3.2;
          v.mesh.rotation.x += (0.045 - v.mesh.rotation.x) * 0.18; // Chúi mũi nhẹ khi phanh!
          continue;
        }

        // Tăng tốc mượt & giảm tốc êm khi sắp tới điểm đỗ / điểm dừng
        const maxSpd = isReversing ? 7.5 : v.speed;
        v.curSpeed = Math.min(maxSpd, (v.curSpeed || 0) + 18 * dt);
        const step = v.curSpeed * dt;

        // Xoay hướng mũi xe (nếu đang lùi chuồng thì giữ đầu xe quay ngược lại hướng lùi & bật đèn lùi trắng!)
        let yawDiff = 0;
        if (dist > 0.05) {
          const desiredYaw = isReversing
            ? Math.atan2(-delta.x, -delta.z)
            : Math.atan2(delta.x, delta.z);
          yawDiff = desiredYaw - v.mesh.rotation.y;
          while (yawDiff > Math.PI) yawDiff -= Math.PI * 2;
          while (yawDiff < -Math.PI) yawDiff += Math.PI * 2;
          v.mesh.rotation.y += yawDiff * Math.min(1, dt * (isReversing ? 4.5 : 7.5));

          // Độ nghiêng thân xe theo dốc (pitch) với thứ tự xoay YXZ & khóa roll Z=0 (không bao giờ bị lật ngược!)
          const horiz = Math.hypot(delta.x, delta.z);
          const slopePitch = horiz > 0.05 ? -Math.atan2(delta.y, horiz) : 0;
          v.mesh.rotation.order = "YXZ";
          v.mesh.rotation.x += (slopePitch - v.mesh.rotation.x) * 0.14;
          v.mesh.rotation.z = 0;
        }

        // Quay bánh xe theo quãng đường đi + Đánh lái bánh trước + Bật xi-nhan / đèn lùi trắng!
        if (rig) {
          const spinSign = isReversing ? -1 : 1;
          for (const w of rig.wheelMeshes) w.mesh.rotation.x += (step / w.radius) * spinSign;
          const steerTarget = Math.max(-0.48, Math.min(0.48, yawDiff * 1.4));
          for (const p of rig.frontSteerPivots) p.rotation.y += (steerTarget - p.rotation.y) * 0.25;
          if (rig.handlebarPivot) {
            rig.handlebarPivot.rotation.y += (steerTarget * 0.72 - rig.handlebarPivot.rotation.y) * 0.25;
          }
          if (rig.steeringPivot) {
            rig.steeringPivot.rotation.z += (-steerTarget * 2.2 - rig.steeringPivot.rotation.z) * 0.22;
          }
          if (rig.riderHead) {
            const lookTarget = isReversing ? -0.45 : steerTarget * 0.52;
            rig.riderHead.rotation.y += (lookTarget - rig.riderHead.rotation.y) * 0.16;
          }
          if (isReversing) {
            for (const m of rig.reverseLights) m.emissiveIntensity = 3.2;
          }
          if (yawDiff > 0.14 && blinkOn) {
            for (const m of rig.leftBlinkers) m.emissiveIntensity = 2.6;
          } else if (yawDiff < -0.14 && blinkOn) {
            for (const m of rig.rightBlinkers) m.emissiveIntensity = 2.6;
          }
        }

        if (dist <= step) {
          v.mesh.position.copy(target);
          if (v.wpIndex === v.checkpointWpIndex && (v.checkpointState === "WAITING_STOP" || v.checkpointState === "DENIED_APPROACH")) {
            v.wpIndex += 1;
            v.curSpeed = 0;
            if (v.checkpointState === "DENIED_APPROACH") {
              v.checkpointState = "DENIED_HOLD";
              v.scanRing = this._createScanRing(0xef4444);
              v.mesh.add(v.scanRing);
            } else {
              v.checkpointState = "VERIFYING";
              v.verifyUntil = now + 2400;
              v.scanRing = this._createScanRing(0xfacc15);
              v.mesh.add(v.scanRing);
            }
            continue;
          }

          v.wpIndex += 1;
          if (v.wpIndex >= v.waypoints.length) {
            this._removeGuideLine(v);
            this._removeScanRing(v);
            if (v.removing) {
              this.scene.remove(v.mesh);
              this.vehicleMeshes.delete(slotId);
              if (this.followSlotId === slotId) {
      this.followSlotId = null;
      this.forceFollowExit = false;
    }
              continue;
            } else {
              v.mesh.rotation.set(0, v.targetRotY, 0);
              v.waypoints = [];
              // Xe vừa đỗ xong vào ô -> Chủ xe (và hành khách) bước xuống xe, đi bộ dọc làn xanh vào cửa kính trượt TTTM!
              if (rig?.occupantGroup && rig.occupantGroup.visible) {
                rig.occupantGroup.visible = false;
                const slotObj = this.slotMeshes.get(slotId)?.data || v.slotData;
                this._spawnDriverWalkToMall(slotObj, rig.occupantProfile, this.followSlotId === slotId);
              }
            }
          }
        } else {
          v.mesh.position.addScaledVector(delta.normalize(), step);
        }
      }
    }

    // 3. Animation 8 nhân vật người đi bộ 3D vung tay, sải chân & quay mặt đúng hướng
    if (this.showPedestrianLanes) {
      for (const w of this.pedestrianWalkers) {
        const totalDist = Math.max(1, w.start.distanceTo(w.end));
        w.t += (w.speed * dt * w.dir) / totalDist;
        if (w.t >= 1) { w.t = 1; w.dir = -1; }
        else if (w.t <= 0) { w.t = 0; w.dir = 1; }

        w.mesh.position.lerpVectors(w.start, w.end, w.t);
        const lookTarget = w.dir === 1 ? w.end : w.start;
        w.mesh.lookAt(lookTarget.x, w.mesh.position.y, lookTarget.z);

        w.walkPhase = (w.walkPhase || 0) + dt * w.speed * 5.2;
        const swing = Math.sin(w.walkPhase);
        if (w.leftLeg && w.rightLeg) {
          w.leftLeg.rotation.x = swing * 0.62;
          w.rightLeg.rotation.x = -swing * 0.62;
        }
        if (w.leftArm && w.rightArm) {
          w.leftArm.rotation.x = -swing * 0.55;
          w.rightArm.rotation.x = swing * 0.55;
        }
        w.mesh.position.y += Math.abs(swing) * 0.065;
      }
    }

    // 3a. Animation chủ xe & hành khách bước xuống xe đi bộ vào TTTM (hoặc từ TTTM đi ra lấy xe)
    for (let i = this.dynamicWalkers.length - 1; i >= 0; i--) {
      const dw = this.dynamicWalkers[i];
      if (dw.delayLeft > 0) {
        dw.delayLeft -= dt;
        if (dw.delayLeft <= 0) dw.mesh.visible = true;
        continue;
      }
      const target = dw.waypoints[dw.wpIndex];
      if (!target) {
        this.scene.remove(dw.mesh);
        if (this.followWalker === dw) this.followWalker = null;
        this.dynamicWalkers.splice(i, 1);
        if (dw.onArrive) dw.onArrive();
        continue;
      }
      const dx = target.x - dw.mesh.position.x;
      const dz = target.z - dw.mesh.position.z;
      const dist = Math.hypot(dx, dz);
      const step = dw.speed * dt;
      if (dist <= step) {
        dw.mesh.position.set(target.x, target.y, target.z);
        dw.wpIndex += 1;
        if (dw.wpIndex >= dw.waypoints.length) {
          this.scene.remove(dw.mesh);
          if (this.followWalker === dw) this.followWalker = null;
          this.dynamicWalkers.splice(i, 1);
          if (dw.onArrive) dw.onArrive();
          continue;
        }
      } else {
        dw.mesh.position.x += (dx / dist) * step;
        dw.mesh.position.z += (dz / dist) * step;
        dw.mesh.position.y = target.y;
        dw.mesh.lookAt(target.x, dw.mesh.position.y, target.z);
      }

      dw.walkPhase += dt * dw.speed * 2.6;
      const swing = Math.sin(dw.walkPhase);
      if (dw.leftLeg && dw.rightLeg) {
        dw.leftLeg.rotation.x = swing * 0.65;
        dw.rightLeg.rotation.x = -swing * 0.65;
      }
      if (dw.leftArm && dw.rightArm) {
        dw.leftArm.rotation.x = -swing * 0.58;
        dw.rightArm.rotation.x = swing * 0.58;
      }
      dw.mesh.position.y += Math.abs(swing) * 0.065;
    }

    // 3b. Dòng xe lưu thông đại lộ bên ngoài khuôn viên (có quay bánh!)
    for (const car of this.ambientTraffic) {
      const totalDist = Math.max(1, car.start.distanceTo(car.end));
      const step = car.speed * dt;
      car.t = (car.t + step / totalDist) % 1.0;
      car.mesh.position.lerpVectors(car.start, car.end, car.t);
      if (car.mesh.userData?.rig) {
        for (const w of car.mesh.userData.rig.wheelMeshes) w.mesh.rotation.x += step / w.radius;
      }
    }

    // 3b2. Thời tiết động: Mây 3D trôi trên Sky Dome + Hạt mưa rơi khi bật Trời Mưa
    if (this.weatherSys) {
      for (const cl of this.weatherSys.clouds) {
        cl.mesh.position.x += cl.speed * dt;
        if (cl.mesh.position.x > 240) cl.mesh.position.x = -240;
      }
      if (this.weatherMode === "RAIN" && this.weatherSys.rainGeo) {
        const pos = this.weatherSys.rainGeo.attributes.position.array;
        for (let i = 1; i < pos.length; i += 3) {
          pos[i] -= 48 * dt;
          if (pos[i] < 0) pos[i] = 82;
        }
        this.weatherSys.rainGeo.attributes.position.needsUpdate = true;
      }
    }

    // 3c. Hiệu ứng gợn sáng nhẹ trên 2 hồ nước quảng trường (ở chế độ PBR)
    for (const wm of this.waterMeshes) {
      if (wm.material && wm.material.envMapIntensity !== undefined) {
        wm.material.envMapIntensity = 1.85 + Math.sin(now * 0.0025) * 0.25;
      }
    }

    // 3d. Cửa kính trượt tự động 4 sảnh TTTM tự mở khi có người đi bộ HOẶC chủ xe bước tới gần (< 9.5m)
    for (const d of this.mallDoors) {
      let someoneNear = false;
      if (this.showPedestrianLanes) {
        for (const w of this.pedestrianWalkers) {
          if (w.mesh.position.distanceTo(d.worldPos) < 9.5) {
            someoneNear = true;
            break;
          }
        }
      }
      if (!someoneNear) {
        for (const dw of this.dynamicWalkers) {
          if (dw.mesh.visible && dw.mesh.position.distanceTo(d.worldPos) < 9.5) {
            someoneNear = true;
            break;
          }
        }
      }
      const targetOpen = someoneNear ? 1 : 0;
      d.openFactor += (targetOpen - d.openFactor) * 0.1;
      d.leftDoor.leaf.position.x = d.leftDoor.closedX + (d.leftDoor.openX - d.leftDoor.closedX) * d.openFactor;
      d.rightDoor.leaf.position.x = d.rightDoor.closedX + (d.rightDoor.openX - d.rightDoor.closedX) * d.openFactor;
    }

    // 4. Chế độ Lái thử Góc nhìn Thứ nhất (Driver POV: W/A/S/D) HOẶC Camera bám theo xe 3D
    if (this.driverPovEnabled && this.driverCar) {
      const accel = (this.driverKeys.w ? 24 : 0) - (this.driverKeys.s ? 20 : 0);
      this.driverSpeed += accel * dt;
      this.driverSpeed *= Math.pow(0.18, dt); // Ma sát giảm tốc tự nhiên
      this.driverSpeed = Math.max(-10, Math.min(24, this.driverSpeed));

      const steerInput = (this.driverKeys.a ? 1 : 0) - (this.driverKeys.d ? 1 : 0);
      this.driverSteer += (steerInput * 0.45 - this.driverSteer) * 0.2;
      if (Math.abs(this.driverSpeed) > 0.25) {
        this.driverCar.rotation.y += steerInput * 1.85 * dt * Math.sign(this.driverSpeed);
      }

      const fwd = new THREE.Vector3(Math.sin(this.driverCar.rotation.y), 0, Math.cos(this.driverCar.rotation.y));
      this.driverCar.position.addScaledVector(fwd, this.driverSpeed * dt);
      // Giới hạn không lái ra ngoài khuôn viên
      this.driverCar.position.x = Math.max(-114, Math.min(114, this.driverCar.position.x));
      this.driverCar.position.z = Math.max(-102, Math.min(104, this.driverCar.position.z));

      const drig = this.driverCar.userData.rig;
      if (drig) {
        for (const w of drig.wheelMeshes) w.mesh.rotation.x += (this.driverSpeed * dt) / w.radius;
        for (const p of drig.frontSteerPivots) p.rotation.y = this.driverSteer;
        for (const m of drig.reverseLights) m.emissiveIntensity = this.driverSpeed < -0.3 ? 3.2 : 0;
      }

      // Tự động nâng Barrier bất kỳ Chốt nào khi xe lái thử chạy tới gần (< 10m)!
      for (const [gk, gp] of Object.entries(GATE_PATHS)) {
        const dGate = Math.hypot(this.driverCar.position.x - gp.gate[0], this.driverCar.position.z - gp.gate[2]);
        if (dGate < 10.5) this.barrierTimers[gk] = now + 2200;
      }

      // Đặt camera ngay vị trí mắt tài xế trong cabin nhìn qua nắp capo!
      const eyePos = this.driverCar.position.clone().add(new THREE.Vector3(0, 1.55, 0)).addScaledVector(fwd, 0.35);
      const lookPt = eyePos.clone().addScaledVector(fwd, 14).add(new THREE.Vector3(0, -0.35, 0));
      this.camera.position.lerp(eyePos, 0.35);
      this.camera.lookAt(lookPt);
    } else if (this.autoFollowVehicle && !this.userDraggingCamera && this.followWalker) {
      const p = this.followWalker.mesh.position;
      const desiredCam = new THREE.Vector3(p.x + 14, p.y + 15, p.z + 18);
      this.camera.position.lerp(desiredCam, 0.06);
      this.controls.target.lerp(new THREE.Vector3(p.x, p.y + 1.1, p.z), 0.1);
    } else if ((this.autoFollowVehicle || this.forceFollowExit) && !this.userDraggingCamera && this.followSlotId !== null) {
      const fv = this.vehicleMeshes.get(this.followSlotId);
      if (fv) {
        const p = fv.mesh.position;
        const desiredCam = this._computeFollowCameraPos(p);
        this.camera.position.lerp(desiredCam, this.forceFollowExit ? 0.11 : 0.07);
        this.controls.target.lerp(new THREE.Vector3(p.x, p.y + 0.9, p.z), this.forceFollowExit ? 0.16 : 0.10);
      } else {
        this.followSlotId = null;
        this.forceFollowExit = false;
      }
    }

    // 5. Render song song màn hình CCTV tách riêng (hỗ trợ 1 Cam Full & Lưới đa màn hình Quad-View 2×2!)
    const cctvInterval = this.cctvLayoutMode === "SINGLE" ? 66 : 110;
    if (this.cctvMonitorEnabled && this.cctvCtx && this.cctvCamera && now - this._lastCctvRender >= cctvInterval) {
      this._lastCctvRender = now;
      const cw = this.cctvCanvas.width;
      const ch = this.cctvCanvas.height;

      if (this.cctvLayoutMode === "SINGLE") {
        this.cctvCamera.aspect = cw / ch;
        this.cctvCamera.updateProjectionMatrix();
        this.renderer.render(this.scene, this.cctvCamera);
        this.cctvCtx.drawImage(this.renderer.domElement, 0, 0, cw, ch);
      } else {
        const quadKeys =
          this.cctvLayoutMode === "QUAD_MOTO"
            ? ["CAM-A-IN", "CAM-B-IN", "CAM-C-IN", "CAM-D-IN"]
            : ["CAM-CAR1-IN", "CAM-CAR2-IN", "CAM-EV-IN", "CAM-EVMOTO-IN"];
        const hw = cw / 2;
        const hh = ch / 2;
        this.cctvCamera.aspect = hw / hh;
        this.cctvCamera.updateProjectionMatrix();

        for (let qi = 0; qi < 4; qi++) {
          const camInfo = CCTV_CAMERAS[quadKeys[qi]];
          if (!camInfo) continue;
          this.cctvCamera.position.set(...camInfo.pos);
          this.cctvCamera.lookAt(...camInfo.target);
          this.renderer.render(this.scene, this.cctvCamera);
          const ox = (qi % 2) * hw;
          const oy = Math.floor(qi / 2) * hh;
          this.cctvCtx.drawImage(this.renderer.domElement, ox, oy, hw, hh);

          // Nhãn góc từng ô trong lưới 4 Camera
          this.cctvCtx.fillStyle = "rgba(2, 6, 23, 0.78)";
          this.cctvCtx.fillRect(ox + 8, oy + 8, 250, 26);
          this.cctvCtx.fillStyle = "#ef4444";
          this.cctvCtx.beginPath();
          this.cctvCtx.arc(ox + 20, oy + 21, 5, 0, Math.PI * 2);
          this.cctvCtx.fill();
          this.cctvCtx.fillStyle = "#f8fafc";
          this.cctvCtx.font = "bold 13px Consolas, monospace";
          this.cctvCtx.fillText(camInfo.label, ox + 32, oy + 25);
        }
        // Đường chia lưới 2×2 sắc nét
        this.cctvCtx.strokeStyle = "#1e293b";
        this.cctvCtx.lineWidth = 4;
        this.cctvCtx.beginPath();
        this.cctvCtx.moveTo(hw, 0);
        this.cctvCtx.lineTo(hw, ch);
        this.cctvCtx.moveTo(0, hh);
        this.cctvCtx.lineTo(cw, hh);
        this.cctvCtx.stroke();
        // Khôi phục vị trí camera single
        this._updateCctvCameraPose(this.activeCctvKey);
      }
    }

    // 6. Đồng bộ trạng thái Barrier (ĐÓNG / ĐANG MỞ / KHÓA CẢNH BÁO) lên HUD CCTV
    if (this.cctvMonitorEnabled && this.activeCctvKey) {
      const isAlert = now < (this.cctvAlerts[this.activeCctvKey] || 0);
      const isOpen = !isAlert && now < (this.barrierTimers[this.activeCctvKey] || 0);
      const stateKey = isAlert ? "ALERT" : isOpen ? "OPEN" : "CLOSED";
      if (stateKey !== this._lastCctvBarrierState) {
        this._lastCctvBarrierState = stateKey;
        this.onCctvTelemetry({ barrierState: stateKey });
      }
    }

    if (!this.driverPovEnabled) this.controls.update();
    this.renderer.render(this.scene, this.camera);
  }

  /**
   * Giả lập 1 xe đỗ trái phép (không Check-in ở cổng) vào ô trống đầu tiên của khu `zoneCode`
   * để kiểm chứng Camera trên trần AI tự phát hiện DRIFT và tự cập nhật DB/3D!
   */
  spawnUnauthorizedTestVehicle(zoneCode = "CAR-1") {
    for (const entry of this.slotMeshes.values()) {
      const s = entry.data;
      if (zoneCode !== "ALL" && s.zone_code !== zoneCode) continue;
      if (s.status !== "AVAILABLE" || this.vehicleMeshes.has(s.id)) continue;

      const fakeSlot = {
        ...s,
        active_plate: "99Z-000.00",
        active_vehicle_type: s.vehicle_type_allowed || "CAR",
      };
      this._spawnVehicleAtSlot(fakeSlot, false, "CAM-CAR1-IN", "#ef4444");
      const v = this.vehicleMeshes.get(s.id);
      if (v) v.unauthorizedTest = true;
      this.focusOnSlotCode(s.slot_code);
      return { slot_code: s.slot_code, zone_code: s.zone_code };
    }
    return null;
  }

  /**
   * Chụp 1 khung hình trực tiếp từ Camera CCTV gắn dưới trần khu vực `zoneCode`
   * và chiếu chính xác 4 góc của từng ô đỗ trong khu sang tọa độ đa giác pixel ROI (720x440)
   * để gửi sang Backend AI (`POST /api/ai/slots/scan`) phân loại EMPTY / OCCUPIED.
   */
  async captureOverheadCameraFrame(zoneCode = "CAR-1") {
    const targetSlots = [];
    for (const entry of this.slotMeshes.values()) {
      if (zoneCode === "ALL" || entry.data.zone_code === zoneCode) {
        targetSlots.push(entry.data);
      }
    }
    if (!targetSlots.length) return null;

    let minX = Infinity, maxX = -Infinity, minZ = Infinity, maxZ = -Infinity;
    for (const s of targetSlots) {
      if (s.pos_x < minX) minX = s.pos_x;
      if (s.pos_x > maxX) maxX = s.pos_x;
      if (s.pos_z < minZ) minZ = s.pos_z;
      if (s.pos_z > maxZ) maxZ = s.pos_z;
    }

    const cx = (minX + maxX) / 2;
    const cz = (minZ + maxZ) / 2;
    const spanX = Math.max(18, maxX - minX + 12);
    const spanZ = Math.max(12, maxZ - minZ + 12);

    const outW = 720;
    const outH = 440;
    const aspect = outW / outH;
    let halfW = spanX / 2;
    let halfH = spanZ / 2;
    if (halfW / halfH < aspect) {
      halfW = halfH * aspect;
    } else {
      halfH = halfW / aspect;
    }

    const orthoCam = new THREE.OrthographicCamera(-halfW, halfW, halfH, -halfH, 1, 140);
    orthoCam.position.set(cx, 52, cz);
    orthoCam.up.set(0, 0, -1);
    orthoCam.lookAt(cx, 0, cz);
    orthoCam.updateMatrixWorld(true);
    orthoCam.updateProjectionMatrix();

    // Tạm ẩn mái che (camera trần được lắp BÊN DƯỚI mái che nhìn thẳng xuống các ô đỗ)
    const prevCanopyVis = this.canopyGroup ? this.canopyGroup.visible : false;
    if (this.canopyGroup) this.canopyGroup.visible = false;

    const prevW = this.renderer.domElement.width;
    const prevH = this.renderer.domElement.height;
    const prevPixelRatio = this.renderer.getPixelRatio();

    this.renderer.setPixelRatio(1);
    this.renderer.setSize(outW, outH, false);
    this.renderer.render(this.scene, orthoCam);

    const offCanvas = document.createElement("canvas");
    offCanvas.width = outW;
    offCanvas.height = outH;
    offCanvas.getContext("2d").drawImage(this.renderer.domElement, 0, 0, outW, outH);

    // Khôi phục renderer & mái che ngay lập tức
    if (this.canopyGroup) this.canopyGroup.visible = prevCanopyVis;
    this.renderer.setPixelRatio(prevPixelRatio);
    this.renderer.setSize(prevW / prevPixelRatio, prevH / prevPixelRatio, false);
    this.renderer.render(this.scene, this.camera);

    // Chiếu tọa độ 4 góc 3D của từng ô đỗ sang đa giác pixel ROI 2D
    const slotRois = {};
    const cornerVec = new THREE.Vector3();
    for (const s of targetSlots) {
      const isMoto = s.vehicle_type_allowed === "MOTORBIKE" || s.vehicle_type_allowed === "E_MOTORBIKE";
      const hw = isMoto ? 0.72 : 1.38;
      const hl = isMoto ? 1.15 : 2.68;
      const rot = s.rot_y || 0;
      const cosR = Math.cos(rot);
      const sinR = Math.sin(rot);
      const localCorners = [
        [-hw, -hl],
        [hw, -hl],
        [hw, hl],
        [-hw, hl],
      ];
      slotRois[s.slot_code] = localCorners.map(([lx, lz]) => {
        const wx = s.pos_x + lx * cosR + lz * sinR;
        const wz = s.pos_z - lx * sinR + lz * cosR;
        cornerVec.set(wx, 0.08, wz).project(orthoCam);
        const px = Math.round(((cornerVec.x + 1) * 0.5) * outW);
        const py = Math.round(((1 - cornerVec.y) * 0.5) * outH);
        return [px, py];
      });
    }

    const blob = await new Promise((resolve) => offCanvas.toBlob(resolve, "image/jpeg", 0.92));
    return { blob, slotRois, zoneCode, slotCount: targetSlots.length };
  }
}
