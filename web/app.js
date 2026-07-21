const ui = {
  schema: [],
  values: {},
  defaults: {},
  history: [],
  future: [],
  view: "processed",
  stateTimer: null,
  previewTimer: null,
  previewPending: false,
  previewStartedAt: 0,
  applyingHistory: false,
  frozen: false,
  frameSequence: -1,
  lastPreviewSequence: -2,
  guideStep: 2,
};

const MODE_PRESETS = {
  original: { "grayscale.enabled": false, "mean.enabled": false, "gaussian.enabled": false, "median.enabled": false, "binary.enabled": false, "edge.enabled": false },
  binary: { "grayscale.enabled": true, "mean.enabled": false, "gaussian.enabled": false, "median.enabled": false, "binary.enabled": true, "edge.enabled": false },
  canny: { "grayscale.enabled": true, "binary.enabled": false, "edge.enabled": true, "edge.type": "canny" },
};

const PERFORMANCE_PRESETS = {
  quality: {
    values: { "resize.enabled": false, "gaussian.enabled": true, "preview.quality": 75, "preview.every_n_frames": 2 },
    note: "精度：直接处理 320×240 + 高斯滤波；画面更稳，但处理速度最低。",
  },
  balanced: {
    values: { "resize.enabled": false, "gaussian.enabled": false, "preview.quality": 65, "preview.every_n_frames": 2 },
    note: "平衡：直接处理 320×240，关闭高斯；边缘可能更敏感。",
  },
  fast: {
    values: { "resize.enabled": false, "gaussian.enabled": false, "preview.quality": 50, "preview.every_n_frames": 4 },
    note: "极速预览：算法仍是 320×240，只降低 JPEG 质量和刷新频率，不降低识别分辨率。",
  },
};

const METRIC_LABELS = {
  roi: "处理区域",
  resize: "尺寸转换",
  grayscale: "转灰度",
  copy: "图像复制",
  mean: "均值滤波",
  gaussian: "高斯滤波",
  median: "中值滤波",
  binary: "二值化",
  edge: "边缘检测",
  jpeg: "预览编码",
};

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  let body;
  const contentType = response.headers.get("content-type") || "";
  body = contentType.includes("json") ? await response.json() : await response.text();
  if (!response.ok) throw new Error(body.error || `${response.status} ${response.statusText}`);
  return body;
}

function log(message, error = false) {
  const box = $("#event-log");
  box.classList.toggle("error", error);
  $("#log-message").textContent = message;
  $("#log-time").textContent = new Date().toLocaleTimeString("zh-CN", { hour12: false });
}

function setConnection(mode, label) {
  $("#connection").textContent = label;
  $("#connection-dot").className = `status-dot ${mode}`;
}

function groupSchema(parameters) {
  return parameters.reduce((groups, parameter) => {
    (groups[parameter.group] ||= []).push(parameter);
    return groups;
  }, {});
}

function renderParameters() {
  const container = $("#parameter-groups");
  container.replaceChildren();
  const template = $("#group-template");
  for (const [groupName, parameters] of Object.entries(groupSchema(ui.schema))) {
    const fragment = template.content.cloneNode(true);
    const section = $(".parameter-group", fragment);
    section.dataset.group = groupName.toLowerCase();
    $(".group-name", fragment).textContent = groupName;
    $(".group-count", fragment).textContent = `${parameters.length} PARAM`;
    const controls = $(".group-controls", fragment);
    parameters.forEach((definition) => controls.append(buildControl(definition)));
    container.append(fragment);
  }
  $$(".group-heading").forEach((button) => button.addEventListener("click", () => {
    const expanded = button.getAttribute("aria-expanded") === "true";
    button.setAttribute("aria-expanded", String(!expanded));
  }));
  refreshVisibility();
}

function buildControl(definition) {
  const wrapper = document.createElement("div");
  wrapper.className = "parameter-control";
  wrapper.dataset.key = definition.key;
  wrapper.dataset.search = `${definition.key} ${definition.label} ${definition.description || ""}`.toLowerCase();
  if (definition.visible_when) wrapper.dataset.visibleWhen = JSON.stringify(definition.visible_when);

  if (definition.type === "bool") {
    wrapper.innerHTML = `<div class="switch-row"><label for="${idFor(definition.key)}">${definition.label}</label>
      <label class="switch"><input id="${idFor(definition.key)}" type="checkbox"><span></span></label></div>`;
    const input = $("input", wrapper);
    input.checked = Boolean(ui.values[definition.key]);
    input.addEventListener("change", () => changeValue(definition, input.checked));
  } else {
    wrapper.append(buildLabel(definition));
    const inputArea = document.createElement("div");
    inputArea.append(buildInput(definition));
    wrapper.append(inputArea);
  }
  if (definition.description) {
    const description = document.createElement("p");
    description.className = "control-description";
    description.textContent = definition.description;
    const label = $(".control-label", wrapper);
    wrapper.insertBefore(description, label ? label.nextSibling : wrapper.firstChild.nextSibling);
  }
  return wrapper;
}

function buildLabel(definition) {
  const row = document.createElement("div");
  row.className = "control-label";
  const label = document.createElement("label");
  label.htmlFor = idFor(definition.key);
  label.textContent = definition.label;
  row.append(label);
  if (definition.requires_restart) {
    const restart = document.createElement("span");
    restart.className = "restart";
    restart.textContent = "RESTART";
    row.append(restart);
  }
  return row;
}

function buildInput(definition) {
  const value = ui.values[definition.key];
  if (definition.type === "select") {
    const shell = document.createElement("div");
    shell.className = "select-control";
    const select = document.createElement("select");
    select.id = idFor(definition.key);
    definition.options.forEach(({ value: optionValue, label }) => {
      const option = new Option(label, optionValue, false, optionValue === value);
      select.add(option);
    });
    select.addEventListener("change", () => changeValue(definition, select.value));
    shell.append(select);
    return shell;
  }
  if (definition.type === "int_range") return buildRangePair(definition, value);
  if (definition.type === "roi") return buildRoi(definition, value);
  return buildNumeric(definition, value);
}

function buildNumeric(definition, value) {
  const shell = document.createElement("div");
  shell.className = "numeric-control";
  const slider = document.createElement("input");
  slider.type = "range";
  slider.min = definition.min;
  slider.max = definition.max;
  slider.step = definition.step;
  slider.value = value;
  slider.id = idFor(definition.key);
  const number = document.createElement("input");
  number.type = "number";
  number.min = definition.min;
  number.max = definition.max;
  number.step = definition.step;
  number.value = value;
  const sync = (source, target, commit) => {
    target.value = source.value;
    setRangeFill(slider);
    if (commit) changeValue(definition, parseNumeric(definition, source.value));
  };
  slider.addEventListener("input", () => sync(slider, number, false));
  slider.addEventListener("change", () => sync(slider, number, true));
  number.addEventListener("change", () => sync(number, slider, true));
  shell.append(slider, number);
  requestAnimationFrame(() => setRangeFill(slider));
  return shell;
}

function buildRangePair(definition, value) {
  const shell = document.createElement("div");
  shell.className = "range-pair";
  ["MIN", "MAX"].forEach((label, index) => {
    const field = document.createElement("label");
    field.textContent = label;
    const input = document.createElement("input");
    input.type = "number";
    input.min = definition.min;
    input.max = definition.max;
    input.step = definition.step;
    input.value = value[index];
    if (index === 0) input.id = idFor(definition.key);
    input.addEventListener("change", () => {
      const fields = $$("input", shell);
      changeValue(definition, fields.map((item) => Number.parseInt(item.value, 10)));
    });
    field.append(input);
    shell.append(field);
  });
  return shell;
}

function buildRoi(definition, value) {
  const shell = document.createElement("div");
  shell.className = "roi-fields";
  ["X", "Y", "W", "H"].forEach((label, index) => {
    const field = document.createElement("label");
    field.textContent = label;
    const input = document.createElement("input");
    input.type = "number";
    input.min = 0;
    input.step = 1;
    input.value = value[index];
    if (index === 0) input.id = idFor(definition.key);
    input.addEventListener("change", () => {
      const fields = $$("input", shell);
      changeValue(definition, fields.map((item) => Number.parseInt(item.value, 10)));
    });
    field.append(input);
    shell.append(field);
  });
  return shell;
}

function parseNumeric(definition, value) {
  return definition.type === "int" ? Number.parseInt(value, 10) : Number.parseFloat(value);
}

function idFor(key) { return `parameter-${key.replaceAll(".", "-")}`; }

function setRangeFill(input) {
  const min = Number(input.min);
  const max = Number(input.max);
  const fill = ((Number(input.value) - min) / (max - min)) * 100;
  input.style.setProperty("--fill", `${fill}%`);
}

async function changeValue(definition, value) {
  const previous = structuredClone(ui.values);
  try {
    const result = await api("/api/parameters", {
      method: "PATCH",
      body: JSON.stringify({ values: { [definition.key]: value } }),
    });
    if (!ui.applyingHistory) {
      ui.history.push(previous);
      if (ui.history.length > 50) ui.history.shift();
      ui.future = [];
    }
    ui.values = result.values;
    updateHistoryButtons();
    refreshVisibility();
    if (definition.key.endsWith("gray_range") || definition.key.endsWith("canny_range")) {
      ui.guideStep = Math.max(ui.guideStep, 4);
      renderGuide();
    }
    log(`${definition.label} → ${formatValue(value)}`);
  } catch (error) {
    log(error.message, true);
    renderParameters();
  }
}

async function applyValues(values, message) {
  const previous = structuredClone(ui.values);
  try {
    const result = await api("/api/parameters", {
      method: "PATCH",
      body: JSON.stringify({ values }),
    });
    ui.history.push(previous);
    if (ui.history.length > 50) ui.history.shift();
    ui.future = [];
    ui.values = result.values;
    renderParameters();
    updateHistoryButtons();
    log(message);
  } catch (error) {
    log(error.message, true);
  }
}

function formatValue(value) { return Array.isArray(value) ? value.join(" · ") : String(value); }

function refreshVisibility() {
  $$(".parameter-control").forEach((control) => {
    if (!control.dataset.visibleWhen) return;
    const conditions = JSON.parse(control.dataset.visibleWhen);
    control.hidden = !Object.entries(conditions).every(([key, expected]) => ui.values[key] === expected);
  });
}

function filterParameters() {
  const needle = $("#parameter-search").value.trim().toLowerCase();
  $$(".parameter-group").forEach((group) => {
    let visible = 0;
    $$(".parameter-control", group).forEach((control) => {
      const match = !needle || control.dataset.search.includes(needle);
      control.style.display = match ? "" : "none";
      if (match) visible += 1;
    });
    group.hidden = visible === 0;
    if (needle && visible) $(".group-heading", group).setAttribute("aria-expanded", "true");
  });
}

async function applySnapshot(snapshot, destination) {
  const current = structuredClone(ui.values);
  ui.applyingHistory = true;
  try {
    const result = await api("/api/parameters", { method: "PATCH", body: JSON.stringify({ values: snapshot }) });
    ui.values = result.values;
    destination.push(current);
    renderParameters();
    updateHistoryButtons();
    log("已恢复上一组运行时参数");
  } catch (error) {
    log(error.message, true);
  } finally {
    ui.applyingHistory = false;
  }
}

function updateHistoryButtons() {
  $("#undo-button").disabled = ui.history.length === 0;
  $("#redo-button").disabled = ui.future.length === 0;
}

async function updateState() {
  try {
    const state = await api("/api/state");
    renderState(state);
  } catch (error) {
    setConnection("offline", "OFFLINE");
    log(`设备连接失败：${error.message}`, true);
  }
}

function renderState(state) {
  setConnection("online", "ONLINE");
  $("#camera-fps").textContent = state.camera_fps.toFixed(1);
  $("#pipeline-fps").textContent = state.fps.toFixed(1);
  $("#resolution").textContent = state.resolution;
  $("#profile-name").textContent = state.profile;
  $("#frame-sequence").textContent = `FRAME ${String(state.frame_sequence).padStart(6, "0")}`;
  const sequenceChanged = state.frame_sequence !== ui.frameSequence;
  ui.frameSequence = state.frame_sequence;
  ui.frozen = Boolean(state.frozen);
  $("#freeze-button").classList.toggle("active", ui.frozen);
  $("#freeze-button").setAttribute("aria-pressed", String(ui.frozen));
  $("#freeze-label").textContent = ui.frozen ? "恢复实时" : "定格画面";
  $("#frozen-badge").classList.toggle("visible", ui.frozen);
  if (ui.frozen) ui.guideStep = Math.max(ui.guideStep, 3);
  else if (ui.guideStep < 6) ui.guideStep = 2;
  renderGuide();
  $$(".icon-button").forEach((button) => button.classList.remove("active"));
  $(`#${state.running ? "start" : "pause"}-button`).classList.add("active");
  renderMetrics(state.metrics);
  if (sequenceChanged) refreshPreviews();
  if (state.last_error) log(state.last_error, true);
  else if (Object.keys(state.stage_errors).length) log(Object.values(state.stage_errors)[0], true);
}

function renderGuide() {
  $$("#guide-steps li").forEach((item) => {
    const step = Number(item.dataset.step);
    item.classList.toggle("active", step === ui.guideStep);
    item.classList.toggle("done", step < ui.guideStep);
  });
}

function renderMetrics(metrics = {}) {
  const rail = $("#metrics");
  rail.replaceChildren();
  const entries = Object.entries(metrics).filter(([name]) => name !== "total");
  const peak = Math.max(...entries.map(([, value]) => value), 1);
  entries.forEach(([name, value]) => {
    const item = document.createElement("div");
    item.className = `metric${value > 4 ? " hot" : ""}`;
    item.style.setProperty("--load", `${Math.max(4, value / peak * 100)}%`);
    item.title = `${METRIC_LABELS[name] || name}：${Number(value).toFixed(2)} 毫秒`;
    item.innerHTML = `<span>${METRIC_LABELS[name] || name}</span><strong>${Number(value).toFixed(2)} <small>ms</small></strong>`;
    rail.append(item);
  });
  $("#total-time").textContent = metrics.total == null ? "—" : Number(metrics.total).toFixed(1);
}

function refreshPreviews(force = false) {
  if (!force && ui.lastPreviewSequence === ui.frameSequence) return;
  if (ui.previewPending && Date.now() - ui.previewStartedAt < 1500) return;
  ui.previewPending = true;
  ui.previewStartedAt = Date.now();
  const stamp = Date.now();
  const processed = $("#processed-preview");
  const original = $("#original-preview");
  ui.lastPreviewSequence = ui.frameSequence;
  processed.src = `/api/frame?view=${ui.view}&t=${stamp}`;
  original.src = `/api/frame?view=original&t=${stamp}`;
  Promise.allSettled([processed.decode(), original.decode()]).then(() => {
    ui.previewPending = false;
  });
}

async function setControl(action) {
  const freezeButton = $("#freeze-button");
  const isFreezeAction = action === "freeze" || action === "unfreeze";
  if (isFreezeAction) {
    freezeButton.disabled = true;
    freezeButton.classList.add("pending");
    $("#freeze-label").textContent = action === "freeze" ? "正在定格…" : "正在恢复…";
    log(action === "freeze" ? "正在保存当前真实画面…" : "正在恢复实时画面…");
  }
  try {
    const state = await api("/api/control", { method: "POST", body: JSON.stringify({ action }) });
    renderState(state);
    log({ start: "流水线继续运行", pause: "流水线已暂停", step: "已请求处理单帧", freeze: "画面已定格：现在调阈值不会换画面", unfreeze: "已恢复实时画面" }[action]);
  } catch (error) {
    log(`操作失败：${error.message}`, true);
  } finally {
    if (isFreezeAction) {
      freezeButton.disabled = false;
      freezeButton.classList.remove("pending");
      $("#freeze-label").textContent = ui.frozen ? "恢复实时" : "定格画面";
    }
  }
}

async function resetParameters() {
  if (!confirm("恢复所有运行时参数为默认值？")) return;
  try {
    ui.history.push(structuredClone(ui.values));
    const result = await api("/api/reset", { method: "POST", body: "{}" });
    ui.values = result.values;
    ui.future = [];
    renderParameters();
    updateHistoryButtons();
    log("已恢复默认参数");
  } catch (error) { log(error.message, true); }
}

function bindEvents() {
  $("#freeze-button").addEventListener("click", () => setControl(ui.frozen ? "unfreeze" : "freeze"));
  $("#start-button").addEventListener("click", () => setControl("start"));
  $("#pause-button").addEventListener("click", () => setControl("pause"));
  $("#step-button").addEventListener("click", () => setControl("step"));
  $("#reset-button").addEventListener("click", resetParameters);
  $("#parameter-search").addEventListener("input", filterParameters);
  $("#undo-button").addEventListener("click", () => {
    const snapshot = ui.history.pop();
    if (snapshot) applySnapshot(snapshot, ui.future);
  });
  $("#redo-button").addEventListener("click", () => {
    const snapshot = ui.future.pop();
    if (snapshot) applySnapshot(snapshot, ui.history);
  });
  $$(".view-tab").forEach((button) => button.addEventListener("click", () => {
    ui.view = button.dataset.view;
    $$(".view-tab").forEach((tab) => {
      const active = tab === button;
      tab.classList.toggle("active", active);
      tab.setAttribute("aria-selected", String(active));
    });
    refreshPreviews(true);
  }));
  $$('[data-mode]').forEach((button) => button.addEventListener("click", async () => {
    const mode = button.dataset.mode;
    ui.guideStep = mode === "original" ? 2 : 4;
    renderGuide();
    await applyValues(MODE_PRESETS[mode], { original: "已切换原图对照", binary: "已切换二值阈值调节", canny: "已切换 Canny 阈值调节" }[mode]);
  }));
  $$('[data-performance]').forEach((button) => button.addEventListener("click", async () => {
    const preset = PERFORMANCE_PRESETS[button.dataset.performance];
    $("#performance-note").textContent = preset.note;
    $$("[data-performance]").forEach((item) => item.classList.toggle("selected", item === button));
    await applyValues(preset.values, `已应用${button.textContent.trim()}性能档`);
  }));
  $$("#guide-steps li").forEach((item) => item.addEventListener("click", () => {
    if (item.dataset.step === "2" && !ui.frozen) setControl("freeze");
    if (item.dataset.step === "6") document.querySelector(".export-actions").scrollIntoView({ behavior: "smooth", block: "center" });
  }));
  $("#processed-preview").addEventListener("load", () => $("#preview-loading").classList.add("hidden"));
}

async function boot() {
  bindEvents();
  try {
    const result = await api("/api/schema");
    ui.schema = result.parameters;
    ui.values = Object.fromEntries(ui.schema.map((item) => [item.key, item.current_value]));
    ui.defaults = Object.fromEntries(ui.schema.map((item) => [item.key, item.default]));
    renderParameters();
    updateHistoryButtons();
    log(`参数 schema 已加载 · ${ui.schema.length} 项`);
    await updateState();
    ui.stateTimer = setInterval(updateState, 700);
  } catch (error) {
    setConnection("offline", "OFFLINE");
    log(`初始化失败：${error.message}`, true);
  }
}

boot();
