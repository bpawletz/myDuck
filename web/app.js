import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

// ---------------------------------------------------------------------------
// Application State
// ---------------------------------------------------------------------------
const state = {
  buildId: null,
  exploded: false,
  wireframe: false,
  showBed: true,
  activePlate: null, // null = full assembly
  plates: [],
  presets: {},
  quickTemplates: {},
  ai: {
    provider: "gemini",
    model: "",
    apiKey: "",
    serverConfigured: false,
  },
};

// ---------------------------------------------------------------------------
// DOM Elements
// ---------------------------------------------------------------------------
const el = {
  canvasWrap: document.getElementById("viewport-canvas-wrap"),
  presetSelect: document.getElementById("preset-select"),
  tolInput: document.getElementById("tol-input"),
  pegInput: document.getElementById("peg-input"),
  rebuildBtn: document.getElementById("rebuild-btn"),
  aiSettingsBtn: document.getElementById("ai-settings-btn"),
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
  aiBanner: document.getElementById("ai-banner"),
  aiStatusLabel: document.getElementById("ai-status-label"),
  aiBannerSetupBtn: document.getElementById("ai-banner-setup-btn"),
  quickTemplateList: document.getElementById("quick-template-list"),
  chatLog: document.getElementById("chat-log"),
  aiForm: document.getElementById("ai-form"),
  aiPromptInput: document.getElementById("ai-prompt-input"),
  aiSendBtn: document.getElementById("ai-send-btn"),
  settingsDialog: document.getElementById("settings-dialog"),
  settingsProvider: document.getElementById("settings-provider"),
  settingsModel: document.getElementById("settings-model"),
  settingsApikey: document.getElementById("settings-apikey"),
};

// ---------------------------------------------------------------------------
// Three.js Scene Setup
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

// Studio 3-point lighting
const hemiLight = new THREE.HemisphereLight(0xffffff, 0x444a58, 1.15);
scene.add(hemiLight);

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

// Creality K3 Build Plate (260 x 260 mm)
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

const bedOutlineGeo = new THREE.EdgesGeometry(new THREE.BoxGeometry(260, 0.4, 260));
const bedOutline = new THREE.LineSegments(
  bedOutlineGeo,
  new THREE.LineBasicMaterial({ color: 0xd97706, transparent: true, opacity: 0.55 })
);
bedOutline.position.y = -0.2;
bedGroup.add(bedOutline);
scene.add(bedGroup);

const modelGroup = new THREE.Group();
scene.add(modelGroup);

const gltfLoader = new GLTFLoader();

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

function applyWireframe() {
  modelGroup.traverse((obj) => {
    if (obj.isMesh && obj.material) {
      obj.material.wireframe = state.wireframe;
    }
  });
}

// ---------------------------------------------------------------------------
// UI Helpers
// ---------------------------------------------------------------------------
function setStatus(mode, text, metrics = "") {
  el.statusDot.className = `status-dot ${mode}`;
  el.statusText.textContent = text;
  if (metrics !== undefined) {
    el.buildMetrics.textContent = metrics;
  }
}

function appendChat(role, text) {
  const div = document.createElement("div");
  div.className = `chat-msg ${role}`;
  div.textContent = text;
  el.chatLog.appendChild(div);
  el.chatLog.scrollTop = el.chatLog.scrollHeight;
}

function updateAIBanner() {
  const active = Boolean(state.ai.apiKey || state.ai.serverConfigured || state.ai.provider === "ollama");
  const modelText = state.ai.model ? ` (${state.ai.model})` : "";
  if (active) {
    el.aiStatusLabel.textContent = `AI Ready · ${state.ai.provider.toUpperCase()}${modelText}`;
  } else {
    el.aiStatusLabel.textContent = `AI key not set (${state.ai.provider.toUpperCase()})`;
  }
}

// ---------------------------------------------------------------------------
// Core Build & 3D Preview Flow
// ---------------------------------------------------------------------------
async function loadPreviewGLB(autoFrame = false) {
  if (!state.buildId) return;
  const params = new URLSearchParams({ exploded: String(state.exploded) });
  if (state.activePlate) {
    params.set("plate", state.activePlate);
  }
  const url = `/api/builds/${state.buildId}/preview.glb?${params.toString()}`;

  setStatus("busy", "Loading 3D mesh…");
  try {
    const gltf = await gltfLoader.loadAsync(url);
    modelGroup.clear();
    gltf.scene.traverse((obj) => {
      if (obj.isMesh) {
        obj.castShadow = true;
        obj.receiveShadow = true;
      }
    });
    modelGroup.add(gltf.scene);
    applyWireframe();
    if (autoFrame) frameCameraToModel();

    if (state.activePlate) {
      el.plateFocusBanner.hidden = false;
      el.plateFocusLabel.textContent = `Solo Plate: ${state.activePlate}`;
    } else {
      el.plateFocusBanner.hidden = true;
    }
    setStatus("ok", state.activePlate ? `Viewing ${state.activePlate}` : "Watertight & Ready");
  } catch (err) {
    setStatus("err", `Preview failed: ${err.message}`);
  }
}

function renderPlatesList() {
  el.plateCountBadge.textContent = String(state.plates.length);
  el.platesList.innerHTML = "";

  for (const plate of state.plates) {
    const card = document.createElement("div");
    card.className = `plate-card${state.activePlate === plate.plate ? " active" : ""}`;

    const badgeClass = plate.k3_compatible ? "ok" : "warn";
    const badgeText = plate.k3_compatible
      ? `${plate.color_count}/4 Colors · K3 OK`
      : `${plate.color_count}/4 Colors · Split Needed`;

    const swatchesHtml = plate.colors
      .map((c) => {
        const hex = plate.color_hexes[c] || "#888";
        return `<span class="swatch-pill"><span class="swatch-dot" style="background:${hex}"></span>${c}</span>`;
      })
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
        <a class="btn tiny primary" href="/api/builds/${state.buildId}/export/3mf/${encodeURIComponent(plate.plate)}" download>3MF</a>
        <a class="btn tiny secondary" href="/api/builds/${state.buildId}/export/stl/${encodeURIComponent(plate.plate)}" download>STL Zip</a>
      </div>
    `;

    card.querySelector(".solo-btn").addEventListener("click", () => {
      state.activePlate = state.activePlate === plate.plate ? null : plate.plate;
      renderPlatesList();
      loadPreviewGLB(true);
    });

    el.platesList.appendChild(card);
  }
}

async function applyBuildResponse(data, autoFrame = false) {
  state.buildId = data.build_id;
  state.plates = data.plates || [];
  if (state.activePlate && !state.plates.some((p) => p.plate === state.activePlate)) {
    state.activePlate = null;
  }
  el.modelTitle.textContent = data.title || "3D Model";
  el.modelDesc.textContent = data.description || "Creality K3 modular print plates";

  const totalParts = state.plates.reduce((acc, p) => acc + p.part_count, 0);
  const k3AllOk = state.plates.every((p) => p.k3_compatible);
  setStatus(
    k3AllOk ? "ok" : "err",
    k3AllOk ? "Built watertight" : "Plate color warning",
    `${data.build_ms} ms · ${state.plates.length} plates · ${totalParts} parts`
  );
  renderPlatesList();
  await loadPreviewGLB(autoFrame);
}

async function runBuild(autoFrame = false) {
  setStatus("busy", "Building geometry…");
  el.rebuildBtn.disabled = true;
  el.runCodeBtn.disabled = true;
  try {
    const resp = await fetch("/api/build", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        code: el.codeEditor.value,
        tol: parseFloat(el.tolInput.value) || 0.2,
        peg_radius: parseFloat(el.pegInput.value) || 5.0,
      }),
    });
    const data = await resp.json();
    if (!resp.ok) {
      throw new Error(data.detail || "Build failed");
    }
    await applyBuildResponse(data, autoFrame);
  } catch (err) {
    setStatus("err", "Build error", "");
    appendChat("error", err.message);
  } finally {
    el.rebuildBtn.disabled = false;
    el.runCodeBtn.disabled = false;
  }
}

// ---------------------------------------------------------------------------
// AI Modeling Assistant
// ---------------------------------------------------------------------------
el.aiForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const prompt = el.aiPromptInput.value.trim();
  if (!prompt) return;

  appendChat("user", prompt);
  el.aiPromptInput.value = "";
  el.aiSendBtn.disabled = true;
  setStatus("busy", "AI modeling 3D geometry…");

  try {
    const resp = await fetch("/api/ai/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        prompt,
        current_code: el.codeEditor.value,
        tol: parseFloat(el.tolInput.value) || 0.2,
        peg_radius: parseFloat(el.pegInput.value) || 5.0,
        provider: state.ai.provider || undefined,
        api_key: state.ai.apiKey || undefined,
        model: state.ai.model || undefined,
      }),
    });
    const data = await resp.json();
    if (!resp.ok) {
      throw new Error(data.detail || "AI generation failed");
    }

    el.codeEditor.value = data.code;
    const repairNote = data.repaired ? " (auto-repaired geometry)" : "";
    appendChat("assistant", `${data.summary}${repairNote}`);
    await applyBuildResponse(data, true);
  } catch (err) {
    setStatus("err", "AI error");
    appendChat("error", err.message);
  } finally {
    el.aiSendBtn.disabled = false;
  }
});

// Suggestion chips
for (const chip of document.querySelectorAll(".suggestion-chip")) {
  chip.addEventListener("click", () => {
    el.aiPromptInput.value = chip.dataset.prompt || "";
    el.aiPromptInput.focus();
  });
}

// ---------------------------------------------------------------------------
// Tabs, Viewport Controls, and Native Settings Dialog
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
  loadPreviewGLB(false);
});

el.viewExplodedBtn.addEventListener("click", () => {
  state.exploded = true;
  el.viewExplodedBtn.classList.add("active");
  el.viewExplodedBtn.setAttribute("aria-pressed", "true");
  el.viewAssembledBtn.classList.remove("active");
  el.viewAssembledBtn.setAttribute("aria-pressed", "false");
  loadPreviewGLB(false);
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
  applyWireframe();
});

el.resetCameraBtn.addEventListener("click", frameCameraToModel);

el.showAllPlatesBtn.addEventListener("click", () => {
  state.activePlate = null;
  renderPlatesList();
  loadPreviewGLB(true);
});

el.rebuildBtn.addEventListener("click", () => runBuild(false));
el.runCodeBtn.addEventListener("click", () => runBuild(false));

el.codeEditor.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
    e.preventDefault();
    runBuild(false);
  }
});

el.downloadBundleBtn.addEventListener("click", () => {
  if (!state.buildId) return;
  window.location.href = `/api/builds/${state.buildId}/export/bundle.zip?include_3mf=true&include_stl=true`;
});

// Native <dialog> open / close + closedby="any" Safari fallback
function openSettings() {
  el.settingsProvider.value = state.ai.provider;
  el.settingsModel.value = state.ai.model;
  el.settingsApikey.value = state.ai.apiKey;
  el.settingsDialog.showModal();
}

el.aiSettingsBtn.addEventListener("click", openSettings);
el.aiBannerSetupBtn.addEventListener("click", openSettings);

el.settingsDialog.addEventListener("close", () => {
  if (el.settingsDialog.returnValue === "save") {
    state.ai.provider = el.settingsProvider.value;
    state.ai.model = el.settingsModel.value.trim();
    state.ai.apiKey = el.settingsApikey.value.trim();
    updateAIBanner();
  }
  el.settingsDialog.returnValue = "";
});

if (!("closedBy" in HTMLDialogElement.prototype)) {
  const outside = (e, dialog) => {
    const r = dialog.getBoundingClientRect();
    return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
  };
  let pressedOutside = false;
  el.settingsDialog.addEventListener("pointerdown", (e) => {
    pressedOutside = outside(e, el.settingsDialog);
  });
  el.settingsDialog.addEventListener("pointerup", (e) => {
    if (pressedOutside && outside(e, el.settingsDialog)) el.settingsDialog.close();
  });
}

// ---------------------------------------------------------------------------
// Initial Boot
// ---------------------------------------------------------------------------
async function init() {
  try {
    const [cfgResp, presetsResp] = await Promise.all([
      fetch("/api/config"),
      fetch("/api/presets"),
    ]);
    const cfg = await cfgResp.json();
    const presetsData = await presetsResp.json();

    state.ai.provider = cfg.ai.provider;
    state.ai.model = cfg.ai.model || "";
    state.ai.serverConfigured = Boolean(cfg.ai.configured);
    updateAIBanner();

    el.presetSelect.innerHTML = "";
    for (const preset of presetsData.presets) {
      state.presets[preset.id] = preset;
      const opt = document.createElement("option");
      opt.value = preset.id;
      opt.textContent = preset.name;
      el.presetSelect.appendChild(opt);
    }

    el.quickTemplateList.innerHTML = "";
    for (const [key, tpl] of Object.entries(presetsData.quick_templates || {})) {
      state.quickTemplates[key] = tpl;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "template-chip";
      btn.textContent = tpl.label;
      btn.title = tpl.description;
      btn.addEventListener("click", () => {
        el.codeEditor.value = tpl.code;
        state.activePlate = null;
        appendChat("assistant", `Loaded swappable demo: ${tpl.label} — ${tpl.description}`);
        runBuild(true);
      });
      el.quickTemplateList.appendChild(btn);
    }

    el.presetSelect.addEventListener("change", () => {
      const preset = state.presets[el.presetSelect.value];
      if (!preset) return;
      el.codeEditor.value = preset.code;
      state.activePlate = null;
      runBuild(true);
    });

    const firstPreset = presetsData.presets[0];
    if (firstPreset) {
      el.presetSelect.value = firstPreset.id;
      el.codeEditor.value = firstPreset.code;
      await runBuild(true);
    }
  } catch (err) {
    setStatus("err", `Init failed: ${err.message}`);
  }
}

init();
