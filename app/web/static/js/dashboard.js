/**
 * app/web/static/js/dashboard.js
 * ============================================================================
 * Kết nối Giao diện điều khiển <-> REST API FastAPI <-> WebSocket <-> 3D Scene.
 */

import { ParkingScene3D } from "./scene3d.js?v=30";

// ==============================================================================
// TỰ ĐỘNG ĐÍNH KÈM JWT BEARER TOKEN CHO MỌI YÊU CẦU /api/...
// ==============================================================================
const JWT_STORAGE_KEY = "grc_jwt_token";
const _nativeFetch = window.fetch.bind(window);
window.fetch = async (input, init = {}) => {
  const url = typeof input === "string" ? input : input?.url || "";
  const isApi = url.startsWith("/api/") || url.includes("/api/");
  if (isApi) {
    const token = localStorage.getItem(JWT_STORAGE_KEY);
    if (token) {
      const headers = new Headers(init.headers || {});
      if (!headers.has("Authorization")) {
        headers.set("Authorization", `Bearer ${token}`);
      }
      init = { ...init, headers };
    }
  }
  const resp = await _nativeFetch(input, init);
  if (isApi && resp.status === 401 && !url.includes("/api/auth/login")) {
    localStorage.removeItem(JWT_STORAGE_KEY);
    window.location.href = "/login?error=staff_only";
  }
  return resp;
};

const el = {
  aiBadge: document.getElementById("ai-badge"),
  wsBadge: document.getElementById("ws-badge"),
  modelBadge: document.getElementById("model-badge"),
  kpiTotal: document.getElementById("kpi-total"),
  kpiAvailable: document.getElementById("kpi-available"),
  kpiOccupied: document.getElementById("kpi-occupied"),
  kpiRate: document.getElementById("kpi-rate"),
  kpiRevenue: document.getElementById("kpi-revenue"),
  kpiConf: document.getElementById("kpi-conf"),
  canvas3d: document.getElementById("canvas-3d-container"),
  tooltip: document.getElementById("slot-tooltip"),
  modelUpload: document.getElementById("model-upload-input"),
  btnFollowToggle: document.getElementById("btn-follow-toggle"),
  btnPedestrianToggle: document.getElementById("btn-pedestrian-toggle"),
  btnCalibrate: document.getElementById("btn-calibrate-toggle"),
  calibrateBar: document.getElementById("calibrate-bar"),
  calibrateSelect: document.getElementById("calibrate-slot-select"),
  btnRotateSlot: document.getElementById("btn-rotate-slot"),
  btnResetCam: document.getElementById("btn-reset-cam"),
  lprImageInput: document.getElementById("lpr-image-input"),
  inputPlate: document.getElementById("input-plate"),
  inputVehicleType: document.getElementById("input-vehicle-type"),
  inputGate: document.getElementById("input-gate"),
  floorBtns: document.querySelectorAll(".floor-btn"),
  themeBtns: document.querySelectorAll(".theme-btn"),
  cctvBtns: document.querySelectorAll(".cctv-cam-card"),
  cctvDirBtns: document.querySelectorAll(".cctv-dir-btn"),
  cctvLayoutBtns: document.querySelectorAll(".cctv-layout-btn"),
  btnWeatherToggle: document.getElementById("btn-weather-toggle"),
  btnDriverPov: document.getElementById("btn-driver-pov"),
  btnTimelapseToggle: document.getElementById("btn-timelapse-toggle"),
  btnRushHour: document.getElementById("btn-rush-hour"),
  btnClearLot: document.getElementById("btn-clear-lot"),
  timelapseBar: document.getElementById("timelapse-bar"),
  btnTlPlay: document.getElementById("btn-tl-play"),
  tlSlider: document.getElementById("tl-slider"),
  tlTimeLabel: document.getElementById("tl-time-label"),
  tlCountLabel: document.getElementById("tl-count-label"),
  btnTlClose: document.getElementById("btn-tl-close"),
  modeBanner3d: document.getElementById("mode-banner-3d"),
  cctvLiveCanvas: document.getElementById("cctv-live-canvas"),
  cctvStandaloneBody: document.getElementById("cctv-standalone-body"),
  btnCctvAutoSwitch: document.getElementById("btn-cctv-auto-switch"),
  btnCctvCollapse: document.getElementById("btn-cctv-collapse"),
  cctvHud: document.getElementById("cctv-hud"),
  cctvCamLabel: document.getElementById("cctv-cam-label"),
  cctvClock: document.getElementById("cctv-clock"),
  cctvBarrierState: document.getElementById("cctv-barrier-state"),
  cctvLastPlate: document.getElementById("cctv-last-plate"),
  tabBtns: document.querySelectorAll(".tab-btn"),
  tabPanes: {
    upload: document.getElementById("tab-upload"),
    webcam: document.getElementById("tab-webcam"),
    demo: document.getElementById("tab-demo"),
    rtsp: document.getElementById("tab-rtsp"),
  },
  webcamVideo: document.getElementById("webcam-video"),
  webcamMjpeg: document.getElementById("webcam-mjpeg"),
  webcamOverlay: document.getElementById("webcam-overlay"),
  webcamStatus: document.getElementById("webcam-status"),
  btnWebcamToggle: document.getElementById("btn-webcam-toggle"),
  btnWebcamScan: document.getElementById("btn-webcam-scan"),
  btnWebcamAuto: document.getElementById("btn-webcam-auto"),
  demoSampleSelect: document.getElementById("demo-sample-select"),
  demoSampleThumb: document.getElementById("demo-sample-thumb"),
  btnDemoScan: document.getElementById("btn-demo-scan"),
  inputRtspUrl: document.getElementById("input-rtsp-url"),
  btnRtspScan: document.getElementById("btn-rtsp-scan"),
  btnAiScan: document.getElementById("btn-ai-scan"),
  btnCheckin: document.getElementById("btn-checkin"),
  btnCheckout: document.getElementById("btn-checkout"),
  lprPreviewBox: document.getElementById("lpr-preview-box"),
  lprPreviewImg: document.getElementById("lpr-preview-img"),
  lprFaceImg: document.getElementById("lpr-face-img"),
  lprPreviewMeta: document.getElementById("lpr-preview-meta"),
  alertBox: document.getElementById("action-alert"),
  dataflowList: document.getElementById("dataflow-list"),
  activeCount: document.getElementById("active-count"),
  activeBody: document.getElementById("active-sessions-body"),
  checkoutModal: document.getElementById("checkout-modal"),
  btnCloseModal: document.getElementById("btn-close-modal"),
  verifyPlateIn: document.getElementById("verify-plate-in"),
  verifyMeta: document.getElementById("verify-meta"),
  verifyFee: document.getElementById("verify-fee"),
  verifyDuration: document.getElementById("verify-duration"),
  verifyImgWrap: document.getElementById("verify-img-wrap"),
  verifyEntryImg: document.getElementById("verify-entry-img"),
  verifyPlateOut: document.getElementById("verify-plate-out"),
  verifyPayMethod: document.getElementById("verify-pay-method"),
  verifyAlert: document.getElementById("verify-alert"),
  btnTestMismatch: document.getElementById("btn-test-mismatch"),
  btnConfirmCheckout: document.getElementById("btn-confirm-checkout"),
  verifyFreeDemoBar: document.getElementById("verify-free-demo-bar"),
  btnSim2h: document.getElementById("btn-sim-2h"),
  vietqrPanel: document.getElementById("vietqr-panel"),
  vietqrImg: document.getElementById("vietqr-img"),
  vietqrCanvas: document.getElementById("vietqr-canvas"),
  vietqrStatusPill: document.getElementById("vietqr-status-pill"),
  vqrBank: document.getElementById("vqr-bank"),
  vqrAccNo: document.getElementById("vqr-acc-no"),
  vqrAccName: document.getElementById("vqr-acc-name"),
  vqrAmount: document.getElementById("vqr-amount"),
  vqrContent: document.getElementById("vqr-content"),
  btnCopyVqr: document.getElementById("btn-copy-vqr"),
  vqrWebhookUrl: document.getElementById("vqr-webhook-url"),
  vqrWebhookProvider: document.getElementById("vqr-webhook-provider"),
  btnSimWebhookPaid: document.getElementById("btn-sim-webhook-paid"),
  verifyExitPhotoInput: document.getElementById("verify-exit-photo-input"),
  verifyFaceIn: document.getElementById("verify-face-in"),
  verifyFaceInEmpty: document.getElementById("verify-face-in-empty"),
  verifyAttrIn: document.getElementById("verify-attr-in"),
  verifyFaceOut: document.getElementById("verify-face-out"),
  verifyFaceOutEmpty: document.getElementById("verify-face-out-empty"),
  verifyAttrOut: document.getElementById("verify-attr-out"),
  verifyDualStatus: document.getElementById("verify-dual-status"),
  btnTestFraudAttr: document.getElementById("btn-test-fraud-attr"),
  ceilingZoneSelect: document.getElementById("ceiling-zone-select"),
  btnCeilingScan: document.getElementById("btn-ceiling-scan"),
  ceilingPhotoInput: document.getElementById("ceiling-photo-input"),
  btnSpawnUnauth: document.getElementById("btn-spawn-unauth"),
  chkCeilingAutoSync: document.getElementById("chk-ceiling-autosync"),
  btnCeilingAuto: document.getElementById("btn-ceiling-auto"),
  ceilingAiImg: document.getElementById("ceiling-ai-img"),
  ceilingPlaceholder: document.getElementById("ceiling-placeholder"),
  caiScanned: document.getElementById("cai-scanned"),
  caiOccupied: document.getElementById("cai-occupied"),
  caiAvailable: document.getElementById("cai-available"),
  caiDrift: document.getElementById("cai-drift"),
  ceilingAiSummary: document.getElementById("ceiling-ai-summary"),
  ceilingDriftList: document.getElementById("ceiling-drift-list"),
  actTabBtns: document.querySelectorAll(".act-tab-btn"),
  actPaneSessions: document.getElementById("act-pane-sessions"),
  actPaneDataflow: document.getElementById("act-pane-dataflow"),
  dataflowDot: document.getElementById("dataflow-dot"),
  hubTabBtns: document.querySelectorAll(".hub-tab-btn"),
  monitorHubBody: document.getElementById("monitor-hub-body"),
  hubPaneCctv: document.getElementById("hub-pane-cctv"),
  hubPaneCeiling: document.getElementById("hub-pane-ceiling"),
  authUserPill: document.getElementById("auth-user-pill"),
  btnGuardLogout: document.getElementById("btn-guard-logout"),
  wrapModelUpload: document.getElementById("wrap-model-upload"),
};

let calibrateEnabled = false;
let autoFollowEnabled = true;
let pedestrianEnabled = true;
let cctvAutoSwitchEnabled = true;
let cctvCollapsed = false;
let activeCctvGate = "CAR1";
let activeCctvDir = "IN";
let activeHubTab = "cctv";
let weatherMode = "SUNNY";
let driverPovEnabled = false;
let timelapseOpen = false;
let timelapsePlaying = false;
let timelapseTimer = null;
let timelapseEvents = [];
let slotsCache = [];
let pendingCheckoutVerify = null;
let pendingExitScan = null;
let paymentPollTimer = null;
let ceilingAutoTimer = null;
let rushHourActive = false;
let rushHourTimer = null;
let currentUser = null;
let qrLibPromise = null;
let webcamStream = null;
let webcamMode = "off"; // off | browser | opencv
let autoScanTimer = null;
let autoScanBusy = false;
let lastCapturedImageUrl = null;
let lastAiMeta = null;

const scene3d = new ParkingScene3D(el.canvas3d, {
  cctvCanvas: el.cctvLiveCanvas,
  onSlotHover: (slot) => {
    if (!slot) {
      el.tooltip.classList.add("hidden");
      return;
    }
    el.tooltip.classList.remove("hidden");
    el.tooltip.innerHTML = `
      <strong>Ô ${slot.slot_code}</strong> (${slot.zone_code})<br/>
      Trạng thái: <b>${slot.status}</b><br/>
      ${slot.active_plate ? `Biển số: <b>${slot.active_plate}</b><br/>Mã vé: ${slot.active_ticket}` : "Sẵn sàng đón xe"}<br/>
      Tọa độ 3D: (${slot.pos_x.toFixed(1)}, ${slot.pos_y.toFixed(1)}, ${slot.pos_z.toFixed(1)})
    `;
  },
  onSlotCalibrated: async (transform) => {
    await saveSlotTransform(transform);
  },
  onCctvChange: ({ camKey, label, gateCode }) => {
    // Tách mã CAM-<GATE>-<IN|OUT> để highlight đúng thẻ Chốt & tab Làn VÀO/RA
    if (camKey) {
      const m = camKey.match(/^CAM-([A-Z0-9]+)-(IN|OUT)$/);
      if (m) {
        activeCctvGate = m[1];
        activeCctvDir = m[2];
      }
    }
    el.cctvBtns.forEach((b) => {
      b.classList.toggle("is-active", b.getAttribute("data-gate") === activeCctvGate);
    });
    el.cctvDirBtns.forEach((b) => {
      const isAct = b.getAttribute("data-dir") === activeCctvDir;
      b.classList.toggle("btn-primary", isAct);
      b.classList.toggle("btn-outline", !isAct);
    });
    if (el.cctvCamLabel && label) el.cctvCamLabel.textContent = label;
    if (gateCode && el.inputGate) el.inputGate.value = gateCode;
  },
  onCctvTelemetry: ({ barrierState, plateText }) => {
    if (barrierState && el.cctvBarrierState) {
      el.cctvBarrierState.classList.remove("is-open", "is-alert");
      if (barrierState === "OPEN") {
        el.cctvBarrierState.textContent = "BARRIER: ĐANG MỞ (CHO XE QUA)";
        el.cctvBarrierState.classList.add("is-open");
      } else if (barrierState === "ALERT") {
        el.cctvBarrierState.textContent = "CẢNH BÁO AN NINH: KHÓA CỨNG BARRIER!";
        el.cctvBarrierState.classList.add("is-alert");
      } else {
        el.cctvBarrierState.textContent = "BARRIER: ĐÓNG (CHỜ XÁC THỰC)";
      }
    }
    if (plateText && el.cctvLastPlate) {
      el.cctvLastPlate.textContent = plateText;
    }
  },
});

// Đồng hồ thời gian thực trên khung HUD phòng bảo vệ CCTV
setInterval(() => {
  if (!el.cctvClock || el.cctvHud?.classList.contains("hidden")) return;
  const now = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  el.cctvClock.textContent =
    `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())} ` +
    `${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`;
}, 500);

function showAlert(msg, isError = false) {
  el.alertBox.textContent = msg;
  el.alertBox.className = `alert ${isError ? "alert-err" : "alert-ok"}`;
}

function renderDataFlowTrace(steps = []) {
  if (!steps.length) return;
  el.dataflowList.innerHTML = steps.map((s) => `<li>${s}</li>`).join("");
  if (el.actPaneDataflow?.classList.contains("hidden")) {
    el.dataflowDot?.classList.remove("hidden");
  }
}

async function saveSlotTransform({ slot_id, pos_x, pos_y, pos_z, rot_y }) {
  const res = await fetch(`/api/slots/${slot_id}/transform`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ pos_x, pos_y, pos_z, rot_y }),
  });
  if (res.ok) {
    const data = await res.json();
    showAlert(`Đã lưu tọa độ 3D cho ô ${data.slot_code}: (${data.pos_x}, ${data.pos_y}, ${data.pos_z})`);
  }
}

async function refreshAllData() {
  const [statsRes, slotsRes, sessionsRes] = await Promise.all([
    fetch("/api/stats"),
    fetch("/api/slots"),
    fetch("/api/sessions?status=ACTIVE&limit=30"),
  ]);

  if (statsRes.ok) {
    const s = await statsRes.json();
    el.kpiTotal.textContent = s.total_slots;
    el.kpiAvailable.textContent = s.available_slots;
    el.kpiOccupied.textContent = s.occupied_slots;
    el.kpiRate.textContent = `${s.occupancy_rate_percent}%`;
    el.kpiRevenue.textContent = `${s.today_revenue_vnd.toLocaleString("vi-VN")} đ`;
    el.kpiConf.textContent = `${(s.avg_lpr_confidence * 100).toFixed(1)}%`;
  }

  if (slotsRes.ok) {
    slotsCache = await slotsRes.json();
    scene3d.syncSlots(slotsCache);
    if (el.calibrateSelect.options.length === 0) {
      el.calibrateSelect.innerHTML = slotsCache
        .map((sl) => `<option value="${sl.id}">${sl.slot_code} (${sl.zone_code})</option>`)
        .join("");
    }
  }

  if (sessionsRes.ok) {
    const sessions = await sessionsRes.json();
    el.activeCount.textContent = sessions.length;
    if (sessions.length === 0) {
      el.activeBody.innerHTML = `<tr><td colspan="4" class="muted center">Chưa có xe đang gửi</td></tr>`;
    } else {
      el.activeBody.innerHTML = sessions
        .map(
          (sess) => `
          <tr>
            <td><button class="slot-link" data-focus-slot="${sess.slot_code}" title="Zoom 3D tới ô ${sess.slot_code}">${sess.slot_code}</button></td>
            <td>${sess.plate_snapshot_in}</td>
            <td>${sess.membership_type}</td>
            <td><button class="btn btn-danger btn-sm" data-checkout-plate="${sess.plate_snapshot_in}">Cho ra</button></td>
          </tr>`
        )
        .join("");
    }
  }
}

async function loadAiStatusAndDemos() {
  const [aiRes, demoRes] = await Promise.all([
    fetch("/api/ai/status"),
    fetch("/api/demo/sample-images?limit=24"),
  ]);

  if (aiRes.ok && el.aiBadge) {
    const ai = await aiRes.json();
    el.aiBadge.textContent = ai.weights_found
      ? `AI: ${ai.engine_name} (${ai.weights_file} · ${ai.device})`
      : `AI: ${ai.engine_name}`;
    el.aiBadge.className = ai.weights_found ? "badge badge-ok" : "badge badge-warn";
  }

  if (demoRes.ok && el.demoSampleSelect) {
    const demo = await demoRes.json();
    if (demo.available && demo.images.length) {
      el.demoSampleSelect.innerHTML = demo.images
        .map((img) => `<option value="${img.filename}" data-url="${img.url}" data-vtype="${img.vehicle_hint}">[${img.vehicle_hint}] ${img.filename}</option>`)
        .join("");
      const first = demo.images[0];
      el.demoSampleThumb.src = first.url;
      el.demoSampleThumb.classList.remove("hidden");
    } else {
      el.demoSampleSelect.innerHTML = `<option value="">Chưa có ảnh trong tập Test</option>`;
    }
  }
}

function applyLprPreview(data) {
  lastAiMeta = data;
  lastCapturedImageUrl = data.annotated_image_url || null;
  if (data.plate_number) el.inputPlate.value = data.plate_number;

  // Tự động đồng bộ Loại phương tiện & Chốt đề xuất theo Vehicle Attributes AI
  if (data.detected_vehicle_type && el.inputVehicleType) {
    el.inputVehicleType.value = data.detected_vehicle_type;
    if (el.inputGate) {
      if (data.detected_vehicle_type === "E_MOTORBIKE") el.inputGate.value = "EVMOTO";
      else if (data.detected_vehicle_type === "MOTORBIKE" && !["A", "B", "C", "D"].includes(el.inputGate.value)) el.inputGate.value = "A";
      else if (data.detected_vehicle_type === "CAR" && !["CAR1", "CAR2", "EV"].includes(el.inputGate.value)) el.inputGate.value = "CAR1";
    }
  }

  el.lprPreviewBox.classList.remove("hidden");
  if (data.annotated_image_url) el.lprPreviewImg.src = data.annotated_image_url;
  if (el.lprFaceImg) {
    if (data.face_image_url) {
      el.lprFaceImg.src = data.face_image_url;
      el.lprFaceImg.classList.remove("hidden");
    } else {
      el.lprFaceImg.classList.add("hidden");
    }
  }

  const colorDot = data.vehicle_color
    ? `<span style="display:inline-block;width:10px;height:10px;border-radius:50%;background:${data.vehicle_color};vertical-align:middle;margin-right:4px;border:1px solid #fff"></span>`
    : "";
  el.lprPreviewMeta.innerHTML = `
    <strong>Biển số:</strong> ${data.plate_number || "(Chưa rõ)"} <span class="muted">[${data.plate_layout}]</span><br/>
    <strong>Phân loại AI:</strong> ${data.detected_vehicle_type || "—"} · ${data.vehicle_body_style || "—"} · ${data.vehicle_brand || "—"}<br/>
    ${data.vehicle_color_name ? `<strong>Màu sơn AI:</strong> ${colorDot}${data.vehicle_color_name} · ` : ""}<strong>Tin cậy:</strong> ${(data.confidence * 100).toFixed(1)}% (${data.inference_ms}ms)<br/>
    <span class="muted">Face Snapshot: ${data.face_image_url ? "Đã chụp & trích xuất Embedding 128D" : "Chưa có"}</span>
  `;
}

function drawWebcamBox(data) {
  const canvas = el.webcamOverlay;
  if (!canvas) return;
  const srcW = webcamMode === "browser" ? el.webcamVideo.videoWidth : (el.webcamMjpeg?.naturalWidth || data?.image_size?.[0] || 640);
  const srcH = webcamMode === "browser" ? el.webcamVideo.videoHeight : (el.webcamMjpeg?.naturalHeight || data?.image_size?.[1] || 360);
  if (!srcW || !srcH) return;
  canvas.width = srcW;
  canvas.height = srcH;
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, canvas.width, canvas.height);

  if (!data || !data.bbox || !data.image_size) return;
  const [x1, y1, x2, y2] = data.bbox;
  const sx = canvas.width / data.image_size[0];
  const sy = canvas.height / data.image_size[1];

  ctx.strokeStyle = "#22c55e";
  ctx.lineWidth = 4;
  ctx.strokeRect(x1 * sx, y1 * sy, (x2 - x1) * sx, (y2 - y1) * sy);

  const tag = `${data.plate_number || data.raw_text || "PLATE"} (${(data.confidence * 100).toFixed(0)}%)`;
  ctx.fillStyle = "#22c55e";
  ctx.fillRect(x1 * sx, Math.max(0, y1 * sy - 28), Math.max(160, tag.length * 10), 28);
  ctx.fillStyle = "#052e16";
  ctx.font = "bold 16px Segoe UI, sans-serif";
  ctx.fillText(tag, x1 * sx + 6, Math.max(20, y1 * sy - 8));
}

async function captureAndScanWebcam() {
  if (webcamMode === "off") {
    showAlert("Hãy bấm 'Bật Webcam' trước khi quét.", true);
    return;
  }

  let res;
  if (webcamMode === "opencv") {
    const fd = new FormData();
    fd.append("source", "0");
    res = await fetch("/api/camera/rtsp-recognize", { method: "POST", body: fd });
  } else {
    if (!webcamStream || !el.webcamVideo.videoWidth) {
      showAlert("Webcam trình duyệt chưa sẵn sàng khung hình.", true);
      return;
    }
    const tmp = document.createElement("canvas");
    tmp.width = el.webcamVideo.videoWidth;
    tmp.height = el.webcamVideo.videoHeight;
    tmp.getContext("2d").drawImage(el.webcamVideo, 0, 0);

    const blob = await new Promise((resolve) => tmp.toBlob(resolve, "image/jpeg", 0.9));
    const fd = new FormData();
    fd.append("file", blob, "webcam_frame.jpg");
    res = await fetch("/api/lpr/recognize", { method: "POST", body: fd });
  }

  if (!res.ok) return;
  const data = await res.json();
  drawWebcamBox(data);
  applyLprPreview(data);
  el.webcamStatus.textContent = data.plate_number
    ? `Phát hiện: ${data.plate_number} (${data.inference_ms}ms)`
    : `Đang quét... (${data.inference_ms}ms)`;
}

async function stopWebcam() {
  if (autoScanTimer) {
    clearInterval(autoScanTimer);
    autoScanTimer = null;
    el.btnWebcamAuto.textContent = "Tự động quét: TẮT";
  }
  if (webcamStream) {
    webcamStream.getTracks().forEach((t) => t.stop());
    webcamStream = null;
    el.webcamVideo.srcObject = null;
  }
  if (webcamMode === "opencv") {
    el.webcamMjpeg.src = "";
    el.webcamMjpeg.classList.add("hidden");
    el.webcamVideo.classList.remove("hidden");
    await fetch("/api/camera/stop", { method: "POST" }).catch(() => {});
  }
  webcamMode = "off";
  const ctx = el.webcamOverlay?.getContext("2d");
  if (ctx) ctx.clearRect(0, 0, el.webcamOverlay.width, el.webcamOverlay.height);
  el.btnWebcamToggle.textContent = "Bật Webcam";
  el.webcamStatus.textContent = "Camera đang tắt";
}

// Chuyển đổi 4 tab nguồn đầu vào
el.tabBtns.forEach((btn) => {
  btn.addEventListener("click", () => {
    const tab = btn.getAttribute("data-tab");
    el.tabBtns.forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    Object.entries(el.tabPanes).forEach(([key, pane]) => {
      pane.classList.toggle("hidden", key !== tab);
    });
  });
});

el.btnWebcamToggle?.addEventListener("click", async () => {
  if (webcamMode !== "off") {
    await stopWebcam();
    return;
  }
  // Lớp 1: Thử mở Webcam trực tiếp qua trình duyệt (WebRTC)
  try {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      throw new Error("Trình duyệt không hỗ trợ getUserMedia trên địa chỉ hiện tại");
    }
    webcamStream = await navigator.mediaDevices.getUserMedia({ video: { width: 1280, height: 720 } });
    webcamMode = "browser";
    el.webcamMjpeg.classList.add("hidden");
    el.webcamVideo.classList.remove("hidden");
    el.webcamVideo.srcObject = webcamStream;
    el.btnWebcamToggle.textContent = "Tắt Webcam";
    el.webcamStatus.textContent = "Webcam Live (Trình duyệt) · Sẵn sàng quét";
    showAlert("Đã bật Webcam thành công! Bấm 'Chụp & Quét AI' hoặc 'Tự động quét'.");
  } catch (browserErr) {
    // Lớp 2: Tự động chuyển sang mở Webcam trực tiếp bằng Python OpenCV Backend (không cần quyền trình duyệt!)
    el.webcamStatus.textContent = "Đang chuyển sang Python OpenCV Webcam...";
    el.webcamVideo.classList.add("hidden");
    el.webcamMjpeg.classList.remove("hidden");
    el.webcamMjpeg.onerror = () => {
      stopWebcam();
      showAlert(
        `Không thể mở Webcam (Trình duyệt: ${browserErr.message}; Python OpenCV cũng không tìm thấy thiết bị Camera). ` +
          "Hãy bật quyền Camera trong Windows Settings -> Privacy -> Camera hoặc dùng tab 'Ảnh Bãi Xe Thật'.",
        true
      );
    };
    el.webcamMjpeg.onload = () => {
      webcamMode = "opencv";
      el.btnWebcamToggle.textContent = "Tắt Webcam";
      el.webcamStatus.textContent = "Webcam Live (Python OpenCV) · Sẵn sàng quét";
      showAlert("Trình duyệt chặn quyền Camera -> Hệ thống đã tự chuyển sang luồng Python OpenCV Webcam thành công!");
    };
    el.webcamMjpeg.src = `/api/camera/stream?source=0&t=${Date.now()}`;
  }
});

el.btnWebcamScan?.addEventListener("click", () => captureAndScanWebcam());

el.btnWebcamAuto?.addEventListener("click", () => {
  if (autoScanTimer) {
    clearInterval(autoScanTimer);
    autoScanTimer = null;
    el.btnWebcamAuto.textContent = "Tự động quét: TẮT";
    return;
  }
  if (webcamMode === "off") {
    showAlert("Vui lòng bật Webcam trước khi bật chế độ Tự động quét.", true);
    return;
  }
  el.btnWebcamAuto.textContent = "Tự động quét: BẬT";
  autoScanTimer = setInterval(async () => {
    if (autoScanBusy) return;
    autoScanBusy = true;
    try {
      await captureAndScanWebcam();
    } finally {
      autoScanBusy = false;
    }
  }, 1800);
});

el.demoSampleSelect?.addEventListener("change", () => {
  const opt = el.demoSampleSelect.selectedOptions[0];
  if (!opt || !opt.value) return;
  el.demoSampleThumb.src = opt.getAttribute("data-url");
  el.demoSampleThumb.classList.remove("hidden");
  const vtype = opt.getAttribute("data-vtype");
  if (vtype) el.inputVehicleType.value = vtype;
});

el.btnDemoScan?.addEventListener("click", async () => {
  const filename = el.demoSampleSelect.value;
  if (!filename) return;
  const origLabel = el.btnDemoScan.textContent;
  el.btnDemoScan.disabled = true;
  el.btnDemoScan.textContent = "Đang quét AI...";
  showAlert(`Đang chạy YOLO11s + EasyOCR trên ảnh bãi xe thật: ${filename}...`);
  try {
    const fd = new FormData();
    fd.append("filename", filename);
    const res = await fetch("/api/demo/recognize-sample", { method: "POST", body: fd });
    const rawText = await res.text();
    let data = {};
    try { data = JSON.parse(rawText); } catch { data = { detail: rawText || `HTTP ${res.status}` }; }
    if (!res.ok) {
      showAlert(data.detail || "Không thể quét ảnh mẫu.", true);
      return;
    }
    applyLprPreview(data);
    showAlert(`AI đọc xong: ${data.plate_number || data.raw_text || "Chưa rõ"} [${data.plate_layout}] (${data.inference_ms}ms)`);
  } catch (err) {
    showAlert(`Lỗi kết nối khi quét AI: ${err.message || err}`, true);
  } finally {
    el.btnDemoScan.disabled = false;
    el.btnDemoScan.textContent = origLabel;
  }
});

el.btnRtspScan?.addEventListener("click", async () => {
  const source = el.inputRtspUrl.value.trim() || "0";
  showAlert(`Đang chụp khung hình từ nguồn Camera '${source}'...`);
  try {
    const fd = new FormData();
    fd.append("source", source);
    const res = await fetch("/api/camera/rtsp-recognize", { method: "POST", body: fd });
    const rawText = await res.text();
    let data = {};
    try { data = JSON.parse(rawText); } catch { data = { detail: rawText || `HTTP ${res.status}` }; }
    if (!res.ok) {
      showAlert(data.detail || "Không kết nối được Camera RTSP/USB.", true);
      return;
    }
    applyLprPreview(data);
    showAlert(`Camera '${source}' -> ${data.plate_number || data.raw_text || "Chưa rõ"} (${data.inference_ms}ms)`);
  } catch (err) {
    showAlert(`Lỗi kết nối Camera: ${err.message || err}`, true);
  }
});

async function load3DModel() {
  const res = await fetch("/api/3d/model-info");
  const info = await res.json();
  if (info.found) {
    el.modelBadge.textContent = `3D Model: ${info.filename} (${info.size_mb} MB)`;
    el.modelBadge.className = "badge badge-ok";
  } else {
    el.modelBadge.textContent = "3D Model: Dự phòng (Chưa có file GRAND_RIVER_CENTER)";
    el.modelBadge.className = "badge badge-warn";
  }
  await scene3d.loadGrandRiverCenterModel(info);
}

function connectWebSocket() {
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${window.location.host}/ws/parking`);

  ws.onopen = () => {
    el.wsBadge.textContent = "WebSocket: Đã kết nối Realtime";
    el.wsBadge.className = "badge badge-ok";
  };

  ws.onmessage = async (msg) => {
    if (msg.data === "pong") return;
    const event = JSON.parse(msg.data);
    if (rushHourActive) event.is_rush_hour = true;
    scene3d.handleRealtimeEvent(event);
    if (event.data_flow_trace) renderDataFlowTrace(event.data_flow_trace);

    // Nếu Webhook (SePay / PayOS / VNPay / MoMo) vừa xác nhận "Đã thanh toán" cho vé đang mở trên hộp thoại cổng ra
    if (
      event.type === "VEHICLE_CHECKOUT" &&
      pendingCheckoutVerify &&
      event.ticket_code === pendingCheckoutVerify.ticket_code
    ) {
      handleWebhookPaymentConfirmedUI(event);
    }

    if (event.type === "MODEL_3D_UPDATED") {
      await load3DModel();
    } else {
      await refreshAllData();
    }
  };

  ws.onclose = () => {
    el.wsBadge.textContent = "WebSocket: Mất kết nối — Đang nối lại...";
    el.wsBadge.className = "badge badge-warn";
    setTimeout(connectWebSocket, 2500);
  };
}

// --- SỰ KIỆN NÚT BẤM ---
el.btnResetCam.addEventListener("click", () => scene3d.resetCamera());

el.btnFollowToggle?.addEventListener("click", () => {
  autoFollowEnabled = !autoFollowEnabled;
  el.btnFollowToggle.textContent = `Theo dõi xe 3D: ${autoFollowEnabled ? "BẬT" : "TẮT"}`;
  el.btnFollowToggle.classList.toggle("btn-primary", autoFollowEnabled);
  el.btnFollowToggle.classList.toggle("btn-outline", !autoFollowEnabled);
  scene3d.setAutoFollow(autoFollowEnabled);
});

el.btnPedestrianToggle?.addEventListener("click", () => {
  pedestrianEnabled = !pedestrianEnabled;
  el.btnPedestrianToggle.textContent = `Làn đi bộ: ${pedestrianEnabled ? "BẬT" : "TẮT"}`;
  el.btnPedestrianToggle.classList.toggle("btn-primary", pedestrianEnabled);
  el.btnPedestrianToggle.classList.toggle("btn-outline", !pedestrianEnabled);
  scene3d.setShowPedestrianLanes(pedestrianEnabled);
});

el.floorBtns.forEach((btn) => {
  btn.addEventListener("click", () => {
    const mode = btn.getAttribute("data-floor");
    el.floorBtns.forEach((b) => b.classList.replace("btn-primary", "btn-outline"));
    btn.classList.replace("btn-outline", "btn-primary");
    scene3d.setFloorView(mode);
  });
});

el.themeBtns.forEach((btn) => {
  btn.addEventListener("click", () => {
    const theme = btn.getAttribute("data-theme");
    el.themeBtns.forEach((b) => b.classList.replace("btn-primary", "btn-outline"));
    btn.classList.replace("btn-outline", "btn-primary");
    scene3d.setLightingTheme(theme);
  });
});

el.cctvBtns.forEach((btn) => {
  btn.addEventListener("click", () => {
    activeCctvGate = btn.getAttribute("data-gate");
    scene3d.setCctvView(`CAM-${activeCctvGate}-${activeCctvDir}`, true);
  });
});

el.cctvDirBtns.forEach((btn) => {
  btn.addEventListener("click", () => {
    activeCctvDir = btn.getAttribute("data-dir");
    scene3d.setCctvView(`CAM-${activeCctvGate}-${activeCctvDir}`, false);
  });
});

// Chuyển đổi chế độ xem 1 Camera / Lưới 4 Camera 2×2 trên màn hình CCTV tách riêng
el.cctvLayoutBtns.forEach((btn) => {
  btn.addEventListener("click", () => {
    const mode = btn.getAttribute("data-layout");
    el.cctvLayoutBtns.forEach((b) => {
      const act = b === btn;
      b.classList.toggle("btn-primary", act);
      b.classList.toggle("btn-outline", !act);
    });
    scene3d.setCctvLayoutMode(mode);
    el.cctvHud?.classList.toggle("hidden", mode !== "SINGLE");
  });
});

function updateModeBanner() {
  if (!el.modeBanner3d) return;
  if (driverPovEnabled) {
    el.modeBanner3d.textContent = "Đang Lái thử (Driver POV) · Nhấn W / A / S / D hoặc phím Mũi tên để lái xe quanh TTTM & qua 7 Chốt!";
    el.modeBanner3d.classList.remove("hidden");
  } else {
    el.modeBanner3d.classList.add("hidden");
  }
}

el.btnWeatherToggle?.addEventListener("click", () => {
  weatherMode = weatherMode === "SUNNY" ? "RAIN" : "SUNNY";
  const isRain = weatherMode === "RAIN";
  el.btnWeatherToggle.textContent = `Thời tiết: ${isRain ? "Mưa nhẹ" : "Nắng đẹp"}`;
  el.btnWeatherToggle.classList.toggle("btn-primary", isRain);
  el.btnWeatherToggle.classList.toggle("btn-outline", !isRain);
  scene3d.setWeather(weatherMode);
});

el.btnDriverPov?.addEventListener("click", () => {
  driverPovEnabled = !driverPovEnabled;
  el.btnDriverPov.textContent = driverPovEnabled ? "Thoát Lái thử (POV)" : "Lái thử (Driver POV)";
  el.btnDriverPov.classList.toggle("btn-primary", driverPovEnabled);
  el.btnDriverPov.classList.toggle("btn-outline", !driverPovEnabled);
  scene3d.setDriverPov(driverPovEnabled);
  updateModeBanner();
});

function renderTimelapseMinute(minVal) {
  const hh = String(Math.floor(minVal / 60)).padStart(2, "0");
  const mm = String(minVal % 60).padStart(2, "0");
  if (el.tlTimeLabel) el.tlTimeLabel.textContent = `${hh}:${mm}`;
  const count = scene3d.applyTimelapseSnapshot(minVal, timelapseEvents);
  if (el.tlCountLabel) el.tlCountLabel.textContent = `${count} xe đang đỗ lúc ${hh}:${mm}`;
}

function stopTimelapseLoop() {
  timelapsePlaying = false;
  if (timelapseTimer) { clearInterval(timelapseTimer); timelapseTimer = null; }
  if (el.btnTlPlay) el.btnTlPlay.textContent = "▶ Phát";
}

function closeTimelapse() {
  stopTimelapseLoop();
  timelapseOpen = false;
  el.timelapseBar?.classList.add("hidden");
  el.btnTimelapseToggle?.classList.replace("btn-primary", "btn-outline");
  scene3d.exitTimelapse();
}

el.btnTimelapseToggle?.addEventListener("click", async () => {
  if (timelapseOpen) {
    closeTimelapse();
    return;
  }
  const res = await fetch("/api/sessions/timeline");
  const data = await res.json();
  timelapseEvents = data.events || [];
  timelapseOpen = true;
  el.timelapseBar?.classList.remove("hidden");
  el.btnTimelapseToggle.classList.replace("btn-outline", "btn-primary");
  renderTimelapseMinute(Number(el.tlSlider?.value || 480));
});

el.tlSlider?.addEventListener("input", () => {
  renderTimelapseMinute(Number(el.tlSlider.value));
});

el.btnTlPlay?.addEventListener("click", () => {
  if (timelapsePlaying) {
    stopTimelapseLoop();
    return;
  }
  timelapsePlaying = true;
  el.btnTlPlay.textContent = "⏸ Dừng";
  timelapseTimer = setInterval(() => {
    let v = Number(el.tlSlider.value) + 15;
    if (v > 1380) v = 420;
    el.tlSlider.value = String(v);
    renderTimelapseMinute(v);
  }, 240);
});

el.btnTlClose?.addEventListener("click", closeTimelapse);

// Tự đồng bộ loại phương tiện khi người dùng đổi Chốt (Chốt A-D -> Xe máy, Chốt EVMOTO -> Xe máy điện, Chốt Ô tô 1/2/EV -> Ô tô)
el.inputGate?.addEventListener("change", () => {
  const g = el.inputGate.value;
  if (g === "EVMOTO") {
    el.inputVehicleType.value = "E_MOTORBIKE";
  } else if (["A", "B", "C", "D"].includes(g)) {
    el.inputVehicleType.value = "MOTORBIKE";
  } else {
    el.inputVehicleType.value = "CAR";
  }
  scene3d.setCctvView(`CAM-${g}-${activeCctvDir}`, false);
});

// Tự đồng bộ Chốt gợi ý khi người dùng đổi Loại phương tiện
el.inputVehicleType?.addEventListener("change", () => {
  const vt = el.inputVehicleType.value;
  if (vt === "E_MOTORBIKE" && el.inputGate) {
    el.inputGate.value = "EVMOTO";
  } else if (vt === "MOTORBIKE" && el.inputGate && !["A", "B", "C", "D"].includes(el.inputGate.value)) {
    el.inputGate.value = "A";
  } else if (vt === "CAR" && el.inputGate && !["CAR1", "CAR2", "EV"].includes(el.inputGate.value)) {
    el.inputGate.value = "CAR1";
  }
});

el.btnCctvAutoSwitch?.addEventListener("click", () => {
  cctvAutoSwitchEnabled = !cctvAutoSwitchEnabled;
  el.btnCctvAutoSwitch.textContent = `Tự chuyển cam theo xe: ${cctvAutoSwitchEnabled ? "BẬT" : "TẮT"}`;
  el.btnCctvAutoSwitch.classList.toggle("btn-primary", cctvAutoSwitchEnabled);
  el.btnCctvAutoSwitch.classList.toggle("btn-outline", !cctvAutoSwitchEnabled);
  scene3d.setCctvAutoSwitch(cctvAutoSwitchEnabled);
});

el.btnCctvCollapse?.addEventListener("click", () => {
  cctvCollapsed = !cctvCollapsed;
  el.monitorHubBody?.classList.toggle("hidden", cctvCollapsed);
  el.btnCctvCollapse.textContent = cctvCollapsed ? "Mở khu giám sát" : "Thu gọn khu giám sát";
  scene3d.setCctvMonitorEnabled(!cctvCollapsed && activeHubTab === "cctv");
});

// Chuyển đổi 2 tab gọn gàng ở Cột phải: Xe đang gửi | Luồng dữ liệu
el.actTabBtns.forEach((btn) => {
  btn.addEventListener("click", () => {
    const tab = btn.getAttribute("data-act-tab");
    el.actTabBtns.forEach((b) => b.classList.toggle("active", b === btn));
    el.actPaneSessions?.classList.toggle("hidden", tab !== "sessions");
    el.actPaneDataflow?.classList.toggle("hidden", tab !== "dataflow");
    if (tab === "dataflow") el.dataflowDot?.classList.add("hidden");
  });
});

// Chuyển đổi 2 tab ở Trung tâm Giám sát bên dưới: Phòng CCTV Cổng | Camera Trần AI
el.hubTabBtns.forEach((btn) => {
  btn.addEventListener("click", () => {
    activeHubTab = btn.getAttribute("data-hub-tab") || "cctv";
    el.hubTabBtns.forEach((b) => b.classList.toggle("active", b === btn));
    el.hubPaneCctv?.classList.toggle("hidden", activeHubTab !== "cctv");
    el.hubPaneCeiling?.classList.toggle("hidden", activeHubTab !== "ceiling");
    if (cctvCollapsed) {
      cctvCollapsed = false;
      el.monitorHubBody?.classList.remove("hidden");
      if (el.btnCctvCollapse) el.btnCctvCollapse.textContent = "Thu gọn khu giám sát";
    }
    scene3d.setCctvMonitorEnabled(!cctvCollapsed && activeHubTab === "cctv");
  });
});

el.btnCalibrate.addEventListener("click", () => {
  calibrateEnabled = !calibrateEnabled;
  el.btnCalibrate.textContent = `Hiệu chỉnh ô 3D: ${calibrateEnabled ? "BẬT" : "TẮT"}`;
  el.btnCalibrate.classList.toggle("btn-primary", calibrateEnabled);
  el.btnCalibrate.classList.toggle("btn-outline", !calibrateEnabled);
  el.calibrateBar.classList.toggle("hidden", !calibrateEnabled);
  scene3d.setCalibrateMode(calibrateEnabled, el.calibrateSelect.value);
});

el.calibrateSelect.addEventListener("change", () => {
  scene3d.setCalibrateMode(calibrateEnabled, el.calibrateSelect.value);
});

el.btnRotateSlot.addEventListener("click", async () => {
  const updated = scene3d.rotateSelectedSlot();
  if (updated) await saveSlotTransform(updated);
});

el.modelUpload.addEventListener("change", async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  const fd = new FormData();
  fd.append("file", file);
  showAlert(`Đang tải file 3D ${file.name} lên máy chủ...`);
  const res = await fetch("/api/3d/upload-model", { method: "POST", body: fd });
  const data = await res.json();
  if (!res.ok) {
    showAlert(data.detail || "Tải mô hình 3D thất bại.", true);
    return;
  }
  showAlert(`Đã nạp thành công mô hình 3D: ${data.filename}`);
  await load3DModel();
});

el.btnAiScan.addEventListener("click", async () => {
  const file = el.lprImageInput.files[0];
  if (!file) {
    showAlert("Vui lòng chọn 1 ảnh xe có biển số trước khi bấm Quét AI LPR.", true);
    return;
  }
  const fd = new FormData();
  fd.append("file", file);
  showAlert("AI đang chạy YOLO + OpenCV + EasyOCR...");
  const res = await fetch("/api/lpr/recognize", { method: "POST", body: fd });
  const data = await res.json();
  if (!res.ok) {
    showAlert(data.detail || "Không thể nhận diện ảnh.", true);
    return;
  }
  applyLprPreview(data);
  showAlert(`AI đọc xong: ${data.plate_number || data.raw_text || "Chưa rõ ký tự"} (${data.inference_ms}ms)`);
});

el.btnCheckin.addEventListener("click", async () => {
  const file = el.lprImageInput.files[0];
  const plate = el.inputPlate.value.trim();
  const vehicleType = el.inputVehicleType.value;
  const gate = el.inputGate ? el.inputGate.value : "A";
  const cameraCode = `CAM-${gate}-IN`;

  let res;
  if (file) {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("vehicle_type", vehicleType);
    fd.append("camera_code", cameraCode);
    if (plate) fd.append("fallback_plate", plate);
    res = await fetch("/api/checkin/image", { method: "POST", body: fd });
  } else {
    if (!plate) {
      showAlert("Hãy nhập biển số xe hoặc chọn ảnh xe để Check-in.", true);
      return;
    }
    res = await fetch("/api/checkin", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        plate_number: plate,
        vehicle_type: vehicleType,
        camera_code: cameraCode,
        confidence: lastAiMeta ? lastAiMeta.confidence : 1.0,
        raw_ocr_text: lastAiMeta ? lastAiMeta.raw_text : plate,
        inference_ms: lastAiMeta ? lastAiMeta.inference_ms : 0.0,
        entry_image_path: lastCapturedImageUrl,
        engine_used: lastAiMeta ? lastAiMeta.engine_used : "MANUAL",
        vehicle_color: lastAiMeta ? lastAiMeta.vehicle_color : null,
        vehicle_color_name: lastAiMeta ? lastAiMeta.vehicle_color_name : null,
        vehicle_body_style: lastAiMeta ? lastAiMeta.vehicle_body_style : null,
        vehicle_brand: lastAiMeta ? lastAiMeta.vehicle_brand : null,
        entry_face_image_path: lastAiMeta ? lastAiMeta.face_image_url : null,
        entry_face_embedding_json: lastAiMeta ? lastAiMeta.face_embedding_json : null,
      }),
    });
  }

  const data = await res.json();
  if (!res.ok) {
    const msg = data.detail?.message || data.detail || "Check-in thất bại.";
    showAlert(msg, true);
    return;
  }
  showAlert(`Xe ${data.session.plate_snapshot_in} đã vào ô ${data.session.slot_code} (Mã vé: ${data.session.ticket_code})`);
  if (data.event) {
    scene3d.handleRealtimeEvent(data.event);
    if (data.event.slot?.id != null) scene3d.trackExitingSlot(data.event.slot.id);
    if (data.event.data_flow_trace) renderDataFlowTrace(data.event.data_flow_trace);
  }
  el.inputPlate.value = "";
  el.lprImageInput.value = "";
  await refreshAllData();
});

const QR_PAYMENT_METHODS = new Set(["VIETQR", "SEPAY", "PAYOS", "VNPAY", "MOMO"]);

async function renderFallbackEmvCanvas(emvPayload) {
  if (!el.vietqrCanvas || !emvPayload) return;
  try {
    if (!qrLibPromise) {
      qrLibPromise = import("https://cdn.jsdelivr.net/npm/qrcode@1.5.4/+esm");
    }
    const mod = await qrLibPromise;
    const QRCode = mod.default || mod;
    await QRCode.toCanvas(el.vietqrCanvas, emvPayload, {
      width: 180,
      margin: 1,
      color: { dark: "#0f172a", light: "#ffffff" },
    });
    el.vietqrImg?.classList.add("hidden");
    el.vietqrCanvas.classList.remove("hidden");
  } catch (err) {
    console.warn("Không thể tải thư viện QR dự phòng:", err);
  }
}

function updateVietQrVisibility() {
  if (!pendingCheckoutVerify || !el.vietqrPanel) return;
  const method = el.verifyPayMethod?.value || "VIETQR";
  const vqr = pendingCheckoutVerify.vietqr;
  const hasFee = Number(pendingCheckoutVerify.fee_amount || 0) > 0;

  if (["SEPAY", "PAYOS", "VNPAY", "MOMO"].includes(method) && el.vqrWebhookProvider) {
    el.vqrWebhookProvider.value = method;
  }

  const provider = el.vqrWebhookProvider?.value || "SEPAY";
  if (el.vqrWebhookUrl && vqr?.webhook_endpoints) {
    el.vqrWebhookUrl.textContent = vqr.webhook_endpoints[provider] || `/api/payments/webhook/${provider.toLowerCase()}`;
  }

  const showQr = hasFee && QR_PAYMENT_METHODS.has(method) && Boolean(vqr);
  el.vietqrPanel.classList.toggle("hidden", !showQr);

  if (el.verifyFreeDemoBar) {
    const showSim2h = !hasFee && pendingCheckoutVerify.membership_type === "GUEST";
    el.verifyFreeDemoBar.classList.toggle("hidden", !showSim2h);
  }
}

function populateCheckoutModal(data) {
  pendingCheckoutVerify = data;
  pendingExitScan = null;
  el.verifyPlateIn.textContent = data.plate_in;
  el.verifyMeta.textContent = `Ô ${data.slot_code} · ${data.vehicle_type} · ${data.membership_type} · Vé: ${data.ticket_code}`;
  el.verifyFee.textContent = `${data.fee_amount.toLocaleString("vi-VN")} đ`;
  el.verifyDuration.textContent = `Thời lượng gửi: ${data.duration_minutes} phút`;
  el.verifyPlateOut.value = data.plate_in;
  if (data.recommended_payment_method) {
    el.verifyPayMethod.value = data.recommended_payment_method;
  }
  el.verifyAlert.className = "alert hidden";

  if (data.entry_image_url) {
    el.verifyEntryImg.src = data.entry_image_url;
    el.verifyImgWrap.classList.remove("hidden");
  } else {
    el.verifyImgWrap.classList.add("hidden");
  }

  // Hiển thị Thuộc tính Xe & Ảnh khuôn mặt tài xế lúc VÀO để đối chiếu kép lúc RA
  if (el.verifyFaceIn && el.verifyFaceInEmpty) {
    if (data.entry_face_image_url) {
      el.verifyFaceIn.src = data.entry_face_image_url;
      el.verifyFaceIn.classList.remove("hidden");
      el.verifyFaceInEmpty.classList.add("hidden");
    } else {
      el.verifyFaceIn.classList.add("hidden");
      el.verifyFaceInEmpty.classList.remove("hidden");
    }
  }
  if (el.verifyAttrIn) {
    const cDot = data.vehicle_color_in
      ? `<span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:${data.vehicle_color_in};margin-right:4px;border:1px solid #fff"></span>`
      : "";
    el.verifyAttrIn.innerHTML = `
      <b>Loại:</b> ${data.vehicle_type || "—"}<br/>
      <b>Kiểu:</b> ${data.vehicle_body_style_in || "—"}<br/>
      <b>Hãng:</b> ${data.vehicle_brand_in || "—"}<br/>
      <b>Màu:</b> ${cDot}${data.vehicle_color_name_in || "Chưa ghi nhận"}
    `;
  }
  if (el.verifyFaceOut && el.verifyFaceOutEmpty) {
    el.verifyFaceOut.classList.add("hidden");
    el.verifyFaceOutEmpty.classList.remove("hidden");
  }
  if (el.verifyAttrOut) {
    el.verifyAttrOut.innerHTML = `<span class="muted">Tải ảnh cổng ra để AI so khớp Khuôn mặt &amp; Màu/Loại xe</span>`;
  }
  if (el.verifyDualStatus) {
    el.verifyDualStatus.className = "dual-status-bar hidden";
  }
  if (el.verifyExitPhotoInput) el.verifyExitPhotoInput.value = "";

  const vqr = data.vietqr;
  if (vqr) {
    if (el.vqrBank) el.vqrBank.textContent = `${vqr.bank_name} (BIN ${vqr.bank_bin})`;
    if (el.vqrAccNo) el.vqrAccNo.textContent = vqr.account_no;
    if (el.vqrAccName) el.vqrAccName.textContent = vqr.account_name;
    if (el.vqrAmount) el.vqrAmount.textContent = `${Number(vqr.amount || 0).toLocaleString("vi-VN")} đ`;
    if (el.vqrContent) el.vqrContent.textContent = vqr.transfer_content;

    if (el.vietqrStatusPill) {
      el.vietqrStatusPill.className = "vietqr-status is-pending";
      el.vietqrStatusPill.textContent = "⏳ Đang chờ tín hiệu Webhook (SePay / PayOS / VNPay / MoMo)...";
    }

    if (el.vietqrImg && vqr.amount > 0) {
      el.vietqrCanvas?.classList.add("hidden");
      el.vietqrImg.classList.remove("hidden");
      el.vietqrImg.onerror = () => renderFallbackEmvCanvas(vqr.emv_qr_payload);
      el.vietqrImg.src = vqr.qr_image_url;
    }
  }

  updateVietQrVisibility();
  startPaymentStatusPolling(data.ticket_code);
}

function startPaymentStatusPolling(ticketCode) {
  if (paymentPollTimer) clearInterval(paymentPollTimer);
  if (!ticketCode) return;
  paymentPollTimer = setInterval(async () => {
    if (!pendingCheckoutVerify || pendingCheckoutVerify.ticket_code !== ticketCode) {
      clearInterval(paymentPollTimer);
      paymentPollTimer = null;
      return;
    }
    try {
      const res = await fetch(`/api/payments/status/${encodeURIComponent(ticketCode)}`);
      if (!res.ok) return;
      const st = await res.json();
      if (st.session_status === "COMPLETED" && st.payment_status === "PAID") {
        handleWebhookPaymentConfirmedUI({
          ticket_code: ticketCode,
          payment_provider: st.payment_method,
          payment_method: st.payment_method,
          transaction_ref: st.transaction_ref,
          fee_amount: st.fee_amount,
        });
      }
    } catch {
      // Bỏ qua lỗi mạng tạm thời
    }
  }, 3000);
}

function handleWebhookPaymentConfirmedUI(event) {
  if (paymentPollTimer) {
    clearInterval(paymentPollTimer);
    paymentPollTimer = null;
  }
  const provider = event.payment_provider || event.payment_method || "VIETQR";
  const ref = event.transaction_ref || "";
  if (el.vietqrStatusPill) {
    el.vietqrStatusPill.className = "vietqr-status is-paid";
    el.vietqrStatusPill.textContent = `✅ ĐÃ THANH TOÁN QUA ${provider} (${ref}) — LẬP TỨC MỞ BARRIER!`;
  }
  if (el.verifyAlert) {
    el.verifyAlert.textContent = `Webhook ${provider} xác nhận ĐÃ THANH TOÁN thành công (${ref}). Barrier cổng ra đang mở tự động!`;
    el.verifyAlert.className = "alert alert-ok";
  }
  showAlert(
    `Webhook ${provider}: Đã thanh toán ${Number(event.fee_amount || 0).toLocaleString("vi-VN")} đ (${ref}) -> Tự động mở Barrier cổng ra!`
  );
  setTimeout(() => {
    if (pendingCheckoutVerify && pendingCheckoutVerify.ticket_code === event.ticket_code) {
      closeCheckoutModal();
    }
  }, 1450);
}

async function openCheckoutVerification(plate) {
  const res = await fetch("/api/checkout/verify", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ plate_number: plate }),
  });
  const data = await res.json();
  if (!res.ok) {
    showAlert(data.detail?.message || data.detail || "Không tìm thấy phiên xe đang gửi.", true);
    return;
  }

  populateCheckoutModal(data);
  el.checkoutModal.classList.remove("hidden");
}

function closeCheckoutModal() {
  if (paymentPollTimer) {
    clearInterval(paymentPollTimer);
    paymentPollTimer = null;
  }
  el.checkoutModal.classList.add("hidden");
  pendingCheckoutVerify = null;
}

el.btnCloseModal?.addEventListener("click", closeCheckoutModal);

el.verifyPayMethod?.addEventListener("change", () => updateVietQrVisibility());
el.vqrWebhookProvider?.addEventListener("change", () => {
  const provider = el.vqrWebhookProvider.value;
  if (el.vqrWebhookUrl && pendingCheckoutVerify?.vietqr?.webhook_endpoints) {
    el.vqrWebhookUrl.textContent = pendingCheckoutVerify.vietqr.webhook_endpoints[provider];
  }
  if (el.verifyPayMethod && ["SEPAY", "PAYOS", "VNPAY", "MOMO"].includes(provider)) {
    el.verifyPayMethod.value = provider;
  }
});

el.btnCopyVqr?.addEventListener("click", async () => {
  const txt = el.vqrContent?.textContent?.trim();
  if (!txt) return;
  try {
    await navigator.clipboard.writeText(txt);
    el.btnCopyVqr.textContent = "Đã copy ✓";
    setTimeout(() => { el.btnCopyVqr.textContent = "Copy"; }, 1600);
  } catch {
    showAlert(`Nội dung chuyển khoản: ${txt}`);
  }
});

el.btnSim2h?.addEventListener("click", async () => {
  if (!pendingCheckoutVerify) return;
  const res = await fetch("/api/payments/demo-duration", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ticket_code: pendingCheckoutVerify.ticket_code, hours: 2 }),
  });
  const data = await res.json();
  if (!res.ok) {
    showAlert(data.detail?.message || data.detail || "Không thể giả lập thời gian gửi.", true);
    return;
  }
  populateCheckoutModal(data);
  if (el.verifyPayMethod) el.verifyPayMethod.value = "VIETQR";
  updateVietQrVisibility();
});

el.btnSimWebhookPaid?.addEventListener("click", async () => {
  if (!pendingCheckoutVerify) return;
  const provider = el.vqrWebhookProvider?.value || "SEPAY";
  const plateOut = (el.verifyPlateOut?.value || "").trim();
  if (plateOut && plateOut.toUpperCase() !== pendingCheckoutVerify.plate_in.toUpperCase()) {
    el.verifyAlert.textContent = "Cảnh báo: Biển số cổng ra chưa khớp biển số lúc vào — vui lòng đối chiếu trước khi cho qua!";
    el.verifyAlert.className = "alert alert-err";
    return;
  }

  el.btnSimWebhookPaid.disabled = true;
  try {
    const res = await fetch("/api/payments/webhook/simulate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        provider,
        ticket_code: pendingCheckoutVerify.ticket_code,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      const msg = data.detail?.message || data.detail || "Xử lý Webhook thất bại.";
      el.verifyAlert.textContent = msg;
      el.verifyAlert.className = "alert alert-err";
      return;
    }
    if (data.event) {
      handleWebhookPaymentConfirmedUI(data.event);
      scene3d.handleRealtimeEvent(data.event);
      if (data.event.data_flow_trace) renderDataFlowTrace(data.event.data_flow_trace);
    }
    await refreshAllData();
  } finally {
    el.btnSimWebhookPaid.disabled = false;
  }
});

el.btnTestMismatch?.addEventListener("click", async () => {
  if (!pendingCheckoutVerify) return;
  // Giả lập đổi 1 ký tự cuối trên biển số cổng ra để kiểm thử hệ thống chống gian lận
  const fakePlate = pendingCheckoutVerify.plate_in.slice(0, -1) + (pendingCheckoutVerify.plate_in.endsWith("9") ? "0" : "9");
  el.verifyPlateOut.value = fakePlate;
  await submitVerifiedCheckout();
});

// Tải ảnh cổng ra để chạy Đối chiếu kép Thuộc tính xe (Loại/Màu/Kiểu) & Khớp khuôn mặt tài xế (Face Embedding)
el.verifyExitPhotoInput?.addEventListener("change", async (e) => {
  const file = e.target.files[0];
  if (!file || !pendingCheckoutVerify) return;
  const fd = new FormData();
  fd.append("file", file);
  fd.append("ticket_code", pendingCheckoutVerify.ticket_code);

  if (el.verifyDualStatus) {
    el.verifyDualStatus.textContent = "Đang phân tích Vehicle Attributes AI & Face Embedding cổng ra...";
    el.verifyDualStatus.className = "dual-status-bar is-warn";
  }

  const res = await fetch("/api/checkout/verify-image", { method: "POST", body: fd });
  const data = await res.json();
  if (!res.ok) {
    if (el.verifyDualStatus) {
      el.verifyDualStatus.textContent = data.detail || "Không thể phân tích ảnh cổng ra.";
      el.verifyDualStatus.className = "dual-status-bar is-err";
    }
    return;
  }

  const xl = data.exit_lpr || {};
  pendingExitScan = {
    exit_vehicle_type: xl.detected_vehicle_type,
    exit_color_name: xl.vehicle_color_name,
    exit_body_style: xl.vehicle_body_style,
    exit_image_path: xl.annotated_image_url,
    exit_face_image_path: xl.face_image_url,
    exit_face_embedding_json: xl.face_embedding_json,
  };
  if (xl.plate_number) el.verifyPlateOut.value = xl.plate_number;

  if (el.verifyFaceOut && el.verifyFaceOutEmpty) {
    if (xl.face_image_url) {
      el.verifyFaceOut.src = xl.face_image_url;
      el.verifyFaceOut.classList.remove("hidden");
      el.verifyFaceOutEmpty.classList.add("hidden");
    }
  }
  if (el.verifyAttrOut) {
    const cDot = xl.vehicle_color
      ? `<span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:${xl.vehicle_color};margin-right:4px;border:1px solid #fff"></span>`
      : "";
    el.verifyAttrOut.innerHTML = `
      <b>Loại:</b> ${xl.detected_vehicle_type || "—"}<br/>
      <b>Kiểu:</b> ${xl.vehicle_body_style || "—"}<br/>
      <b>Hãng:</b> ${xl.vehicle_brand || "—"}<br/>
      <b>Màu:</b> ${cDot}${xl.vehicle_color_name || "—"}
    `;
  }

  const ac = data.attribute_comparison || {};
  const fm = data.face_match || {};
  const faceStr = fm.available
    ? `Face Match: ${fm.percent}% (${fm.verdict === "MATCH" ? "KHỚP TÀI XẾ" : fm.verdict === "REVIEW" ? "CẦN XEM XÉT" : "KHÁC NGƯỜI LÁI!"})`
    : "Face Match: Đối chiếu trực quan (lúc vào chưa có ảnh mặt)";

  if (el.verifyDualStatus) {
    if (ac.fraud_alert || fm.verdict === "MISMATCH") {
      el.verifyDualStatus.textContent = `🚨 CẢNH BÁO AN NINH: ${(ac.mismatches || []).join(" · ") || "Khuôn mặt không khớp"} | ${faceStr}`;
      el.verifyDualStatus.className = "dual-status-bar is-err";
    } else if (!ac.is_match || fm.verdict === "REVIEW") {
      el.verifyDualStatus.textContent = `⚠️ Lưu ý: ${(ac.mismatches || []).join(" · ") || "Kiểm tra bổ sung"} | ${faceStr}`;
      el.verifyDualStatus.className = "dual-status-bar is-warn";
    } else {
      el.verifyDualStatus.textContent = `✅ ĐỐI CHIẾU KÉP HỢP LỆ (Khớp loại xe, màu sơn & kiểu dáng) | ${faceStr}`;
      el.verifyDualStatus.className = "dual-status-bar is-ok";
    }
  }
});

// Nút Demo nhanh: Giả lập xe gắn biển số giả (khớp biển số nhưng khác Loại xe & Màu sơn) -> Hệ thống tự khóa Barrier!
el.btnTestFraudAttr?.addEventListener("click", async () => {
  if (!pendingCheckoutVerify) return;
  const fakeType = pendingCheckoutVerify.vehicle_type === "CAR" ? "MOTORBIKE" : "CAR";
  const fakeColor = pendingCheckoutVerify.vehicle_color_name_in === "Đỏ" ? "Xanh dương" : "Đỏ";
  pendingExitScan = {
    exit_vehicle_type: fakeType,
    exit_color_name: fakeColor,
    exit_body_style: fakeType === "CAR" ? "SUV" : "Xe số",
  };
  if (el.verifyAttrOut) {
    el.verifyAttrOut.innerHTML = `
      <b style="color:#f87171">Loại: ${fakeType} (KHÁC!)</b><br/>
      <b>Kiểu:</b> ${pendingExitScan.exit_body_style}<br/>
      <b style="color:#f87171">Màu: ${fakeColor} (KHÁC!)</b>
    `;
  }
  if (el.verifyDualStatus) {
    el.verifyDualStatus.textContent = `🚨 PHÁT HIỆN NGHI VẤN BIỂN SỐ GIẢ: Cùng biển ${pendingCheckoutVerify.plate_in} nhưng khác Loại xe (${fakeType}) & Màu (${fakeColor})!`;
    el.verifyDualStatus.className = "dual-status-bar is-err";
  }
  await submitVerifiedCheckout();
});

async function submitVerifiedCheckout() {
  if (!pendingCheckoutVerify) return;
  const gate = el.inputGate ? el.inputGate.value : "A";
  const plateOut = el.verifyPlateOut.value.trim();
  const payMethod = el.verifyPayMethod.value;

  const res = await fetch("/api/checkout", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      ticket_code: pendingCheckoutVerify.ticket_code,
      plate_number: plateOut,
      camera_code: `CAM-${gate}-OUT`,
      payment_method: payMethod,
      ...(pendingExitScan || {}),
    }),
  });
  const data = await res.json();
  if (!res.ok) {
    const msg = data.detail?.message || data.detail || "Xác thực cổng ra thất bại.";
    el.verifyAlert.textContent = msg + " — Đã phát lệnh KHÓA CỨNG BARRIER trên 3D!";
    el.verifyAlert.className = "alert alert-err";
    showAlert(msg, true);
    return;
  }

  closeCheckoutModal();
  showAlert(
    `Hợp lệ! Xe ${data.session.plate_snapshot_out} đang tới trạm cổng ra dừng quét an ninh -> mở Barrier | ` +
      `Thời gian: ${data.session.duration_minutes} phút | Phí: ${data.session.fee_amount.toLocaleString("vi-VN")} đ`
  );
  if (data.event) {
    scene3d.handleRealtimeEvent(data.event);
    if (data.event.slot?.id != null) scene3d.trackExitingSlot(data.event.slot.id);
    if (data.event.data_flow_trace) renderDataFlowTrace(data.event.data_flow_trace);
  }
  await refreshAllData();
}

el.btnConfirmCheckout?.addEventListener("click", () => submitVerifiedCheckout());

el.btnCheckout.addEventListener("click", async () => {
  const plate = el.inputPlate.value.trim();
  if (!plate) {
    showAlert("Nhập biển số xe cần Check-out hoặc bấm nút 'Cho ra' ở bảng dưới.", true);
    return;
  }
  await openCheckoutVerification(plate);
  el.inputPlate.value = "";
});

el.activeBody.addEventListener("click", async (e) => {
  const focusBtn = e.target.closest("[data-focus-slot]");
  if (focusBtn) {
    scene3d.focusOnSlotCode(focusBtn.getAttribute("data-focus-slot"));
    return;
  }
  const btn = e.target.closest("[data-checkout-plate]");
  if (!btn) return;
  await openCheckoutVerification(btn.getAttribute("data-checkout-plate"));
});

// ==============================================================================
// CAMERA TRẦN AI (SLOT OCCUPANCY AI — PHÂN LOẠI ROI EMPTY / OCCUPIED)
// ==============================================================================
function renderCeilingReport(rep, customSummary = null) {
  if (rep.annotated_image_url && el.ceilingAiImg) {
    el.ceilingAiImg.src = `${rep.annotated_image_url}?t=${Date.now()}`;
    el.ceilingAiImg.classList.remove("hidden");
    el.ceilingPlaceholder?.classList.add("hidden");
  }
  if (el.caiScanned) el.caiScanned.textContent = rep.total_scanned ?? 0;
  if (el.caiOccupied) el.caiOccupied.textContent = rep.occupied_count ?? 0;
  if (el.caiAvailable) el.caiAvailable.textContent = rep.available_count ?? 0;
  if (el.caiDrift) el.caiDrift.textContent = rep.drift_count ?? 0;

  if (el.ceilingAiSummary) {
    el.ceilingAiSummary.innerHTML =
      customSummary ||
      `<strong>Khu ${rep.zone}</strong> · Quét <b>${rep.total_scanned} ô</b> trong <b>${rep.inference_ms}ms</b> ` +
        `(YOLO11n phát hiện ${rep.yolo_vehicles_detected} xe + ROI Classifier). ` +
        `${rep.synced_changes?.length ? `<b style="color:#4ade80">Đã tự đồng bộ ${rep.synced_changes.length} ô lên DB & 3D!</b>` : "Trạng thái 100% khớp Database."}`;
  }

  if (el.ceilingDriftList) {
    const drifts = rep.drift_slots || [];
    if (!drifts.length) {
      el.ceilingDriftList.innerHTML = `<div class="muted">Không có ô sai lệch / đỗ trái phép nào trong lượt quét này.</div>`;
    } else {
      el.ceilingDriftList.innerHTML = drifts
        .map(
          (d) => `
          <div class="drift-item">
            <span><b>Ô ${d.slot_code}</b>: DB=${d.db_status} → AI=${d.ai_status}</span>
            <span>Tin cậy ${(d.confidence * 100).toFixed(0)}%</span>
          </div>`
        )
        .join("");
    }
  }
}

async function scanSingleOverheadZone(zoneCode, autoSync) {
  const cap = await scene3d.captureOverheadCameraFrame(zoneCode);
  if (!cap || !cap.blob) return null;
  const fd = new FormData();
  fd.append("file", cap.blob, `overhead_${zoneCode}.jpg`);
  fd.append("slot_rois_json", JSON.stringify(cap.slotRois));
  fd.append("zone_code", zoneCode);
  fd.append("auto_sync", autoSync ? "true" : "false");
  fd.append("use_yolo", "true");

  const res = await fetch("/api/ai/slots/scan", { method: "POST", body: fd });
  if (!res.ok) return null;
  return await res.json();
}

async function triggerCeilingAiScan() {
  const selected = el.ceilingZoneSelect?.value || "CAR-1";
  const autoSync = Boolean(el.chkCeilingAutoSync?.checked);
  if (el.btnCeilingScan) el.btnCeilingScan.disabled = true;
  try {
    if (selected === "ALL_SWEEP") {
      const zones = ["CAR-1", "CAR-2", "EV-VIP", "EV-MOTO", "ZONE-A", "ZONE-B", "ZONE-C", "ZONE-D"];
      let totalScanned = 0, totalOcc = 0, totalAvail = 0, totalMs = 0, totalYolo = 0;
      const allDrifts = [];
      const allSynced = [];
      let lastImg = null;

      for (const z of zones) {
        const rep = await scanSingleOverheadZone(z, autoSync);
        if (!rep) continue;
        totalScanned += rep.total_scanned || 0;
        totalOcc += rep.occupied_count || 0;
        totalAvail += rep.available_count || 0;
        totalMs += rep.inference_ms || 0;
        totalYolo += rep.yolo_vehicles_detected || 0;
        if (rep.drift_slots) allDrifts.push(...rep.drift_slots);
        if (rep.synced_changes) allSynced.push(...rep.synced_changes);
        if (rep.annotated_image_url) lastImg = rep.annotated_image_url;
      }
      renderCeilingReport(
        {
          zone: "TOÀN KHUÔN VIÊN (8 KHU)",
          total_scanned: totalScanned,
          occupied_count: totalOcc,
          available_count: totalAvail,
          drift_count: allDrifts.length,
          drift_slots: allDrifts,
          synced_changes: allSynced,
          yolo_vehicles_detected: totalYolo,
          inference_ms: Math.round(totalMs),
          annotated_image_url: lastImg,
        },
        `<strong>Quét toàn bộ 8 Camera Trần (${totalScanned} ô)</strong> trong <b>${Math.round(totalMs)}ms</b> · ` +
          `Có xe: <b>${totalOcc}</b> · Trống: <b>${totalAvail}</b> · ` +
          `${allSynced.length ? `<b style="color:#4ade80">Đã tự đồng bộ ${allSynced.length} ô sai lệch!</b>` : "Khớp 100% DB."}`
      );
      if (allSynced.length) await refreshAllData();
    } else {
      const rep = await scanSingleOverheadZone(selected, autoSync);
      if (rep) {
        renderCeilingReport(rep);
        if (rep.synced_changes?.length) {
          showAlert(`Camera trần AI (${selected}): Phát hiện & tự đồng bộ ${rep.synced_changes.length} ô sang DB & 3D!`);
          await refreshAllData();
        }
      }
    }
  } finally {
    if (el.btnCeilingScan) el.btnCeilingScan.disabled = false;
  }
}

el.btnCeilingScan?.addEventListener("click", () => triggerCeilingAiScan());

el.ceilingPhotoInput?.addEventListener("change", async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  const fd = new FormData();
  fd.append("file", file);
  fd.append("slot_rois_json", "{}");
  fd.append("zone_code", "REAL_PHOTO");
  fd.append("auto_sync", "false");
  fd.append("use_yolo", "true");
  const res = await fetch("/api/ai/slots/scan", { method: "POST", body: fd });
  const rep = await res.json();
  if (res.ok) {
    renderCeilingReport(rep);
    showAlert(`Đã phân tích ảnh bãi xe thật (${file.name}): ${rep.occupied_count} ô có xe / ${rep.available_count} ô trống (${rep.inference_ms}ms)`);
  }
  el.ceilingPhotoInput.value = "";
});

el.btnSpawnUnauth?.addEventListener("click", () => {
  const zone = el.ceilingZoneSelect?.value === "ALL_SWEEP" ? "CAR-1" : (el.ceilingZoneSelect?.value || "CAR-1");
  const spawned = scene3d.spawnUnauthorizedTestVehicle(zone);
  if (spawned) {
    showAlert(`Đã đặt 1 xe đỗ lậu (không Check-in cổng) vào ô ${spawned.slot_code} (${spawned.zone_code})! Bấm '🎯 Quét AI Camera Trần' để AI tự phát hiện & đồng bộ DB!`);
  } else {
    showAlert(`Không còn ô trống nào ở khu ${zone} để giả lập xe đỗ lậu.`, true);
  }
});

el.btnCeilingAuto?.addEventListener("click", () => {
  if (ceilingAutoTimer) {
    clearInterval(ceilingAutoTimer);
    ceilingAutoTimer = null;
    el.btnCeilingAuto.textContent = "Tự quét 10s: TẮT";
    el.btnCeilingAuto.classList.replace("btn-primary", "btn-outline");
    return;
  }
  el.btnCeilingAuto.textContent = "Tự quét 10s: BẬT";
  el.btnCeilingAuto.classList.replace("btn-outline", "btn-primary");
  triggerCeilingAiScan();
  ceilingAutoTimer = setInterval(() => triggerCeilingAiScan(), 10000);
});

// ==============================================================================
// BỘ CÔNG CỤ DEMO GIỜ CAO ĐIỂM (STRESS-TEST SIMULATOR — 20 XE TỪ BỘ 100 BIỂN SỐ)
// ==============================================================================
function stopRushHourSimulator(resetLabel = true) {
  const wasActive = rushHourActive;
  rushHourActive = false;
  if (rushHourTimer) {
    clearTimeout(rushHourTimer);
    rushHourTimer = null;
  }
  if (resetLabel && el.btnRushHour) {
    el.btnRushHour.textContent = "🚀 Giờ cao điểm (20 xe)";
    el.btnRushHour.classList.remove("btn-danger");
    el.btnRushHour.classList.add("btn-primary");
  }
  // Khôi phục lại chế độ Theo dõi xe 3D sau khi kết thúc Giờ cao điểm để lần bấm Cho ra/vào kế tiếp tự lia theo xe!
  if (wasActive && !autoFollowEnabled) {
    autoFollowEnabled = true;
    if (el.btnFollowToggle) {
      el.btnFollowToggle.textContent = "Theo dõi xe 3D: BẬT";
      el.btnFollowToggle.classList.remove("btn-outline");
      el.btnFollowToggle.classList.add("btn-primary");
    }
    scene3d.setAutoFollow(true);
  }
}

el.btnRushHour?.addEventListener("click", async () => {
  if (rushHourActive) {
    stopRushHourSimulator(true);
    showAlert("Đã dừng Mô phỏng giờ cao điểm.");
    return;
  }

  const sampleRes = await fetch("/api/demo/sample-plates?limit=60");
  if (!sampleRes.ok) {
    showAlert("Không tải được bộ 100 biển số mẫu.", true);
    return;
  }
  const sampleData = await sampleRes.json();
  const pool = (sampleData.vehicles || []).sort(() => Math.random() - 0.5).slice(0, 20);
  if (!pool.length) return;

  rushHourActive = true;
  el.btnRushHour.classList.remove("btn-primary");
  el.btnRushHour.classList.add("btn-danger");

  // Chuyển sang góc nhìn toàn khuôn viên & tắt bám từng xe để hội đồng ngắm toàn bãi xe tấp nập!
  if (autoFollowEnabled) {
    autoFollowEnabled = false;
    if (el.btnFollowToggle) {
      el.btnFollowToggle.textContent = "Theo dõi xe 3D: TẮT";
      el.btnFollowToggle.classList.replace("btn-primary", "btn-outline");
    }
    scene3d.setAutoFollow(false);
  }
  scene3d.setFloorView("ALL", true);

  let idx = 0;
  let checkedInList = [];
  let outCount = 0;

  const stepRush = async () => {
    if (!rushHourActive) return;
    if (idx >= pool.length) {
      stopRushHourSimulator(true);
      showAlert(`Hoàn tất Mô phỏng giờ cao điểm! Đã thả ${checkedInList.length} xe vào bãi & ${outCount} xe rời bãi qua tất cả các cổng.`);
      return;
    }

    const v = pool[idx++];
    el.btnRushHour.textContent = `⏹ Dừng (${idx}/${pool.length} xe)`;
    try {
      const res = await fetch("/api/checkin", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          plate_number: v.plate_number,
          vehicle_type: v.vehicle_type,
          camera_code: v.camera_code,
          confidence: 0.96,
          engine_used: "RUSH_HOUR_SIM",
          vehicle_color: v.vehicle_color,
          vehicle_color_name: v.vehicle_color_name,
          vehicle_body_style: v.vehicle_body_style,
          vehicle_brand: v.vehicle_brand,
        }),
      });
      if (res.ok) {
        const d = await res.json();
        checkedInList.push(d.session);
        if (d.event) {
          scene3d.handleRealtimeEvent(d.event);
          if (d.event.data_flow_trace) renderDataFlowTrace(d.event.data_flow_trace);
        }
      }

      // Khi bãi đã có từ 8 xe trở lên, cứ mỗi 4 lượt vào sẽ cho 1 xe cũ đi ra -> tạo dòng xe vào/ra song song sống động!
      if (checkedInList.length >= 8 && idx % 4 === 0) {
        const oldSess = checkedInList.shift();
        if (oldSess) {
          const outRes = await fetch("/api/checkout", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              ticket_code: oldSess.ticket_code,
              plate_number: oldSess.plate_snapshot_in,
              payment_method: "VIETQR",
              engine_used: "RUSH_HOUR_SIM",
            }),
          });
          if (outRes.ok) {
            outCount += 1;
            const od = await outRes.json();
            if (od.event) {
              od.event.is_rush_hour = true;
              scene3d.handleRealtimeEvent(od.event);
            }
          }
        }
      }
      await refreshAllData();
    } catch {
      /* tiếp tục lượt kế */
    }

    if (rushHourActive) {
      rushHourTimer = setTimeout(stepRush, 1350);
    }
  };

  showAlert("🚀 Đang chạy Mô phỏng giờ cao điểm: 20 xe (Ô tô, Xe máy, Xe máy điện) lần lượt ra/vào qua các cổng!");
  stepRush();
});

el.btnClearLot?.addEventListener("click", async () => {
  stopRushHourSimulator(true);
  const res = await fetch("/api/demo/clear-active", { method: "POST" });
  if (res.ok) {
    const d = await res.json();
    scene3d.handleRealtimeEvent({ type: "SLOTS_CLEARED" });
    await refreshAllData();
    showAlert(`Đã dọn sạch ${d.cleared_slots} ô đỗ. Bãi xe đã trống 100% sẵn sàng trình diễn mới!`);
  }
});

// ==============================================================================
// KIỂM SOÁT PHIÊN ĐĂNG NHẬP TRẠM BẢO VỆ / THU NGÂN (/guard — CHỈ OPERATOR)
// ==============================================================================
async function enforceGuardPortalAuth() {
  const token = localStorage.getItem(JWT_STORAGE_KEY);
  if (!token) {
    window.location.href = "/login?error=staff_only";
    return false;
  }
  const res = await fetch("/api/auth/me");
  if (!res.ok) {
    localStorage.removeItem(JWT_STORAGE_KEY);
    window.location.href = "/login?error=staff_only";
    return false;
  }
  const { user } = await res.json();
  currentUser = user;
  if (user.role !== "OPERATOR") {
    // Khách gửi xe không được vào Trạm Bảo vệ -> chuyển thẳng về Cổng Khách (/customer)
    window.location.href = "/customer";
    return false;
  }

  if (el.authUserPill) {
    el.authUserPill.textContent = `🛡️ Bảo vệ · ${user.full_name}`;
    el.authUserPill.className = "badge badge-info";
  }
  return true;
}

el.btnGuardLogout?.addEventListener("click", () => {
  localStorage.removeItem(JWT_STORAGE_KEY);
  window.location.href = "/login?switch=1";
});

// Khởi động Trạm Bảo vệ & Thu ngân sau khi xác thực đúng vai trò
const authOk = await enforceGuardPortalAuth();
if (authOk) {
  await Promise.all([load3DModel(), loadAiStatusAndDemos()]);
  await refreshAllData();
  connectWebSocket();

  const urlParams = new URLSearchParams(window.location.search);
  const focusSlotParam = urlParams.get("focus_slot");
  if (focusSlotParam) {
    setTimeout(() => {
      if (scene3d.showFindMyCarPath3D(focusSlotParam)) {
        showAlert(`Đang hiển thị vị trí ô ${focusSlotParam} & tuyến đi bộ 3D từ Sảnh TTTM!`);
      }
    }, 450);
  }
}
