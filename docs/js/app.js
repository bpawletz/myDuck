import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

import * as geom from "./geometry.js";
import {
  PRESET_SCRIPTS,
  QUICK_TEMPLATES,
  buildAIPrompt,
  buildBaseDuckOnly,
  buildRepairPrompt,
  buildSantaDuck,
} from "./presets.js";
import {
  exportAllBundleZip,
  exportPlate3MF,
  exportPlateSTLZip,
  safeFilename,
  triggerDownload,
} from "./exporter.js";

// ---------------------------------------------------------------------------
// State
// ---------------------------------------------------------------------------
const state = {
  assembly: null,
  exploded: false,
  wireframe: false,
  showBed: true,
  activePlate: null,
  lastError: "",
};

const el = {
  canvasWrap: document.getElementById("viewport-canvas-wrap"),
  presetSelect: document.getElementById("preset-select"),
  tolInput: document.getElementById("tol-input"),
  pegInput: document.getElementById("peg-input"),
  rebuildBtn: document.getElementById("rebuild-btn"),
  downloadBundleBtn: document.getElementById("download-bundle-btn"),
  viewAssembledBtn: document.getElementById("view-assembled-btn"),
  viewExplodedBtn: document.getElementById("view-exploded-btn"),
  toggleBedBtn: document.getElementById("toggle-bed-btn"),
  toggleWireBtn: document.getElementById("toggle-wire-btn"),
  resetCameraBtn: document.getElementById("reset-camera-btn"),
  plateFocusBanner: document.getElementById("plate-focus-banner"),
  plateFocusLabel: document.getElementById("plate-focus-label"),
  showAllPlatesBtn: document.getElementById("show-all-plates-btn"),
  statusDot: document.getElementById("status-dot"),
  statusText: document.getElementById("status-text"),
  buildMetrics: document.getElementById("build-metrics"),
  plateCountBadge: document.getElementById("plate-count-badge"),
  modelTitle: document.getElementById("model-title"),
  modelDesc: document.getElementById("model-desc"),
  platesList: document.getElementById("plates-list"),
  codeEditor: document.getElementById("code-editor"),
  runCodeBtn: document.getElementById("run-code-btn"),
  quickTemplateList: document.getElementById("quick-template-list"),
  aiGoalInput: document.getElementById("ai-goal-input"),
  copyPromptBtn: document.getElementById("copy-prompt-btn"),
  copyFeedback: document.getElementById("copy-feedback"),
  aiPasteInput: document.getElementById("ai-paste-input"),
  applyPasteBtn: document.getElementById("apply-paste-btn"),
  errorBox: document.getElementById("error-box"),
  errorBoxText: document.getElementById("error-box-text"),
  copyRepairBtn: document.getElementById("copy-repair-btn"),
};

// ---------------------------------------------------------------------------
// Three.js Scene
// ---------------------------------------------------------------------------
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(38, 1, 0.5, 2000);
camera.position.set(85, 78, 118);

const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.05;
el.canvasWrap.appendChild(renderer.domElement);

const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.dampingFactor = 0.08;
controls.target.set(0, 32, 0);
controls.update();

scene.add(new THREE.HemisphereLight(0xffffff, 0x444a58, 1.15));

const keyLight = new THREE.DirectionalLight(0xfffaf0, 1.55);
keyLight.position.set(90, 160, 110);
keyLight.castShadow = true;
keyLight.shadow.mapSize.set(1024, 1024);
keyLight.shadow.camera.near = 20;
keyLight.shadow.camera.far = 450;
const d = 130;
keyLight.shadow.camera.left = -d;
keyLight.shadow.camera.right = d;
keyLight.shadow.camera.top = d;
keyLight.shadow.camera.bottom = -d;
scene.add(keyLight);

const fillLight = new THREE.DirectionalLight(0xdbeafe, 0.55);
fillLight.position.set(-100, 60, -80);
scene.add(fillLight);

// Creality K3 260 x 260 mm build plate
const bedGroup = new THREE.Group();
const grid = new THREE.GridHelper(260, 26, 0x8b95a5, 0x525c6b);
grid.material.opacity = 0.35;
grid.material.transparent = true;
bedGroup.add(grid);

const shadowPlane = new THREE.Mesh(
  new THREE.PlaneGeometry(260, 260),
  new THREE.ShadowMaterial({ opacity: 0.16 })
);
shadowPlane.rotation.x = -Math.PI / 2;
shadowPlane.receiveShadow = true;
bedGroup.add(shadowPlane);

const bedOutline = new THREE.LineSegments(
  new THREE.EdgesGeometry(new THREE.BoxGeometry(260, 0.4, 260)),
  new THREE.LineBasicMaterial({ color: 0xd97706, transparent: true, opacity: 0.55 })
);
bedOutline.position.y = -0.2;
bedGroup.add(bedOutline);
scene.add(bedGroup);

const modelGroup = new THREE.Group();
scene.add(modelGroup);

function resizeViewport() {
  const w = el.canvasWrap.clientWidth || 1;
  const h = el.canvasWrap.clientHeight || 1;
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  renderer.setSize(w, h, false);
}
new ResizeObserver(resizeViewport).observe(el.canvasWrap);
resizeViewport();

function animate() {
  requestAnimationFrame(animate);
  controls.update();
  renderer.render(scene, camera);
}
animate();

function frameCameraToModel() {
  const box = new THREE.Box3().setFromObject(modelGroup);
  if (box.isEmpty()) return;
  const center = box.getCenter(new THREE.Vector3());
  const size = box.getSize(new THREE.Vector3());
  const maxDim = Math.max(size.x, size.y, size.z, 20);
  const dist = maxDim * 1.9;
  controls.target.copy(center);
  camera.position.set(center.x + dist * 0.72, center.y + dist * 0.55, center.z + dist * 0.85);
  controls.update();
}

function setStatus(mode, text, metrics) {
  el.statusDot.className = `status-dot ${mode}`;
  el.statusText.textContent = text;
  if (metrics !== undefined) el.buildMetrics.textContent = metrics;
}

function showError(msg) {
  state.lastError = msg || "";
  if (msg) {
    el.errorBoxText.textContent = msg;
    el.errorBox.hidden = false;
  } else {
    el.errorBox.hidden = true;
  }
}

// ---------------------------------------------------------------------------
// Render Assembly directly from Manifold WASM into Three.js (Z-up -> Y-up)
// ---------------------------------------------------------------------------
function disposeGroup(group) {
  group.traverse((obj) => {
    if (obj.isMesh) {
      obj.geometry?.dispose();
      obj.material?.dispose();
    }
  });
  group.clear();
}

function renderAssemblyToViewport(autoFrame = false) {
  if (!state.assembly) return;
  disposeGroup(modelGroup);

  const parts = state.activePlate
    ? state.assembly.partsForPlate(state.activePlate)
    : state.assembly.parts;

  const nonEmpty = parts.filter((p) => !p.part.isEmpty());
  let shiftX = 0, shiftY = 0, shiftZ = 0;

  if (state.activePlate && nonEmpty.length) {
    const bbs = nonEmpty.map((p) => p.part.boundingBox());
    const minX = Math.min(...bbs.map((b) => b.min[0]));
    const maxX = Math.max(...bbs.map((b) => b.max[0]));
    const minY = Math.min(...bbs.map((b) => b.min[1]));
    const maxY = Math.max(...bbs.map((b) => b.max[1]));
    const minZ = Math.min(...bbs.map((b) => b.min[2]));
    shiftX = -(minX + maxX) * 0.5;
    shiftY = -(minY + maxY) * 0.5;
    shiftZ = -minZ;
  }

  for (const cp of nonEmpty) {
    const { positions, indices } = cp.part.getMeshData();
    const ox = state.activePlate ? shiftX : (state.exploded ? cp.explodedOffset[0] : 0);
    const oy = state.activePlate ? shiftY : (state.exploded ? cp.explodedOffset[1] : 0);
    const oz = state.activePlate ? shiftZ : (state.exploded ? cp.explodedOffset[2] : 0);

    // Convert Z-up CAD (x, y, z) -> Y-up Three.js (x, z, -y)
    const yUpPos = new Float32Array(positions.length);
    for (let i = 0; i < positions.length; i += 3) {
      const x = positions[i] + ox;
      const y = positions[i + 1] + oy;
      const z = positions[i + 2] + oz;
      yUpPos[i] = x;
      yUpPos[i + 1] = z;
      yUpPos[i + 2] = -y;
    }

    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.BufferAttribute(yUpPos, 3));
    geometry.setIndex(new THREE.BufferAttribute(indices, 1));
    geometry.computeVertexNormals();

    const material = new THREE.MeshStandardMaterial({
      color: new THREE.Color(cp.filament.hex),
      roughness: cp.filament.roughness,
      metalness: 0.06,
      wireframe: state.wireframe,
    });

    const mesh = new THREE.Mesh(geometry, material);
    mesh.name = cp.name;
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    modelGroup.add(mesh);
  }

  if (state.activePlate) {
    el.plateFocusBanner.hidden = false;
    el.plateFocusLabel.textContent = `Solo Plate: ${state.activePlate}`;
  } else {
    el.plateFocusBanner.hidden = true;
  }

  if (autoFrame) frameCameraToModel();
}

function renderPlatesList() {
  if (!state.assembly) return;
  const plates = state.assembly.plateSummary();
  el.plateCountBadge.textContent = String(plates.length);
  el.platesList.innerHTML = "";

  for (const plate of plates) {
    const card = document.createElement("div");
    card.className = `plate-card${state.activePlate === plate.plate ? " active" : ""}`;
    const badgeClass = plate.k3_compatible ? "ok" : "warn";
    const badgeText = plate.k3_compatible
      ? `${plate.color_count}/4 Colors · K3 OK`
      : `${plate.color_count}/4 Colors · Split Needed`;

    const swatchesHtml = plate.colors
      .map((c) => `<span class="swatch-pill"><span class="swatch-dot" style="background:${plate.color_hexes[c] || "#888"}"></span>${c}</span>`)
      .join("");

    const dims = plate.dimensions_mm;
    card.innerHTML = `
      <div class="plate-card-top">
        <span class="plate-name">${plate.plate}</span>
        <span class="k3-badge ${badgeClass}">${badgeText}</span>
      </div>
      <div class="swatch-row">${swatchesHtml}</div>
      <div class="plate-meta">
        <span>${dims.x} × ${dims.y} × ${dims.z} mm</span>
        <span>~${plate.est_filament_g} g</span>
      </div>
      <div class="plate-actions">
        <button type="button" class="btn tiny secondary solo-btn">${state.activePlate === plate.plate ? "Show All" : "Solo"}</button>
        <button type="button" class="btn tiny primary dl-3mf-btn">3MF</button>
        <button type="button" class="btn tiny secondary dl-stl-btn">STL Zip</button>
      </div>
    `;

    card.querySelector(".solo-btn").addEventListener("click", () => {
      state.activePlate = state.activePlate === plate.plate ? null : plate.plate;
      renderPlatesList();
      renderAssemblyToViewport(true);
    });

    card.querySelector(".dl-3mf-btn").addEventListener("click", async () => {
      const blob = await exportPlate3MF(state.assembly, plate.plate, true);
      triggerDownload(blob, `${safeFilename(plate.plate)}.3mf`);
    });

    card.querySelector(".dl-stl-btn").addEventListener("click", async () => {
      const blob = await exportPlateSTLZip(state.assembly, plate.plate);
      triggerDownload(blob, `${safeFilename(plate.plate)}_STLs.zip`);
    });

    el.platesList.appendChild(card);
  }
}

// ---------------------------------------------------------------------------
// Execute User / AI JavaScript Model Script in Browser
// ---------------------------------------------------------------------------
function runModelCode(autoFrame = false) {
  const code = el.codeEditor.value;
  const tol = parseFloat(el.tolInput.value) || 0.2;
  const pegRadius = parseFloat(el.pegInput.value) || 5.0;

  setStatus("busy", "Building watertight 3D…");
  showError("");

  const t0 = performance.now();
  try {
    const sdk = {
      Assembly: geom.Assembly,
      Part: geom.Part,
      TOL: tol,
      PEG_RADIUS: pegRadius,
      NECK_CENTER: geom.NECK_CENTER,
      HAT_CENTER: geom.HAT_CENTER,
      SCARF_CENTER: geom.SCARF_CENTER,
      sphere: geom.sphere,
      cylinder: geom.cylinder,
      cone: geom.cone,
      box: geom.box,
      torus: geom.torus,
      torusArc: geom.torusArc,
      loftSections: geom.loftSections,
      extrudePolygon: geom.extrudePolygon,
      sweepBezier: geom.sweepBezier,
      sweepBezierRibbon: geom.sweepBezierRibbon,
      bezierPoint: geom.bezierPoint,
      bezierTangent: geom.bezierTangent,
      unionAll: geom.unionAll,
      hatSocketCutter: geom.hatSocketCutter,
      neckSocketCutter: geom.neckSocketCutter,
      makeHatMount: geom.makeHatMount,
      buildSantaDuck,
      buildBaseDuckOnly,
    };

    const argNames = Object.keys(sdk);
    const argVals = Object.values(sdk);
    const wrapped = `${code}\n;if (typeof buildModel !== 'function') { throw new Error("Script must define function buildModel(tol, pegRadius)"); }\nreturn buildModel(TOL, PEG_RADIUS);`;
    const runner = new Function(...argNames, wrapped);
    const asm = runner(...argVals);

    if (!(asm instanceof geom.Assembly) || !asm.parts.length) {
      throw new Error("buildModel() must return a non-empty Assembly.");
    }

    const ms = Math.round(performance.now() - t0);
    state.assembly = asm;
    if (state.activePlate && !asm.plateNames().includes(state.activePlate)) {
      state.activePlate = null;
    }

    el.modelTitle.textContent = asm.title || "3D Model";
    el.modelDesc.textContent = asm.description || "Creality K3 modular print plates";

    const plates = asm.plateSummary();
    const k3Ok = plates.every((p) => p.k3_compatible);
    setStatus(
      k3Ok ? "ok" : "err",
      k3Ok ? "Watertight & Ready" : "Plate exceeds 4 colors",
      `${ms} ms · ${plates.length} plates · ${asm.parts.length} parts`
    );

    renderPlatesList();
    renderAssemblyToViewport(autoFrame);
  } catch (err) {
    setStatus("err", "Build error", "");
    showError(err?.message || String(err));
  }
}

// ---------------------------------------------------------------------------
// Copy-Paste AI Helpers
// ---------------------------------------------------------------------------
function extractCodeFromPaste(raw) {
  const match = raw.match(/```(?:javascript|js)?\s*\n([\s\S]*?)```/i);
  if (match) return match[1].trim();
  return raw.trim();
}

async function copyText(text, feedbackLabel) {
  try {
    await navigator.clipboard.writeText(text);
    el.copyFeedback.textContent = feedbackLabel;
    setTimeout(() => {
      el.copyFeedback.textContent = "Includes SDK docs + current script";
    }, 2800);
  } catch {
    // Fallback if clipboard API is restricted
    const ta = document.createElement("textarea");
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    ta.remove();
    el.copyFeedback.textContent = feedbackLabel;
  }
}

el.copyPromptBtn.addEventListener("click", () => {
  const goal = el.aiGoalInput.value.trim() || "Design a new swappable 2-color hat for Plate 4 that fits the 10 mm head peg.";
  const prompt = buildAIPrompt(goal, el.codeEditor.value);
  copyText(prompt, "Copied! Paste into NotebookLM / Gemini.");
});

el.applyPasteBtn.addEventListener("click", () => {
  const raw = el.aiPasteInput.value.trim();
  if (!raw) return;
  const extracted = extractCodeFromPaste(raw);
  el.codeEditor.value = extracted;
  state.activePlate = null;
  runModelCode(true);
});

el.copyRepairBtn.addEventListener("click", () => {
  const prompt = buildRepairPrompt(state.lastError, el.codeEditor.value);
  copyText(prompt, "Copied error fix prompt!");
});

for (const chip of document.querySelectorAll(".suggestion-chip")) {
  chip.addEventListener("click", () => {
    el.aiGoalInput.value = chip.dataset.prompt || "";
    el.aiGoalInput.focus();
  });
}

// ---------------------------------------------------------------------------
// Tabs & Viewport Controls
// ---------------------------------------------------------------------------
const tabs = [
  { btn: document.getElementById("tab-ai"), panel: document.getElementById("panel-ai") },
  { btn: document.getElementById("tab-plates"), panel: document.getElementById("panel-plates") },
  { btn: document.getElementById("tab-code"), panel: document.getElementById("panel-code") },
];

for (const t of tabs) {
  t.btn.addEventListener("click", () => {
    for (const item of tabs) {
      const active = item === t;
      item.btn.classList.toggle("active", active);
      item.btn.setAttribute("aria-selected", String(active));
      item.panel.classList.toggle("active", active);
      item.panel.hidden = !active;
    }
  });
}

el.viewAssembledBtn.addEventListener("click", () => {
  state.exploded = false;
  el.viewAssembledBtn.classList.add("active");
  el.viewAssembledBtn.setAttribute("aria-pressed", "true");
  el.viewExplodedBtn.classList.remove("active");
  el.viewExplodedBtn.setAttribute("aria-pressed", "false");
  renderAssemblyToViewport(false);
});

el.viewExplodedBtn.addEventListener("click", () => {
  state.exploded = true;
  el.viewExplodedBtn.classList.add("active");
  el.viewExplodedBtn.setAttribute("aria-pressed", "true");
  el.viewAssembledBtn.classList.remove("active");
  el.viewAssembledBtn.setAttribute("aria-pressed", "false");
  renderAssemblyToViewport(false);
});

el.toggleBedBtn.addEventListener("click", () => {
  state.showBed = !state.showBed;
  bedGroup.visible = state.showBed;
  el.toggleBedBtn.classList.toggle("active", state.showBed);
  el.toggleBedBtn.setAttribute("aria-pressed", String(state.showBed));
});

el.toggleWireBtn.addEventListener("click", () => {
  state.wireframe = !state.wireframe;
  el.toggleWireBtn.classList.toggle("active", state.wireframe);
  el.toggleWireBtn.setAttribute("aria-pressed", String(state.wireframe));
  modelGroup.traverse((obj) => {
    if (obj.isMesh && obj.material) obj.material.wireframe = state.wireframe;
  });
});

el.resetCameraBtn.addEventListener("click", frameCameraToModel);

el.showAllPlatesBtn.addEventListener("click", () => {
  state.activePlate = null;
  renderPlatesList();
  renderAssemblyToViewport(true);
});

el.rebuildBtn.addEventListener("click", () => runModelCode(false));
el.runCodeBtn.addEventListener("click", () => runModelCode(false));

el.codeEditor.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
    e.preventDefault();
    runModelCode(false);
  }
});

el.downloadBundleBtn.addEventListener("click", async () => {
  if (!state.assembly) return;
  el.downloadBundleBtn.disabled = true;
  setStatus("busy", "Packaging Creality K3 bundle…");
  try {
    const blob = await exportAllBundleZip(state.assembly);
    triggerDownload(blob, `${safeFilename(state.assembly.title)}_CrealityK3_Bundle.zip`);
    setStatus("ok", "Exported K3 Bundle");
  } finally {
    el.downloadBundleBtn.disabled = false;
  }
});

// ---------------------------------------------------------------------------
// Boot WASM & Load Santa Duck
// ---------------------------------------------------------------------------
async function init() {
  for (const preset of Object.values(PRESET_SCRIPTS)) {
    const opt = document.createElement("option");
    opt.value = preset.id;
    opt.textContent = preset.name;
    el.presetSelect.appendChild(opt);
  }

  for (const tpl of Object.values(QUICK_TEMPLATES)) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "template-chip";
    btn.textContent = tpl.label;
    btn.title = tpl.description;
    btn.addEventListener("click", () => {
      el.codeEditor.value = tpl.code;
      state.activePlate = null;
      runModelCode(true);
    });
    el.quickTemplateList.appendChild(btn);
  }

  el.presetSelect.addEventListener("change", () => {
    const preset = PRESET_SCRIPTS[el.presetSelect.value];
    if (!preset) return;
    el.codeEditor.value = preset.code;
    state.activePlate = null;
    runModelCode(true);
  });

  try {
    await geom.initManifold();
    el.presetSelect.value = "santa_duck";
    el.codeEditor.value = PRESET_SCRIPTS.santa_duck.code;
    runModelCode(true);
  } catch (err) {
    setStatus("err", "WASM init failed");
    showError(err?.message || String(err));
  }
}

init();
