/**
 * app/web/static/js/dashboard.js
 * ============================================================================
 * Kết nối Giao diện điều khiển <-> REST API FastAPI <-> WebSocket <-> 3D Scene.
 */

import { ParkingScene3D } from "./scene3d.js";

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
  tabBtns: document.querySelectorAll(".tab-btn"),
  tabPanes: {
    upload: document.getElementById("tab-upload"),
    webcam: document.getElementById("tab-webcam"),
    demo: document.getElementById("tab-demo"),
    rtsp: document.getElementById("tab-rtsp"),
  },
  webcamVideo: document.getElementById("webcam-video"),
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
  lprPreviewMeta: document.getElementById("lpr-preview-meta"),
  alertBox: document.getElementById("action-alert"),
  dataflowList: document.getElementById("dataflow-list"),
  activeCount: document.getElementById("active-count"),
  activeBody: document.getElementById("active-sessions-body"),
};

let calibrateEnabled = false;
let slotsCache = [];
let webcamStream = null;
let autoScanTimer = null;
let autoScanBusy = false;
let lastCapturedImageUrl = null;
let lastAiMeta = null;

const scene3d = new ParkingScene3D(el.canvas3d, {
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
});

function showAlert(msg, isError = false) {
  el.alertBox.textContent = msg;
  el.alertBox.className = `alert ${isError ? "alert-err" : "alert-ok"}`;
}

function renderDataFlowTrace(steps = []) {
  if (!steps.length) return;
  el.dataflowList.innerHTML = steps.map((s) => `<li>${s}</li>`).join("");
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
  el.lprPreviewBox.classList.remove("hidden");
  if (data.annotated_image_url) el.lprPreviewImg.src = data.annotated_image_url;
  el.lprPreviewMeta.innerHTML = `
    <strong>Biển số:</strong> ${data.plate_number || "(Chưa rõ)"} <span class="muted">[${data.plate_layout}]</span><br/>
    <strong>Độ tin cậy:</strong> ${(data.confidence * 100).toFixed(1)}% · <strong>Thời gian:</strong> ${data.inference_ms} ms<br/>
    <strong>Engine:</strong> ${data.engine_used}
  `;
}

function drawWebcamBox(data) {
  const canvas = el.webcamOverlay;
  if (!canvas || !el.webcamVideo.videoWidth) return;
  canvas.width = el.webcamVideo.videoWidth;
  canvas.height = el.webcamVideo.videoHeight;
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
  if (!webcamStream || !el.webcamVideo.videoWidth) {
    showAlert("Hãy bấm 'Bật Webcam' trước khi quét.", true);
    return;
  }
  const tmp = document.createElement("canvas");
  tmp.width = el.webcamVideo.videoWidth;
  tmp.height = el.webcamVideo.videoHeight;
  tmp.getContext("2d").drawImage(el.webcamVideo, 0, 0);

  const blob = await new Promise((resolve) => tmp.toBlob(resolve, "image/jpeg", 0.9));
  const fd = new FormData();
  fd.append("file", blob, "webcam_frame.jpg");

  const res = await fetch("/api/lpr/recognize", { method: "POST", body: fd });
  if (!res.ok) return;
  const data = await res.json();
  drawWebcamBox(data);
  applyLprPreview(data);
  el.webcamStatus.textContent = data.plate_number
    ? `Phát hiện: ${data.plate_number} (${data.inference_ms}ms)`
    : `Đang quét... (${data.inference_ms}ms)`;
}

function stopWebcam() {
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
  if (webcamStream) {
    stopWebcam();
    return;
  }
  try {
    webcamStream = await navigator.mediaDevices.getUserMedia({ video: { width: 1280, height: 720 } });
    el.webcamVideo.srcObject = webcamStream;
    el.btnWebcamToggle.textContent = "Tắt Webcam";
    el.webcamStatus.textContent = "Webcam Live · Sẵn sàng quét YOLO11s";
  } catch (err) {
    showAlert(`Không thể mở Webcam trên trình duyệt: ${err.message}`, true);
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
  if (!webcamStream) {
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
  showAlert(`Đang chạy YOLO11s + EasyOCR trên ảnh bãi xe thật: ${filename}...`);
  const fd = new FormData();
  fd.append("filename", filename);
  const res = await fetch("/api/demo/recognize-sample", { method: "POST", body: fd });
  const data = await res.json();
  if (!res.ok) {
    showAlert(data.detail || "Không thể quét ảnh mẫu.", true);
    return;
  }
  applyLprPreview(data);
  showAlert(`AI đọc xong: ${data.plate_number || data.raw_text || "Chưa rõ"} [${data.plate_layout}] (${data.inference_ms}ms)`);
});

el.btnRtspScan?.addEventListener("click", async () => {
  const source = el.inputRtspUrl.value.trim() || "0";
  showAlert(`Đang chụp khung hình từ nguồn Camera '${source}'...`);
  const fd = new FormData();
  fd.append("source", source);
  const res = await fetch("/api/camera/rtsp-recognize", { method: "POST", body: fd });
  const data = await res.json();
  if (!res.ok) {
    showAlert(data.detail || "Không kết nối được Camera RTSP/USB.", true);
    return;
  }
  applyLprPreview(data);
  showAlert(`Camera '${source}' -> ${data.plate_number || data.raw_text || "Chưa rõ"} (${data.inference_ms}ms)`);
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
    scene3d.handleRealtimeEvent(event);
    if (event.data_flow_trace) renderDataFlowTrace(event.data_flow_trace);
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

el.floorBtns.forEach((btn) => {
  btn.addEventListener("click", () => {
    const mode = btn.getAttribute("data-floor");
    el.floorBtns.forEach((b) => b.classList.replace("btn-primary", "btn-outline"));
    btn.classList.replace("btn-outline", "btn-primary");
    scene3d.setFloorView(mode);
  });
});

el.btnCalibrate.addEventListener("click", () => {
  calibrateEnabled = !calibrateEnabled;
  el.btnCalibrate.textContent = `Hiệu chỉnh tọa độ ô 3D: ${calibrateEnabled ? "BẬT" : "TẮT"}`;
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
  if (data.event?.data_flow_trace) renderDataFlowTrace(data.event.data_flow_trace);
  el.inputPlate.value = "";
  el.lprImageInput.value = "";
  await refreshAllData();
});

async function triggerCheckout(plate) {
  const gate = el.inputGate ? el.inputGate.value : "A";
  const res = await fetch("/api/checkout", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ plate_number: plate, camera_code: `CAM-${gate}-OUT`, payment_method: "VIETQR" }),
  });
  const data = await res.json();
  if (!res.ok) {
    const msg = data.detail?.message || data.detail || "Check-out thất bại.";
    showAlert(msg, true);
    return;
  }
  showAlert(
    `Xe ${data.session.plate_snapshot_out} rời ô ${data.session.slot_code} | ` +
      `Thời gian: ${data.session.duration_minutes} phút | Phí: ${data.session.fee_amount.toLocaleString("vi-VN")} đ`
  );
  if (data.event?.data_flow_trace) renderDataFlowTrace(data.event.data_flow_trace);
  await refreshAllData();
}

el.btnCheckout.addEventListener("click", async () => {
  const plate = el.inputPlate.value.trim();
  if (!plate) {
    showAlert("Nhập biển số xe cần Check-out hoặc bấm nút 'Cho ra' ở bảng dưới.", true);
    return;
  }
  await triggerCheckout(plate);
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
  await triggerCheckout(btn.getAttribute("data-checkout-plate"));
});

// Khởi động hệ thống
await Promise.all([load3DModel(), loadAiStatusAndDemos()]);
await refreshAllData();
connectWebSocket();
