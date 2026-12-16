/**
 * app/web/static/js/scene3d_extras.js
 * ============================================================================
 * MODULE MỞ RỘNG MÔ PHỎNG 3D DIGITAL TWIN CAO CẤP CHO GRAND_RIVER_CENTER:
 *  1. 6 Mẫu xe 3D thực tế (Sedan, SUV, Hatchback, VinFast EV, Xe tay ga, Xe số)
 *     kèm trục đánh lái bánh trước, bánh quay theo tốc độ, xi-nhan & đèn lùi trắng.
 *  2. Bo cua mượt bằng đường cong Spline (Catmull-Rom / Quadratic Fillet).
 *  3. Thời tiết động (Mây 3D trôi + Mưa rơi 1.800 hạt + Ô che mưa tự bật cho người đi bộ).
 *  4. Mũi tên dẫn đường AR phát sáng dọc tuyến xe & Bảng LED đếm ô trống thực tế tại 7 Chốt.
 *  5. Bản đồ nhiệt mật độ đỗ xe 3D (3D Heatmap).
 */

import * as THREE from "three";

const GAME_PALETTE = [
  0xf47265, 0xf7c948, 0x56b4e9, 0x52c48c,
  0xf59e56, 0xa88beb, 0xf1efe7, 0xec87c0,
];

const RIDER_SHIRTS = [0xef4444, 0x3b82f6, 0x22c55e, 0xf59e0b, 0xa855f7, 0xec4899, 0x06b6d4, 0xf97316];
const RIDER_PANTS = [0x1e293b, 0x334155, 0x1d4ed8, 0x475569, 0x3f3f46];
const RIDER_HELMETS = [0xf8fafc, 0xfacc15, 0xef4444, 0x38bdf8, 0x10b981, 0xfb7185, 0x1e293b];
const RIDER_HAIR = [0x1f2937, 0x451a03, 0x78350f, 0x292524, 0x92400e];
const RIDER_SKINS = [0xffdfc4, 0xf6cba8, 0xeec09c];

function _makeToonOrStd(scene3d, mesh, colorHex, opts = {}, role = "person") {
  const mat = new THREE.MeshStandardMaterial({ color: colorHex, roughness: 0.72, ...opts });
  scene3d._attachDualMaterial(mesh, mat, role, false);
  return mesh;
}

/** Dựng người lái 3D ngồi trên Xe máy / Xe máy điện (đội mũ bảo hiểm, 2 tay nắm ghi-đông, chân gác để chân) */
function _buildSeatedMotoRider(scene3d, seed, isScooter, isEMoto) {
  const rider = new THREE.Group();
  const shirtCol = isEMoto ? [0x0ea5e9, 0x10b981, 0xf8fafc, 0x6366f1][seed % 4] : RIDER_SHIRTS[seed % RIDER_SHIRTS.length];
  const pantsCol = RIDER_PANTS[(seed >> 2) % RIDER_PANTS.length];
  const helmetCol = isEMoto ? 0xe0f2fe : RIDER_HELMETS[(seed >> 1) % RIDER_HELMETS.length];
  const hairCol = RIDER_HAIR[(seed >> 1) % RIDER_HAIR.length];
  const skinCol = RIDER_SKINS[seed % RIDER_SKINS.length];
  const bagCol = seed % 2 === 0 ? [0x1e293b, 0x0f766e, 0xd97706, 0x4f46e5][seed % 4] : null;

  // Hông ngồi trên yên xe (y ~ 0.96, z ~ -0.18)
  const hips = _makeToonOrStd(scene3d, new THREE.Mesh(new THREE.BoxGeometry(0.36, 0.16, 0.28)), pantsCol);
  hips.position.set(0, 0.99, -0.18);
  hips.castShadow = true;
  rider.add(hips);

  // Hai chân (đùi hướng ra trước-xuống + cẳng chân đặt lên sàn để chân + giày thể thao)
  for (const side of [-1, 1]) {
    const thigh = _makeToonOrStd(scene3d, new THREE.Mesh(new THREE.CapsuleGeometry(0.075, 0.26, 4, 6)), pantsCol);
    thigh.position.set(side * (isScooter ? 0.19 : 0.21), 0.84, 0.04);
    thigh.rotation.x = Math.PI * 0.34;
    thigh.rotation.z = -side * 0.12;
    rider.add(thigh);

    const calf = _makeToonOrStd(scene3d, new THREE.Mesh(new THREE.CapsuleGeometry(0.062, 0.28, 4, 6)), pantsCol);
    calf.position.set(side * (isScooter ? 0.21 : 0.23), 0.54, isScooter ? 0.18 : 0.06);
    calf.rotation.x = isScooter ? -0.14 : -0.32;
    rider.add(calf);

    const shoe = _makeToonOrStd(scene3d, new THREE.Mesh(new THREE.BoxGeometry(0.11, 0.09, 0.2)), 0xf8fafc);
    shoe.position.set(side * (isScooter ? 0.21 : 0.23), 0.36, isScooter ? 0.22 : 0.08);
    rider.add(shoe);
  }

  // Thân trên hơi nghiêng về phía trước tư thế cầm lái
  const torsoPivot = new THREE.Group();
  torsoPivot.position.set(0, 1.05, -0.18);
  torsoPivot.rotation.x = 0.18;
  rider.add(torsoPivot);

  const torso = _makeToonOrStd(scene3d, new THREE.Mesh(new THREE.BoxGeometry(0.38, 0.46, 0.24)), shirtCol);
  torso.position.set(0, 0.23, 0);
  torso.castShadow = true;
  torsoPivot.add(torso);

  // Ba lô nhỏ sau lưng cho sinh động (50% xe)
  if (seed % 2 === 0) {
    const packCol = [0x1e293b, 0x0f766e, 0xd97706, 0x4f46e5][seed % 4];
    const pack = _makeToonOrStd(scene3d, new THREE.Mesh(new THREE.BoxGeometry(0.28, 0.32, 0.13)), packCol);
    pack.position.set(0, 0.24, -0.17);
    torsoPivot.add(pack);
  }

  // 2 Cánh tay vươn thẳng từ vai tới đúng 2 tay nắm ghi-đông (x = ±0.34, y ~ 1.15, z ~ 0.44)
  for (const side of [-1, 1]) {
    const arm = _makeToonOrStd(scene3d, new THREE.Mesh(new THREE.CapsuleGeometry(0.056, 0.44, 4, 6)), shirtCol);
    arm.position.set(side * 0.27, 0.24, 0.28);
    arm.rotation.x = Math.PI * 0.36;
    arm.rotation.z = side * 0.14;
    torsoPivot.add(arm);

    const hand = _makeToonOrStd(scene3d, new THREE.Mesh(new THREE.SphereGeometry(0.058, 7, 7)), skinCol);
    hand.position.set(side * 0.34, 0.09, 0.56);
    torsoPivot.add(hand);
  }

  // Đầu + Mũ bảo hiểm 3/4 có kính chắn gió (xoay nhẹ theo hướng cua!)
  const headPivot = new THREE.Group();
  headPivot.position.set(0, 0.56, 0.02);
  headPivot.rotation.x = -0.14;
  torsoPivot.add(headPivot);

  const head = _makeToonOrStd(scene3d, new THREE.Mesh(new THREE.SphereGeometry(0.165, 10, 10)), skinCol);
  head.castShadow = true;
  headPivot.add(head);

  // Đôi mắt dễ thương nhìn thẳng phía trước (+Z)
  const eyeMat = new THREE.MeshBasicMaterial({ color: 0x0f172a });
  for (const side of [-1, 1]) {
    const eye = new THREE.Mesh(new THREE.SphereGeometry(0.02, 6, 6), eyeMat);
    eye.position.set(side * 0.055, 0.015, 0.148);
    headPivot.add(eye);
  }

  // Mũ bảo hiểm 3/4 phong cách Việt Nam + sọc trang trí + kính râm chắn gió
  const helmet = _makeToonOrStd(
    scene3d,
    new THREE.Mesh(new THREE.SphereGeometry(0.195, 12, 10, 0, Math.PI * 2, 0, Math.PI * 0.64)),
    helmetCol
  );
  helmet.position.set(0, 0.02, -0.01);
  helmet.rotation.x = -0.18;
  helmet.castShadow = true;
  headPivot.add(helmet);

  const visorMat = new THREE.MeshStandardMaterial({
    color: 0x0f172a,
    transparent: true,
    opacity: 0.65,
    roughness: 0.15,
    side: THREE.DoubleSide,
  });
  const visor = new THREE.Mesh(
    new THREE.CylinderGeometry(0.19, 0.19, 0.11, 12, 1, true, -Math.PI * 0.36, Math.PI * 0.72),
    visorMat
  );
  visor.position.set(0, 0.03, 0.01);
  headPivot.add(visor);

  return {
    group: rider,
    headPivot,
    torsoPivot,
    profile: {
      isMoto: true,
      shirt: shirtCol,
      pants: pantsCol,
      hair: hairCol,
      skin: skinCol,
      shoe: 0xf8fafc,
      bag: bagCol,
      hasPassenger: false,
    },
  };
}

/** Dựng nội thất ghế + vô-lăng + Tài xế 3D (và hành khách) ngồi lái bên trong cabin ô tô */
function _buildSeatedCarOccupants(scene3d, seed, bodyW, cabBaseY, cabH, cabZ) {
  const interior = new THREE.Group();
  const peopleGroup = new THREE.Group();
  interior.add(peopleGroup);
  const seatMat = new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.85 });
  const dashMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.8 });
  const wheelMat = new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.6 });

  const seatY = cabBaseY - 0.18;
  const driverX = bodyW * 0.21; // Xe tay lái thuận VN: đầu xe là +Z => bên trái tài xế là +X
  const driverZ = cabZ + 0.08;

  // Bảng tap-lô phía trước cabin
  const dash = new THREE.Mesh(new THREE.BoxGeometry(bodyW * 0.78, 0.24, 0.38), dashMat);
  dash.position.set(0, cabBaseY + 0.02, cabZ + 0.78);
  interior.add(dash);

  // Cột lái + Vô-lăng tròn phía trước tài xế (xoay theo góc đánh lái!)
  const steeringPivot = new THREE.Group();
  steeringPivot.position.set(driverX, cabBaseY + 0.14, driverZ + 0.5);
  steeringPivot.rotation.x = -0.45;
  const steerRing = new THREE.Mesh(new THREE.TorusGeometry(0.16, 0.026, 8, 16), wheelMat);
  steeringPivot.add(steerRing);
  const steerSpoke = new THREE.Mesh(new THREE.BoxGeometry(0.28, 0.03, 0.03), wheelMat);
  steeringPivot.add(steerSpoke);
  interior.add(steeringPivot);

  // 2 Ghế tựa lưng luôn ở lại trong xe (kể cả khi tài xế xuống xe đi vào TTTM!)
  for (const sx of [driverX, -driverX]) {
    const backrest = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.48, 0.11), seatMat);
    backrest.position.set(sx, seatY + 0.26, driverZ - 0.2);
    backrest.rotation.x = -0.14;
    interior.add(backrest);
  }

  const buildPersonInSeat = (sx, pSeed, isDriver) => {
    const pGrp = new THREE.Group();
    const shirtCol = RIDER_SHIRTS[pSeed % RIDER_SHIRTS.length];
    const pantsCol = RIDER_PANTS[(pSeed >> 2) % RIDER_PANTS.length];
    const hairCol = RIDER_HAIR[(pSeed >> 1) % RIDER_HAIR.length];
    const skinCol = RIDER_SKINS[pSeed % RIDER_SKINS.length];

    // Thân người ngồi nổi bật qua kính trong suốt
    const torso = _makeToonOrStd(scene3d, new THREE.Mesh(new THREE.BoxGeometry(0.36, 0.38, 0.22)), shirtCol);
    torso.position.set(sx, seatY + 0.26, driverZ - 0.04);
    pGrp.add(torso);

    // Hai tay: tài xế vươn ra nắm vô-lăng; hành khách đặt tay tự nhiên
    for (const side of [-1, 1]) {
      const arm = _makeToonOrStd(scene3d, new THREE.Mesh(new THREE.CapsuleGeometry(0.052, 0.32, 4, 6)), shirtCol);
      if (isDriver) {
        arm.position.set(sx + side * 0.19, seatY + 0.31, driverZ + 0.22);
        arm.rotation.x = Math.PI * 0.44;
        arm.rotation.z = side * 0.16;
      } else {
        arm.position.set(sx + side * 0.21, seatY + 0.22, driverZ + 0.06);
        arm.rotation.x = 0.35;
      }
      pGrp.add(arm);
    }

    // Đầu + Tóc (vừa khít trong cabin dưới nóc xe)
    const headPivot = new THREE.Group();
    const headY = Math.min(cabBaseY + cabH - 0.21, seatY + 0.56);
    headPivot.position.set(sx, headY, driverZ - 0.02);
    pGrp.add(headPivot);

    const head = _makeToonOrStd(scene3d, new THREE.Mesh(new THREE.SphereGeometry(0.155, 10, 10)), skinCol);
    headPivot.add(head);

    const eyeMat = new THREE.MeshBasicMaterial({ color: 0x0f172a });
    for (const side of [-1, 1]) {
      const eye = new THREE.Mesh(new THREE.SphereGeometry(0.019, 6, 6), eyeMat);
      eye.position.set(side * 0.052, 0.015, 0.14);
      headPivot.add(eye);
    }

    const hair = _makeToonOrStd(
      scene3d,
      new THREE.Mesh(new THREE.SphereGeometry(0.168, 10, 8, 0, Math.PI * 2, 0, Math.PI * 0.56)),
      hairCol
    );
    hair.position.set(0, 0.025, -0.015);
    hair.rotation.x = -0.15;
    headPivot.add(hair);

    peopleGroup.add(pGrp);
    return { headPivot, shirtCol, pantsCol, hairCol, skinCol };
  };

  // Luôn có Tài xế ngồi ghế lái bên trái (+X)
  const driverInfo = buildPersonInSeat(driverX, seed, true);

  // 50% ô tô có thêm hành khách ngồi ghế phụ bên phải (-X) cho sinh động
  let passInfo = null;
  if (seed % 2 === 1) {
    passInfo = buildPersonInSeat(-driverX, seed + 3, false);
    passInfo.headPivot.rotation.y = 0.18;
  }

  return {
    group: interior,
    peopleGroup,
    headPivot: driverInfo.headPivot,
    steeringPivot,
    profile: {
      isMoto: false,
      shirt: driverInfo.shirtCol,
      pants: driverInfo.pantsCol,
      hair: driverInfo.hairCol,
      skin: driverInfo.skinCol,
      shoe: 0xf8fafc,
      bag: null,
      hasPassenger: Boolean(passInfo),
      passShirt: passInfo?.shirtCol ?? null,
      passPants: passInfo?.pantsCol ?? null,
      passHair: passInfo?.hairCol ?? null,
      passSkin: passInfo?.skinCol ?? null,
    },
  };
}

function _hashStr(s = "") {
  let h = 0;
  for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) | 0;
  return Math.abs(h);
}

/** Tạo texture bóng tiếp xúc mềm (Contact AO) đặt dưới gầm xe & chân công trình */
let _cachedContactAoTex = null;
export function getContactAoTexture() {
  if (_cachedContactAoTex) return _cachedContactAoTex;
  const c = document.createElement("canvas");
  c.width = 128;
  c.height = 128;
  const ctx = c.getContext("2d");
  const g = ctx.createRadialGradient(64, 64, 14, 64, 64, 60);
  g.addColorStop(0, "rgba(15, 23, 42, 0.42)");
  g.addColorStop(0.65, "rgba(15, 23, 42, 0.18)");
  g.addColorStop(1, "rgba(15, 23, 42, 0.0)");
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 128, 128);
  _cachedContactAoTex = new THREE.CanvasTexture(c);
  return _cachedContactAoTex;
}

/**
 * Bo cua mượt các khúc rẽ vuông góc 90° thành cung tròn Bezier mềm mại (tránh bẻ góc gắt),
 * đồng thời giữ nguyên chỉ số điểm dừng an ninh (checkpointIndex) nếu có.
 */
export function smoothWaypointsWithCurves(rawPts, reserveTailCount = 0) {
  if (!rawPts || rawPts.length < 3) {
    return { points: rawPts ? rawPts.map((p) => p.clone()) : [], checkpointIdx: Math.max(0, (rawPts?.length || 1) - reserveTailCount) };
  }
  const splitAt = reserveTailCount > 0 ? Math.max(2, rawPts.length - reserveTailCount) : rawPts.length;
  const mainPts = rawPts.slice(0, splitAt);
  const tailPts = rawPts.slice(splitAt);

  const out = [mainPts[0].clone()];
  for (let i = 1; i < mainPts.length - 1; i++) {
    const prev = mainPts[i - 1];
    const curr = mainPts[i];
    const next = mainPts[i + 1];

    const v1 = new THREE.Vector3().subVectors(curr, prev);
    const v2 = new THREE.Vector3().subVectors(next, curr);
    const len1 = v1.length();
    const len2 = v2.length();
    if (len1 < 1.2 || len2 < 1.2) {
      out.push(curr.clone());
      continue;
    }

    const r = Math.min(3.0, len1 * 0.36, len2 * 0.36);
    const pStart = curr.clone().addScaledVector(v1.normalize(), -r);
    const pEnd = curr.clone().addScaledVector(v2.normalize(), r);
    const curve = new THREE.QuadraticBezierCurve3(pStart, curr.clone(), pEnd);
    const sampled = curve.getPoints(5);
    for (const sp of sampled) {
      if (out[out.length - 1].distanceTo(sp) > 0.2) out.push(sp);
    }
  }
  out.push(mainPts[mainPts.length - 1].clone());

  const checkpointIdx = out.length; // Điểm đầu tiên của tailPts (chính là stopPt trước Barrier!)
  for (const tp of tailPts) out.push(tp.clone());
  return { points: out, checkpointIdx };
}

/**
 * Dựng 6 mẫu phương tiện 3D đa dạng:
 *  - Ô tô: SEDAN, SUV, HATCHBACK, VINFAST_EV (có dải LED chữ V đặc trưng!)
 *  - Xe máy: SCOOTER (xe tay ga), UNDERBONE (xe số thể thao)
 * Kèm:
 *  - Màu sơn khớp với màu AI nhận diện từ ảnh thực tế (`colorHex`)
 *  - Khớp đánh lái bánh trước (`frontSteerPivots`), bánh xe quay (`wheelMeshes`)
 *  - Đèn xi-nhan vàng trái/phải (`leftBlinkers`, `rightBlinkers`), đèn lùi trắng (`reverseLights`), đèn phanh (`brakeLights`)
 */
export function buildDiverseVehicleMesh(scene3d, vehicleType = "CAR", plateNumber = "", options = {}) {
  const group = new THREE.Group();
  const seed = _hashStr(plateNumber || String(Math.random()));
  const isEMoto = vehicleType === "E_MOTORBIKE";
  const isMoto = vehicleType === "MOTORBIKE" || isEMoto;
  const isEv = Boolean(options.isEv) || isEMoto;

  let bodyColor = isEMoto ? [0x06b6d4, 0x22d3ee, 0xf8fafc, 0x34d399][seed % 4] : GAME_PALETTE[seed % GAME_PALETTE.length];
  if (options.colorHex) {
    try {
      bodyColor = new THREE.Color(options.colorHex).getHex();
    } catch (_) {
      /* giữ màu mặc định */
    }
  }

  let variant = "SEDAN";
  if (isEMoto) {
    variant = "E_SCOOTER";
  } else if (isMoto) {
    variant = seed % 2 === 0 ? "SCOOTER" : "UNDERBONE";
  } else if (isEv) {
    variant = "VINFAST_EV";
  } else {
    const carVariants = ["SEDAN", "SUV", "HATCHBACK", "VINFAST_EV"];
    variant = carVariants[seed % carVariants.length];
  }

  const wheelMeshes = [];
  const frontSteerPivots = [];
  const leftBlinkers = [];
  const rightBlinkers = [];
  const reverseLights = [];
  const brakeLights = [];
  let riderHead = null;
  let steeringPivot = null;
  let handlebarPivot = null;
  let occupantGroup = null;
  let occupantProfile = null;

  const bodyMat = new THREE.MeshStandardMaterial({ color: bodyColor, metalness: 0.48, roughness: 0.3 });
  // Kính cabin trong suốt ánh xanh nhẹ để nhìn rõ tài xế ngồi lái bên trong ô tô!
  const glassMat = new THREE.MeshStandardMaterial({
    color: 0xbae6fd,
    metalness: 0.25,
    roughness: 0.12,
    transparent: true,
    opacity: 0.30,
    depthWrite: false,
  });
  const tireMat = new THREE.MeshStandardMaterial({ color: 0x262c36, roughness: 0.85 });
  const rimMat = new THREE.MeshStandardMaterial({ color: 0xe2e8f0, metalness: 0.65, roughness: 0.28 });
  const darkTrimMat = new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.7 });

  const headlightMat = new THREE.MeshStandardMaterial({ color: 0xfef9c3, emissive: 0xfef08a, emissiveIntensity: 2.0 });
  const brakeMat = new THREE.MeshStandardMaterial({ color: 0xff3b3b, emissive: 0xef4444, emissiveIntensity: 1.4 });
  const reverseMat = new THREE.MeshStandardMaterial({ color: 0x64748b, emissive: 0xffffff, emissiveIntensity: 0.0 });
  const leftBlinkerMat = new THREE.MeshStandardMaterial({ color: 0x92400e, emissive: 0xf59e0b, emissiveIntensity: 0.0 });
  const rightBlinkerMat = new THREE.MeshStandardMaterial({ color: 0x92400e, emissive: 0xf59e0b, emissiveIntensity: 0.0 });

  // Bóng tiếp xúc (Contact AO) mềm dưới gầm xe
  const aoPlane = new THREE.Mesh(
    new THREE.PlaneGeometry(isMoto ? 1.15 : 2.65, isMoto ? 2.15 : 5.1),
    new THREE.MeshBasicMaterial({ map: getContactAoTexture(), transparent: true, depthWrite: false })
  );
  aoPlane.rotation.x = -Math.PI / 2;
  aoPlane.position.y = 0.03;
  group.add(aoPlane);

  if (isMoto) {
    // --- XE MÁY: TAY GA (SCOOTER), XE SỐ (UNDERBONE) hoặc XE MÁY ĐIỆN (E_SCOOTER có dải LED xanh cyan!) ---
    const isScooter = variant === "SCOOTER" || variant === "E_SCOOTER";
    const body = new THREE.Mesh(
      new THREE.BoxGeometry(isScooter ? 0.58 : 0.44, isScooter ? 0.52 : 0.36, isScooter ? 1.5 : 1.56),
      bodyMat
    );
    body.position.set(0, isScooter ? 0.56 : 0.64, isScooter ? 0 : -0.05);
    body.castShadow = true;
    scene3d._attachDualMaterial(body, bodyMat, "vehicle_body", true);
    group.add(body);

    const seat = new THREE.Mesh(
      new THREE.BoxGeometry(isScooter ? 0.48 : 0.38, 0.16, 0.78),
      new THREE.MeshStandardMaterial({ color: 0x2d2826, roughness: 0.85 })
    );
    seat.position.set(0, isScooter ? 0.88 : 0.86, -0.2);
    scene3d._attachDualMaterial(seat, seat.material, "vehicle_seat", false);
    group.add(seat);

    const frontShield = new THREE.Mesh(
      new THREE.BoxGeometry(isScooter ? 0.52 : 0.36, isScooter ? 0.68 : 0.52, isScooter ? 0.24 : 0.18),
      bodyMat
    );
    frontShield.position.set(0, 0.84, 0.52);
    frontShield.rotation.x = isScooter ? -0.22 : -0.35;
    scene3d._attachDualMaterial(frontShield, bodyMat, "vehicle_body", true);
    group.add(frontShield);

    handlebarPivot = new THREE.Group();
    handlebarPivot.position.set(0, 1.15, 0.44);
    const handlebar = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.035, 0.78, 8), rimMat);
    handlebar.rotation.z = Math.PI / 2;
    handlebarPivot.add(handlebar);
    // 2 tay nắm cao su đen ở 2 đầu ghi-đông
    for (const side of [-1, 1]) {
      const grip = new THREE.Mesh(new THREE.CylinderGeometry(0.044, 0.044, 0.16, 8), tireMat);
      grip.rotation.z = Math.PI / 2;
      grip.position.x = side * 0.34;
      handlebarPivot.add(grip);
    }
    group.add(handlebarPivot);

    // Gắn người lái 3D ngồi trên xe máy / xe máy điện (đội mũ bảo hiểm, cầm lái!)
    const motoRider = _buildSeatedMotoRider(scene3d, seed, isScooter, isEMoto);
    group.add(motoRider.group);
    riderHead = motoRider.headPivot;
    occupantGroup = motoRider.group;
    occupantProfile = motoRider.profile;

    const wheelGeo = new THREE.CylinderGeometry(0.28, 0.28, 0.14, 14);
    wheelGeo.rotateZ(Math.PI / 2);
    for (const [wz, isFront] of [[0.6, true], [-0.58, false]]) {
      const steerPivot = new THREE.Group();
      steerPivot.position.set(0, 0.28, wz);
      const wheel = new THREE.Mesh(wheelGeo, tireMat);
      scene3d._attachDualMaterial(wheel, tireMat, "vehicle_tire", false);
      steerPivot.add(wheel);
      group.add(steerPivot);
      wheelMeshes.push({ mesh: wheel, radius: 0.28 });
      if (isFront) frontSteerPivots.push(steerPivot);
    }

    const head = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.15, 0.08), headlightMat);
    head.position.set(0, 0.98, 0.66);
    group.add(head);

    // Dải đèn LED định vị xanh cyan đặc trưng cho Xe máy điện (VinFast Klara / Evo200)
    if (isEMoto) {
      const evLed = new THREE.MeshStandardMaterial({ color: 0x67e8f9, emissive: 0x06b6d4, emissiveIntensity: 2.4 });
      const ledBar = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.08, 0.08), evLed);
      ledBar.position.set(0, 0.78, 0.65);
      group.add(ledBar);
      const battAccent = new THREE.Mesh(new THREE.BoxGeometry(0.6, 0.12, 0.62), evLed);
      battAccent.position.set(0, 0.45, -0.05);
      group.add(battAccent);
    }

    const tail = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.13, 0.08), brakeMat);
    tail.position.set(0, 0.76, -0.78);
    group.add(tail);
    brakeLights.push(brakeMat);

    // Xi-nhan 2 bên tay lái / đuôi
    const lb = new THREE.Mesh(new THREE.BoxGeometry(0.1, 0.09, 0.09), leftBlinkerMat);
    lb.position.set(0.22, 0.76, -0.76);
    group.add(lb);
    leftBlinkers.push(leftBlinkerMat);

    const rb = new THREE.Mesh(new THREE.BoxGeometry(0.1, 0.09, 0.09), rightBlinkerMat);
    rb.position.set(-0.22, 0.76, -0.76);
    group.add(rb);
    rightBlinkers.push(rightBlinkerMat);
  } else {
    // --- Ô TÔ: SEDAN / SUV / HATCHBACK / VINFAST EV ---
    const isSuv = variant === "SUV" || variant === "VINFAST_EV";
    const isHatch = variant === "HATCHBACK";
    const bodyW = isSuv ? 2.02 : 1.92;
    const bodyL = isHatch ? 3.85 : isSuv ? 4.55 : 4.35;
    const bodyH = isSuv ? 0.78 : 0.64;
    const wheelR = isSuv ? 0.4 : 0.34;

    const chassis = new THREE.Mesh(new THREE.BoxGeometry(bodyW, bodyH, bodyL), bodyMat);
    chassis.position.set(0, wheelR + bodyH * 0.42, 0);
    chassis.castShadow = true;
    scene3d._attachDualMaterial(chassis, bodyMat, "vehicle_body", true);
    group.add(chassis);

    // Cabin kính trong suốt + 4 trụ cột A/C + Tài xế 3D (và hành khách) ngồi lái bên trong!
    const cabL = isSuv ? 2.65 : isHatch ? 2.3 : 2.1;
    const cabH = isSuv ? 0.74 : 0.64;
    const cabZ = isSuv ? -0.32 : isHatch ? -0.35 : -0.18;
    const cabBaseY = wheelR + bodyH * 0.92;

    // Nội thất ghế + vô-lăng + người lái ngồi bên trong cabin (add trước lớp kính trong suốt)
    const occupants = _buildSeatedCarOccupants(scene3d, seed, bodyW, cabBaseY, cabH, cabZ);
    group.add(occupants.group);
    riderHead = occupants.headPivot;
    steeringPivot = occupants.steeringPivot;
    occupantGroup = occupants.peopleGroup;
    occupantProfile = occupants.profile;

    // 4 Trụ đỡ nóc xe (A-pillar & C-pillar) giúp khung kính rõ nét dù kính trong suốt
    const pillarW = bodyW * 0.41;
    const pillarZ = cabL * 0.46;
    for (const sx of [-1, 1]) {
      for (const sz of [-1, 1]) {
        const pillar = new THREE.Mesh(new THREE.BoxGeometry(0.08, cabH, 0.09), darkTrimMat);
        pillar.position.set(sx * pillarW, cabBaseY + cabH * 0.5, cabZ + sz * pillarZ);
        group.add(pillar);
      }
    }

    const cabin = new THREE.Mesh(new THREE.BoxGeometry(bodyW * 0.85, cabH, cabL), glassMat);
    cabin.position.set(0, cabBaseY + cabH * 0.48, cabZ);
    cabin.renderOrder = 2;
    scene3d._attachDualMaterial(cabin, glassMat, "glass", true);
    group.add(cabin);

    const roof = new THREE.Mesh(new THREE.BoxGeometry(bodyW * 0.82, 0.09, cabL * 0.9), bodyMat);
    roof.position.set(0, cabBaseY + cabH + 0.02, cabZ);
    scene3d._attachDualMaterial(roof, bodyMat, "vehicle_body", true);
    group.add(roof);

    // Thanh giá nóc cho SUV
    if (variant === "SUV") {
      for (const rx of [-bodyW * 0.34, bodyW * 0.34]) {
        const rail = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.09, cabL * 0.78), darkTrimMat);
        rail.position.set(rx, cabBaseY + cabH + 0.1, cabZ);
        group.add(rail);
      }
    }

    // Dải đèn LED chữ V thương hiệu VinFast EV ở đầu & đuôi xe!
    if (variant === "VINFAST_EV") {
      const vfLedMat = new THREE.MeshStandardMaterial({ color: 0xe0f2fe, emissive: 0x38bdf8, emissiveIntensity: 2.6 });
      for (const side of [-1, 1]) {
        const wingF = new THREE.Mesh(new THREE.BoxGeometry(0.68, 0.08, 0.08), vfLedMat);
        wingF.position.set(side * 0.34, wheelR + bodyH * 0.56, bodyL / 2 + 0.04);
        wingF.rotation.z = side * 0.24;
        group.add(wingF);

        const wingR = new THREE.Mesh(new THREE.BoxGeometry(0.68, 0.08, 0.08), brakeMat);
        wingR.position.set(side * 0.34, wheelR + bodyH * 0.58, -bodyL / 2 - 0.04);
        wingR.rotation.z = side * 0.24;
        group.add(wingR);
      }
    }

    // 4 Bánh xe quay + 2 khớp đánh lái phía trước (+Z)
    const wheelGeo = new THREE.CylinderGeometry(wheelR, wheelR, 0.24, 14);
    wheelGeo.rotateZ(Math.PI / 2);
    const hubGeo = new THREE.CylinderGeometry(wheelR * 0.52, wheelR * 0.52, 0.26, 8);
    hubGeo.rotateZ(Math.PI / 2);
    const spokeGeo = new THREE.BoxGeometry(0.28, wheelR * 1.15, 0.06);

    const wSpecs = [
      [-bodyW / 2 + 0.05, wheelR, bodyL * 0.31, true],
      [bodyW / 2 - 0.05,  wheelR, bodyL * 0.31, true],
      [-bodyW / 2 + 0.05, wheelR, -bodyL * 0.31, false],
      [bodyW / 2 - 0.05,  wheelR, -bodyL * 0.31, false],
    ];
    for (const [wx, wy, wz, isFront] of wSpecs) {
      const steerPivot = new THREE.Group();
      steerPivot.position.set(wx, wy, wz);
      const wheelGrp = new THREE.Group();
      const tire = new THREE.Mesh(wheelGeo, tireMat);
      scene3d._attachDualMaterial(tire, tireMat, "vehicle_tire", false);
      wheelGrp.add(tire);
      const hub = new THREE.Mesh(hubGeo, rimMat);
      wheelGrp.add(hub);
      // Thanh nan hoa giúp nhìn cực rõ bánh đang lăn tròn!
      const spoke = new THREE.Mesh(spokeGeo, darkTrimMat);
      wheelGrp.add(spoke);

      steerPivot.add(wheelGrp);
      group.add(steerPivot);
      wheelMeshes.push({ mesh: wheelGrp, radius: wheelR });
      if (isFront) frontSteerPivots.push(steerPivot);
    }

    // Đèn pha (+Z), đèn phanh (-Z), đèn lùi trắng (-Z) & xi-nhan vàng 4 góc!
    const lampY = wheelR + bodyH * 0.52;
    for (const side of [-1, 1]) {
      const lx = side * bodyW * 0.34;
      const hl = new THREE.Mesh(new THREE.BoxGeometry(0.36, 0.16, 0.09), headlightMat);
      hl.position.set(lx, lampY, bodyL / 2 + 0.03);
      group.add(hl);

      const tl = new THREE.Mesh(new THREE.BoxGeometry(0.36, 0.15, 0.09), brakeMat);
      tl.position.set(lx, lampY + 0.04, -bodyL / 2 - 0.03);
      group.add(tl);

      const rev = new THREE.Mesh(new THREE.BoxGeometry(0.18, 0.12, 0.09), reverseMat);
      rev.position.set(side * bodyW * 0.16, lampY + 0.04, -bodyL / 2 - 0.035);
      group.add(rev);

      // Trong hệ +Z là đầu xe, phía Trái tài xế là +X, phía Phải là -X
      const bMat = side > 0 ? leftBlinkerMat : rightBlinkerMat;
      const bf = new THREE.Mesh(new THREE.BoxGeometry(0.15, 0.13, 0.1), bMat);
      bf.position.set(side * (bodyW * 0.45), lampY, bodyL / 2 + 0.02);
      group.add(bf);
      const br = new THREE.Mesh(new THREE.BoxGeometry(0.15, 0.13, 0.1), bMat);
      br.position.set(side * (bodyW * 0.45), lampY + 0.04, -bodyL / 2 - 0.02);
      group.add(br);
    }
    brakeLights.push(brakeMat);
    reverseLights.push(reverseMat);
    leftBlinkers.push(leftBlinkerMat);
    rightBlinkers.push(rightBlinkerMat);
  }

  if (plateNumber) {
    group.add(scene3d._createPlateSprite(plateNumber, isMoto));
  }

  group.userData.rig = {
    variant,
    isMoto,
    wheelMeshes,
    frontSteerPivots,
    leftBlinkers,
    rightBlinkers,
    reverseLights,
    brakeLights,
    riderHead,
    steeringPivot,
    handlebarPivot,
    occupantGroup,
    occupantProfile,
  };
  return group;
}

/**
 * Hệ thống Thời tiết động: 14 cụm mây 3D trôi nhẹ trên bầu trời + 1.800 tia mưa rơi ngoài trời.
 */
export function buildWeatherSystem(scene3d) {
  // 1. Mây 3D bồng bềnh phong cách Game 3D
  const cloudGroup = new THREE.Group();
  const cloudMat = new THREE.MeshToonMaterial({ color: 0xffffff, gradientMap: scene3d._toonGradientMap, transparent: true, opacity: 0.92 });
  const clouds = [];
  for (let i = 0; i < 14; i++) {
    const cg = new THREE.Group();
    const puffs = 3 + (i % 3);
    for (let p = 0; p < puffs; p++) {
      const r = 4.5 + ((i + p) % 3) * 2.2;
      const puff = new THREE.Mesh(new THREE.DodecahedronGeometry(r, 1), cloudMat);
      puff.position.set((p - 1) * 5.2, (p % 2) * 1.4, ((p % 3) - 1) * 2.2);
      puff.scale.set(1.3, 0.65, 1.0);
      cg.add(puff);
    }
    const cx = -220 + (i * 34) % 440;
    const cy = 62 + (i % 4) * 9;
    const cz = -180 + ((i * 57) % 360);
    cg.position.set(cx, cy, cz);
    cloudGroup.add(cg);
    clouds.push({ mesh: cg, speed: 2.2 + (i % 4) * 0.7 });
  }
  scene3d.scene.add(cloudGroup);

  // 2. Hệ thống hạt Mưa 3D (ẩn mặc định ở chế độ Nắng đẹp)
  const rainCount = 1800;
  const positions = new Float32Array(rainCount * 3);
  for (let i = 0; i < rainCount; i++) {
    positions[i * 3] = (Math.random() - 0.5) * 300;
    positions[i * 3 + 1] = Math.random() * 85;
    positions[i * 3 + 2] = (Math.random() - 0.5) * 280;
  }
  const rainGeo = new THREE.BufferGeometry();
  rainGeo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  const rainMat = new THREE.PointsMaterial({
    color: 0xbae6fd,
    size: 0.55,
    transparent: true,
    opacity: 0.72,
    depthWrite: false,
  });
  const rainPoints = new THREE.Points(rainGeo, rainMat);
  rainPoints.visible = false;
  scene3d.scene.add(rainPoints);

  return { cloudGroup, clouds, rainPoints, rainGeo };
}

/** Gắn 1 chiếc Ô che mưa pastel dễ thương lên tay nhân vật người đi bộ (tự bung ra khi bật Trời Mưa!) */
export function attachWalkerUmbrella(scene3d, personGroup, colorHex) {
  const umb = new THREE.Group();
  umb.position.set(0.32, 1.85, 0.12);
  const stick = new THREE.Mesh(
    new THREE.CylinderGeometry(0.02, 0.02, 0.68, 6),
    new THREE.MeshStandardMaterial({ color: 0x334155 })
  );
  stick.position.y = -0.26;
  umb.add(stick);

  const domeMat = new THREE.MeshStandardMaterial({ color: colorHex, roughness: 0.5, side: THREE.DoubleSide });
  const dome = new THREE.Mesh(new THREE.ConeGeometry(0.55, 0.24, 10, 1, true), domeMat);
  dome.position.y = 0.08;
  scene3d._attachDualMaterial(dome, domeMat, "umbrella", false);
  umb.add(dome);

  umb.visible = false;
  personGroup.add(umb);
  return umb;
}

/**
 * Tạo chuỗi mũi tên chỉ dẫn AR phát sáng lơ lửng dọc theo lộ trình xe vào bãi.
 */
export function buildARGuidanceArrows(waypoints, colorHex = 0x22c55e) {
  const group = new THREE.Group();
  const arrows = [];
  if (!waypoints || waypoints.length < 2) return { group, arrows };

  const shape = new THREE.Shape();
  shape.moveTo(0, 0.9);
  shape.lineTo(0.75, -0.35);
  shape.lineTo(0.32, -0.35);
  shape.lineTo(0, 0.22);
  shape.lineTo(-0.32, -0.35);
  shape.lineTo(-0.75, -0.35);
  shape.closePath();
  const arrowGeo = new THREE.ShapeGeometry(shape);
  arrowGeo.rotateX(-Math.PI / 2);

  let accum = 0;
  const spacing = 5.5;
  for (let i = 0; i < waypoints.length - 1; i++) {
    const a = waypoints[i];
    const b = waypoints[i + 1];
    const seg = new THREE.Vector3().subVectors(b, a);
    const len = seg.length();
    if (len < 0.5) continue;
    const dir = seg.clone().normalize();
    const yaw = Math.atan2(dir.x, dir.z);

    let d = spacing - (accum % spacing);
    while (d < len) {
      const pos = a.clone().addScaledVector(dir, d);
      const mat = new THREE.MeshBasicMaterial({
        color: colorHex,
        transparent: true,
        opacity: 0.85,
        side: THREE.DoubleSide,
      });
      const mesh = new THREE.Mesh(arrowGeo, mat);
      mesh.position.set(pos.x, pos.y + 0.36, pos.z);
      mesh.rotation.y = yaw;
      group.add(mesh);
      arrows.push({ mesh, mat, idx: arrows.length });
      d += spacing;
    }
    accum += len;
  }
  return { group, arrows };
}

/**
 * Tạo bảng LED điện tử đếm số ô trống thời gian thực gắn ngay trên từng Chốt kiểm soát (7 chốt).
 */
export function createZoneLedCounter(zoneTitle) {
  const canvas = document.createElement("canvas");
  canvas.width = 384;
  canvas.height = 96;
  const ctx = canvas.getContext("2d");
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;

  const mat = new THREE.MeshBasicMaterial({ map: tex, side: THREE.FrontSide });
  const grp = new THREE.Group();
  const core = new THREE.Mesh(new THREE.BoxGeometry(5.2, 1.2, 0.14), new THREE.MeshStandardMaterial({ color: 0x0f172a }));
  grp.add(core);
  const f = new THREE.Mesh(new THREE.PlaneGeometry(5.1, 1.15), mat);
  f.position.z = 0.09;
  grp.add(f);
  const b = new THREE.Mesh(new THREE.PlaneGeometry(5.1, 1.15), mat);
  b.position.z = -0.09;
  b.rotation.y = Math.PI;
  grp.add(b);

  const ledObj = { group: grp, canvas, ctx, tex, zoneTitle };
  updateZoneLedCounter(ledObj, 0, 0);
  return ledObj;
}

export function updateZoneLedCounter(ledObj, available, total) {
  if (!ledObj) return;
  const { ctx, tex, zoneTitle } = ledObj;
  ctx.fillStyle = "#090d16";
  ctx.fillRect(0, 0, 384, 96);
  ctx.strokeStyle = available === 0 ? "#ef4444" : available <= Math.max(2, total * 0.2) ? "#f59e0b" : "#22c55e";
  ctx.lineWidth = 6;
  ctx.strokeRect(4, 4, 376, 88);

  ctx.fillStyle = "#94a3b8";
  ctx.font = "bold 22px Consolas, monospace";
  ctx.textAlign = "center";
  ctx.fillText(zoneTitle, 192, 30);

  ctx.fillStyle = available === 0 ? "#f87171" : available <= Math.max(2, total * 0.2) ? "#fbbf24" : "#4ade80";
  ctx.font = "900 36px Consolas, monospace";
  ctx.fillText(available === 0 ? "ĐẦY CHỖ (0)" : `TRỐNG: ${available}/${total}`, 192, 72);
  tex.needsUpdate = true;
}

/**
 * Dựng lớp Bản đồ nhiệt mật độ đỗ xe 3D (3D Heatmap) bằng trụ sáng nhiệt màu Xanh -> Vàng -> Đỏ.
 */
export function buildHeatmapOverlay(heatmapSlots = []) {
  const group = new THREE.Group();
  const col = new THREE.Color();
  for (const s of heatmapSlots) {
    const heat = Math.max(0.05, Math.min(1.0, s.heat || 0.1));
    // Nội suy màu nhiệt: Xanh dương (0.62) -> Xanh lá (0.35) -> Vàng (0.14) -> Đỏ (0.0)
    col.setHSL((1.0 - heat) * 0.62, 0.92, 0.52);

    const h = 0.4 + heat * 3.8;
    const mat = new THREE.MeshBasicMaterial({
      color: col.clone(),
      transparent: true,
      opacity: 0.48 + heat * 0.32,
    });
    const pillar = new THREE.Mesh(new THREE.BoxGeometry(1.4, h, 1.4), mat);
    pillar.position.set(s.pos_x, s.pos_y + h / 2 + 0.08, s.pos_z);
    group.add(pillar);
  }
  return group;
}
