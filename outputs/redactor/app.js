const $ = (id) => document.getElementById(id);
const picker = $("file");
const page = $("page");
const image = $("image");
const video = $("video");
const layer = $("maskLayer");
const state = {
  token: "", sizes: [], page: 0, findings: [], selected: null,
  drawing: false, drag: null, scanning: false, exporting: false, loading: false,
  kind: "pdf", duration: 0, videoUrl: "", frameTime: null,
  review: [], editing: null, history: [], reading: false, pickingWord: false,
};
const formats = { pdf: "PDF", photo: "PNG", video: "MP4" };
const profileOptions = [...$("profileDialog").querySelectorAll('.profile-options input[type="checkbox"]')];
const allCategories = profileOptions.map((input) => input.value);
const objectCategories = new Set([...$("objectCategories").querySelectorAll("input")].map((input) => input.value));
const profileStorageKey = "redactor:contractor-categories";
let profile = new Set(allCategories);
try {
  const saved = JSON.parse(localStorage.getItem(profileStorageKey));
  if (Array.isArray(saved) && saved.every((kind) => allCategories.includes(kind))) profile = new Set(saved);
} catch {
  // The current tab still works if browser storage is disabled.
}

function fileCategories() {
  return allCategories.filter((kind) => state.kind === "photo"
    || objectCategories.has(kind) === (state.kind === "video"));
}

function inProfile(item) {
  return !item.kind || profile.has(item.kind);
}

let useRizzo = false;

async function refreshRizzoStatus() {
  const note = $("rizzoStatus");
  if (!note) return;
  try {
    const response = await fetch("/api/detectors/rizzo");
    if (!response.ok) throw new Error();
    const info = await response.json();
    if (info.loaded) {
      note.textContent = "Rizzo-PII: загружен в изолированном процессе · все кандидаты поступают в REVIEW.";
    } else if (info.available) {
      note.textContent = "Rizzo-PII: отключён по умолчанию · локальные веса доступны (загружаются только при включении).";
    } else if (info.weightsPresent && !info.runtimeAvailable) {
      note.textContent = "Rizzo-PII: отключён по умолчанию · не найдено окружение onnxruntime/tokenizers.";
    } else {
      note.textContent = "Rizzo-PII: отключён по умолчанию · локальные веса не подключены (требуется REDACTOR_RIZZO_DIR).";
    }
  } catch {
    note.textContent = "Rizzo-PII: статус дополнительного детектора недоступен.";
  }
}

async function refreshModelStatus() {
  const label = $("modelStatus");
  void refreshRizzoStatus();
  try {
    const response = await fetch("/api/model");
    if (!response.ok) throw new Error();
    const { available, rulesOnly } = await response.json();
    $("scanEngine").disabled = Boolean(rulesOnly);
    if (rulesOnly) {
      $("scanEngine").value = "local";
      label.dataset.state = "ready";
      label.textContent = "Правила и модули";
      return;
    }
    label.dataset.state = available ? "ready" : "unavailable";
    label.textContent = available ? "Локальная LLM доступна" : "Локальная LLM недоступна";
  } catch {
    label.dataset.state = "unavailable";
    label.textContent = "Статус локальной LLM неизвестен";
  }
}

let workspaceEpoch = 0;
const activeControllers = new Set();

function trackAbortable() {
  const controller = new AbortController();
  activeControllers.add(controller);
  return controller;
}

function abortInFlightRequests() {
  for (const controller of activeControllers) {
    try { controller.abort(); } catch {}
  }
  activeControllers.clear();
}

function currentWorkspaceId() {
  return (typeof hubActiveWorkspace === "string" && hubActiveWorkspace.trim()) ? hubActiveWorkspace.trim().toLowerCase() : "default";
}

function workspaceHeaders(extra = {}) {
  return { "X-Redactor": "local", "X-Salmon-Workspace": currentWorkspaceId(), ...extra };
}

async function post(path, body = {}, opts = {}) {
  const controller = opts.signal ? null : trackAbortable();
  try {
    const response = await fetch(path, {
      method: "POST",
      headers: workspaceHeaders(opts.headers || {}),
      body: body instanceof File ? body : JSON.stringify(body),
      signal: opts.signal || controller.signal,
    });
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}));
      const message = payload.error || "";
      throw new Error(message || "Не удалось связаться с локальным приложением.");
    }
    return response;
  } finally {
    if (controller) activeControllers.delete(controller);
  }
}

function alertMessage(text = "") {
  $("alert").textContent = text;
  $("alert").hidden = !text;
}

function maskElement(box, variant = "", polygon) {
  const [x0, y0, x1, y1] = box;
  const element = document.createElement("span");
  element.className = "mask " + variant;
  element.style.left = `${x0 * 100}%`;
  element.style.top = `${y0 * 100}%`;
  element.style.width = `${(x1 - x0) * 100}%`;
  element.style.height = `${(y1 - y0) * 100}%`;
  if (polygon) {
    const points = polygon.map(([x, y]) => `${(x - x0) / (x1 - x0) * 100}% ${(y - y0) / (y1 - y0) * 100}%`);
    element.style.clipPath = `polygon(${points.join(", ")})`;
  }
  return element;
}

function videoBox(item, moment) {
  if (!item.keys || moment < item.start || moment > item.end) return null;
  const right = item.keys.findIndex(([time]) => time > moment);
  if (right === -1) return item.keys.at(-1)[1];
  if (right === 0) return item.keys[0][1];
  const [a, left] = item.keys[right - 1];
  const [b, next] = item.keys[right];
  const ratio = (moment - a) / (b - a);
  return left.map((value, index) => value + (next[index] - value) * ratio);
}

function paintMasks(moment = state.frameTime ?? video.currentTime) {
  const visible = [];
  for (const item of state.findings) {
    if (!inProfile(item) || item.page !== state.page || (!item.active && item !== state.selected)) continue;
    const box = state.kind === "video" ? videoBox(item, moment) : item.box;
    if (box) {
      if (item === state.editing || !item.active) {
        visible.push(maskElement(box, "outline"));
        continue;
      }
      const effect = state.kind !== "pdf" && item.effect === "blur" ? "blur" : "";
      const highlight = item === state.selected ? "highlight" : "";
      visible.push(maskElement(box, `${effect} ${highlight}`, item.polygon));
    }
  }
  layer.replaceChildren(...visible);
  if (state.drag) layer.append(maskElement(state.drag.box, "draft"));
}

function renderMasks() {
  paintMasks();
  const selected = state.findings.filter((item) => item.active && inProfile(item)).length;
  $("count").textContent = `${selected} выбрано`;
  $("download").disabled = state.scanning || state.exporting || state.loading || state.reading;
  $("openProfile").disabled = state.scanning || state.exporting || state.loading || state.reading;
  $("editMask").disabled = !state.selected || state.selected.page !== state.page || !!state.editing;
  $("undo").disabled = state.reading || !state.history.length;
  $("readFields").disabled = $("readLine").disabled = $("readPage").disabled = $("readWord").disabled =
    state.reading || state.loading || state.exporting || state.scanning;
  $("manualCategory").disabled = !state.selected || !!state.selected.source || state.reading || state.scanning;
  $("manualCategory").value = state.selected?.layoutKind || "identifier";
  $("reviewLayout").hidden = state.kind !== "pdf" || (!layoutFindings().length && !newLayoutMasks().length);
  $("reviewLayout").disabled = state.scanning || state.reading || state.loading || state.exporting ||
    !!state.review[state.page]?.layoutReviewed;
  $("pdfTeach").hidden = state.kind !== "pdf";
  $("teachLayout").disabled = state.scanning || state.reading || state.loading || state.exporting;
  $("learnTools").hidden = state.kind === "video";
  $("rejectModule").hidden = state.kind === "video" || !state.selected?.learnedMode ||
    state.selected.page !== state.page || !!state.selected.active;
  $("rejectModule").disabled = state.reading || state.scanning || state.loading || state.exporting;
  $("learnMask").disabled = $("editMask").disabled || !state.selected?.active ||
    state.scanning || state.reading || state.loading || state.exporting;
  $("inkTools").hidden = state.kind === "video";
  $("reviewFields").hidden = !state.findings.some(item => item.formField && item.page === state.page && inProfile(item));
  $("reviewFields").disabled = $("readFields").disabled;
  $("inkStatus").textContent = state.reading ? "Читаю почерк…" : state.review[state.page]?.inkStatus ||
    "Слова появятся без галочек. На бланке маски включаются сразу справа от печатных подписей. Проверьте их перед экспортом.";
}

function showPage(number) {
  if (number < 0 || number >= state.sizes.length) return;
  if (state.drag) state.drag = null;
  if (number !== state.page) {
    if (state.editing) setDrawing(false);
    page.parentElement.scrollTop = 0;
  }
  state.page = number;
  const [width, height] = state.sizes[number];
  const displayWidth = state.kind === "pdf" ? width * 1.25 : Math.max(500, width);
  page.style.setProperty("--page-width", `${Math.min(1050, displayWidth)}px`);
  page.style.aspectRatio = `${width} / ${height}`;
  if (state.kind !== "video") {
    const src = `/api/page/${state.token}/${number}?workspace=${encodeURIComponent(currentWorkspaceId())}`;
    if (image.getAttribute("src") !== src) image.src = src;
  }
  $("pager").textContent = `${number + 1} / ${state.sizes.length}`;
  $("previous").disabled = number === 0;
  $("next").disabled = number === state.sizes.length - 1;
  updatePageStatus();
  renderMasks();
}

function selectFinding(item) {
  setDrawing(false);
  state.selected?.row.querySelector("button").removeAttribute("aria-current");
  state.selected = item;
  item.row.querySelector("button").setAttribute("aria-current", "true");
  if (state.kind === "video") {
    video.pause();
    video.currentTime = item.keys[0][0];
    updateVideo();
  } else {
    showPage(item.page);
    const preview = page.parentElement;
    const top = page.getBoundingClientRect().top - preview.getBoundingClientRect().top;
    const center = (item.box[1] + item.box[3]) / 2;
    preview.scrollTop += top + center * page.offsetHeight - preview.clientHeight / 2;
  }
  if (window.matchMedia("(max-width: 760px)").matches) {
    $("viewer").scrollIntoView({ block: "start" });
  }
  renderMasks();
}

function findingUiState(item) {
  if (item.userConfirmed) return ["USER_CONFIRMED", "USER CONFIRMED"];
  if (item.evidence?.uiState === "PROCESSING_FAILURE") return ["PROCESSING_FAILURE", "PROCESSING FAILURE"];
  if (item.reviewOnly || item.evidence?.uiState === "REVIEW_REQUIRED" || (item.evidence?.conflictFlags || []).length) {
    return ["REVIEW_REQUIRED", "REVIEW REQUIRED"];
  }
  if (item.mandatory || item.evidence?.mandatory) return ["MANDATORY_MASK", "MANDATORY MASK"];
  return ["SUGGESTED_MASK", "SUGGESTED MASK"];
}

function addFinding(item, active = true) {
  item.active = active;
  const original = findingKey(item);
  state.findings.push(item);
  const element = document.createElement("li");
  const checkbox = document.createElement("input");
  checkbox.type = "checkbox";
  checkbox.checked = item.active;
  const position = state.kind === "video"
    ? `${item.start.toFixed(2)}–${item.end.toFixed(2)} с`
    : state.kind === "pdf" ? `стр. ${item.page + 1}` : "";
  checkbox.setAttribute("aria-label", state.kind === "pdf"
    ? `${item.label}, страница ${item.page + 1}`
    : [item.label, position].filter(Boolean).join(", "));
  const [badgeKey, badgeLabel] = findingUiState(item);
  const badge = document.createElement("span");
  badge.className = "mask-badge";
  badge.dataset.state = badgeKey;
  badge.textContent = badgeLabel;
  checkbox.addEventListener("change", () => {
    const before = item.active;
    if (!checkbox.checked && item.learnedMode) selectFinding(item);
    item.active = checkbox.checked;
    item.userConfirmed = checkbox.checked;
    const [nextKey, nextLabel] = findingUiState(item);
    badge.dataset.state = nextKey;
    badge.textContent = nextLabel;
    state.history.push(() => { checkbox.checked = item.active = before; });
    renderMasks();
  });
  const view = document.createElement("button");
  view.className = "result";
  const name = document.createElement("span");
  name.className = "result-text";
  name.textContent = item.label;
  view.append(name);
  if (item.text) {
    const value = document.createElement("span");
    value.className = "result-value";
    value.textContent = item.suggestion ? `${item.text} · возможно «${item.suggestion}»` : item.text;
    value.hidden = !$("showValues").checked;
    view.append(value);
    if (inProfile(item)) $("valuesOption").hidden = false;
  }
  const meta = document.createElement("small");
  const details = [position, item.source];
  if (item.nameVariant) details.push("Сверьте с оригиналом. Совпадение написаний не подтверждает личность.");
  else if (item.reviewOnly) details.push("Проверьте и остальные признаки. Даже без возраста они могут указать на человека.");
  meta.textContent = details.filter(Boolean).join(" · ");
  if (meta.textContent) view.append(meta);
  view.append(badge);
  view.addEventListener("click", () => selectFinding(item));
  const ev = item.evidence;
  const why = document.createElement("details");
  why.className = "mask-why";
  const sum = document.createElement("summary");
  sum.textContent = "Почему предложена маска";
  const body = document.createElement("div");
  const parts = [`Источник: ${ev?.detectorId || item.source || "rule"}`];
  if (ev?.dependencyGroup) parts.push(`Зависимость: ${ev.dependencyGroup}`);
  if (ev?.why) parts.push(ev.why);
  if ((ev?.conflictFlags || []).length) parts.push(`Конфликты: ${ev.conflictFlags.join(", ")}`);
  if (item.reviewOnly || ev?.reviewOnly) parts.push("Требуется ручное подтверждение.");
  body.textContent = parts.join(" · ");
  why.append(sum, body);
  element.append(checkbox, view, why);
  element.hidden = !inProfile(item);
  $("results").append(element);
  Object.assign(item, { row: element, original });
}

function updatePageStatus() {
  const status = state.review[state.page]?.stage;
  const label = {
    queued: "В очереди", running: "Идёт поиск",
    complete: "Поиск завершён", attention: "Требуется проверка", manual: "Ручная проверка",
  };
  $("pageStatus").textContent = label[status] || "";
  $("pageStatus").dataset.status = status || "";
}

function updateSearch() {
  const attention = state.review.filter((part) => part.stage === "attention");
  const complete = state.review.filter((part) => part.stage === "complete").length;
  const applicable = fileCategories();
  const enabled = applicable.filter((kind) => profile.has(kind));
  $("appliedProfile").textContent = `Передача подрядчику · ${enabled.length} из ${applicable.length} категорий`;
  $("scanCadence").hidden = state.kind !== "video" || !enabled.length;
  const progress = $("scanProgress");
  progress.hidden = !state.scanning;
  if (state.kind === "pdf") {
    progress.max = state.review.length || 1;
    progress.value = complete + attention.length;
  } else {
    progress.removeAttribute("value");
  }
  updatePageStatus();
  if (state.scanning) {
    const running = state.review.findIndex((part) => part.stage === "running");
    $("status").textContent = {
      pdf: running < 0 ? "Готовлю поиск…" : `Поиск на странице ${running + 1} из ${state.sizes.length}…`,
      photo: "Ищу выбранные категории на фото…",
      video: "Ищу выбранные категории в кадрах…",
    }[state.kind];
  } else if (!enabled.length) {
    $("status").textContent = "Автоматические категории для этого файла выключены. Доступны ручные маски.";
  } else {
    const found = state.findings.filter((item) => item.source && !item.handwritten && inProfile(item)).length;
    const result = found ? `Найдено областей: ${found}.` : "Совпадений не найдено.";
    if (attention.length) {
      $("status").textContent = state.kind === "pdf"
        ? `Поиск завершён на ${complete} из ${state.review.length} страниц. Остальные требуют ручной проверки.`
        : "Требуется ручная проверка файла.";
    } else {
      $("status").textContent = `Поиск завершён. ${result}`;
    }
  }
  const issues = $("issues");
  issues.replaceChildren(...attention.map(({ number, reasons }) => {
    const row = document.createElement("li");
    const button = document.createElement("button");
    button.className = "issue";
    const place = { pdf: `Страница ${number + 1}`, photo: "Фото целиком", video: "Весь ролик" };
    const reason = document.createElement("small");
    reason.textContent = reasons.join(" ");
    button.append(place[state.kind], reason);
    button.addEventListener("click", () => {
      showPage(number);
      if (state.kind === "video") {
        video.pause();
        if (video.readyState) video.currentTime = 0;
      }
      $("viewer").focus();
    });
    row.append(button);
    return row;
  }));
  issues.hidden = !attention.length;
  $("rescan").hidden = !attention.length;
  $("rescan").disabled = state.scanning;
}

async function scan(retry = false) {
  if (!state.token || state.scanning) return;
  const categories = fileCategories().filter((kind) => profile.has(kind));
  if (!categories.length) {
    state.review.forEach((part) => { part.stage = "manual"; });
    updateSearch();
    renderMasks();
    return;
  }
  const searchesText = !$("scanEngine").disabled && moduleSettings.engine === "auto" && categories.some((kind) => !objectCategories.has(kind));
  const token = state.token;
  const parts = state.review.filter((part) => part.stage === (retry ? "attention" : "queued"));
  if (!parts.length) return;
  parts.forEach((part) => { part.stage = "queued"; });
  state.scanning = true;
  alertMessage();
  renderMasks();
  const seen = new Set(state.findings.filter((item) => item.source).map((item) => item.original));
  let model = searchesText;
  try {
    for (const part of parts) {
      if (state.token !== token) return;
      part.stage = "running";
      part.nameReviewNeeded = false;
      updateSearch();
      const reasons = [];
      try {
        const scanBody = {
          reviewNameVariants: reviewNameVariants && categories.includes("name"),
          model, categories, modules: moduleSettings.fields, reviewIndirect: categories.includes("other"),
          dictionaries: Object.fromEntries(Object.entries(dictionaries).filter(([kind]) => categories.includes(kind))),
          layouts: pdfSettings.layouts,
          layoutStats: Object.fromEntries(pdfSettings.layouts.filter(l => layoutStats[l.id]).map(l => [l.id,layoutStats[l.id]])),
          templateOnly: pdfSettings.fast && !retry,
          packIds: activeWorkspacePacks,
        };
        if (useRizzo && state.kind === "pdf") scanBody.rizzo = true;
        const response = await post(`/api/scan/${token}/${part.number}`, scanBody);
        const result = await response.json();
        if (state.token !== token) return;
        if (result.unfamiliar) reasons.push("Возможна новая форма с номером. Проверьте поля. Обучение доступно в профиле → Шаблоны PDF.");
        if (result.layoutTimings) trackLayoutTime(result.layoutTimings);
        if (result.model === "template") reasons.push("Быстрый поиск по шаблону. Проверьте остальные поля.");
        if (result.ocrFailed) reasons.push("Часть текста не удалось распознать.");
        part.nameReviewNeeded = Boolean(result.nameReviewNeeded);
        if (part.nameReviewNeeded) reasons.push("Основной поиск не нашёл ФИО на фото. Проверьте надписи вручную.");
        if (result.detectorFailed) reasons.push("Детекторы лиц и номеров недоступны.");
        if (result.model === "unavailable") {
          reasons.push("Локальная LLM не завершила поиск.");
          model = false;
          void refreshModelStatus();
        } else if (result.model === "partial") {
          reasons.push("Часть ответа модели не удалось сопоставить с текстом.");
        } else if (searchesText && !model) {
          reasons.push("Контекстный поиск пропущен после сбоя модели.");
        }
        if (result.rizzo === "unavailable") {
          reasons.push("Дополнительный детектор Rizzo-PII недоступен или локальные веса не прошли проверку SHA-256.");
          void refreshRizzoStatus();
        } else if (result.rizzo === "malformed") {
          reasons.push("Ответ Rizzo-PII отклонён проверкой границ и геометрии.");
        } else if (result.rizzo === "overflow") {
          reasons.push("Страница превышает окно токенов Rizzo-PII. Проверьте поля вручную.");
        } else if (result.rizzo === "ok") {
          void refreshRizzoStatus();
        }
        for (const item of result.findings) {
          const key = findingKey(item);
          if (seen.has(key)) continue;
          seen.add(key);
          addFinding(item, !item.reviewOnly);
        }
      } catch {
        if (state.token !== token) return;
        reasons.push("Поиск не удалось выполнить. Попробуйте повторить.");
      }
      part.reasons = reasons;
      part.stage = reasons.length ? "attention" : "complete";
      renderMasks();
    }
  } finally {
    if (state.token === token) {
      state.scanning = false;
      updateSearch();
      renderMasks();
    }
  }
}

function findingKey(item) {
  return JSON.stringify([item.page, item.kind, item.box, item.keys?.[0], Boolean(item.reviewOnly)]);
}

function applyProfile() {
  if (state.scanning || state.exporting || state.loading) return;
  let next;
  try {
    next = {engine: $("scanEngine").disabled ? moduleSettings.engine : $("scanEngine").value, fields: readModuleRows()};
  } catch (error) {
    $("moduleMessage").textContent = error.message;
    return;
  }
  const templates = {layouts: draftLayouts, fast: $("fastLayout").checked, pending:draftPending.filter(row => !row.parent || draftLayouts.some(item => item.id === row.parent))};
  const nextDictionaries = readDictionaries();
  if (!nextDictionaries) return;
  const nextVariants = Boolean(nextDictionaries.name?.terms.length && $("reviewNameVariants").checked);
  const nextRizzo = Boolean($("useRizzo")?.checked);
  const rizzoChanged = nextRizzo !== useRizzo;
  const namesChanged = nextVariants !== reviewNameVariants ||
    JSON.stringify(dictionaries.name) !== JSON.stringify(nextDictionaries.name);
  const changed = rizzoChanged || namesChanged || JSON.stringify(dictionaries) !== JSON.stringify(nextDictionaries) ||
    JSON.stringify(next) !== JSON.stringify(moduleSettings) ||
    JSON.stringify(templates) !== JSON.stringify(pdfSettings);
  useRizzo = nextRizzo;
  reviewNameVariants = nextVariants;
  dictionaries = nextDictionaries;
  pdfSettings = templates;
  moduleSettings = next;
  const before = fileCategories().filter((kind) => profile.has(kind));
  profile = new Set(profileOptions.filter((input) => input.checked).map((input) => input.value));
  try {
    localStorage.setItem(layoutKey, JSON.stringify(pdfSettings));
    localStorage.setItem(moduleKey, JSON.stringify(moduleSettings));
    localStorage.setItem(profileStorageKey, JSON.stringify([...profile]));
  } catch {
    // Keep the selection in the current tab.
  }
  $("profileDialog").close();
  if (!state.token) return;
  const after = fileCategories().filter((kind) => profile.has(kind));
  if (!changed && before.join() === after.join()) return;
  if (rizzoChanged && !useRizzo) {
    state.findings = state.findings.filter(item => {
      if (!item.rizzoCandidate || item.active || item.corrected) return true;
      if (item === state.selected) {
        state.selected = null;
        setDrawing(false);
      }
      item.row.remove();
      return false;
    });
  }
  if (namesChanged) {
    // Discard pending comparisons from the previous roster. Keep accepted masks.
    state.findings = state.findings.filter(item => {
      if (!item.nameVariant) return true;
      if (!item.active && !item.corrected) {
        if (item === state.selected) {
          state.selected = null;
          setDrawing(false);
        }
        item.row.remove();
        return false;
      }
      delete item.suggestion;
      const value = item.row.querySelector(".result-value");
      if (value) value.textContent = item.text;
      return true;
    });
  }
  for (const item of state.findings) item.row.hidden = !inProfile(item);
  $("valuesOption").hidden = !state.findings.some((item) => inProfile(item) && item.text);
  if (state.selected && !inProfile(state.selected)) {
    state.selected.row.querySelector("button").removeAttribute("aria-current");
    state.selected = null;
    setDrawing(false);
  }
  state.review.forEach((part) => { part.stage = "queued"; });
  void scan();
}

async function openFile(file) {
  if (!file || state.loading || state.exporting || state.reading) return;
  $("learnStatus").textContent = "";
  if (!/\.(pdf|jpe?g|png|mp4)$/i.test(file.name)) return alertMessage("Выберите PDF, JPG, PNG или MP4.");
  const limit = /\.mp4$/i.test(file.name) ? 80 : 32;
  if (file.size > limit * 1024 * 1024) return alertMessage(`Размер файла превышает ${limit} МБ.`);
  alertMessage();
  state.loading = true;
  $("choose").disabled = $("replace").disabled = true;
  renderMasks();
  try {
    const response = await post("/api/open", file);
    const value = await response.json();
    if (state.token) void post(`/api/close/${state.token}`).catch(() => {});
    video.pause();
    video.removeAttribute("src");
    video.load();
    if (state.videoUrl) URL.revokeObjectURL(state.videoUrl);
    Object.assign(state, {
      token: value.token, sizes: value.pages, page: 0, findings: [], selected: null,
      scanning: false, drag: null, drawing: false, reading: false, pickingWord: false,
      kind: value.kind, duration: value.duration || 0, videoUrl: "", frameTime: null,
      review: value.pages.map((_, number) => ({ number, stage: "queued" })),
      editing: null, history: [],
    });
    $("results").replaceChildren();
    $("showValues").checked = false;
    $("valuesOption").hidden = true;
    page.parentElement.scrollTop = 0;
    const moving = state.kind === "video";
    page.classList.toggle("moving", moving);
    video.hidden = !moving;
    image.hidden = moving;
    image.alt = value.kind === "photo" ? "Фото" : "Страница документа";
    $("transport").hidden = !moving;
    $("pageControls").hidden = value.kind !== "pdf";
    $("audioOption").hidden = !moving || !value.hasAudio;
    $("keepAudio").checked = false;
    $("trim").hidden = true;
    $("effectOption").hidden = true;
    $("effect").value = moving ? "solid" : "blur";
    $("scanCadence").textContent = value.scanEveryFrame ? "Покадровый поиск" : "Поиск с частотой 6 кадров/с";
    $("hint").textContent = value.kind === "pdf"
      ? "Проверьте выделение и добавьте маски вручную. Копия PDF состоит из изображений страниц."
      : moving ? "Просмотрите ролик и добавьте маски там, где детектор пропустил объект."
      : "Проверьте блюр и заливку перед скачиванием PNG.";
    updateDownloadLabel();
    if (moving) {
      state.videoUrl = URL.createObjectURL(file);
      $("seek").max = state.duration;
      $("from").max = $("to").max = state.duration;
      $("from").value = 0;
      $("to").value = state.duration.toFixed(2);
      video.src = state.videoUrl;
      updateVideo();
    }
    setDrawing(false);
    $("filename").textContent = file.name;
    $("status").textContent = "";
    $("editor").hidden = false;
    $("empty").hidden = true;
    showPage(0);
    void scan();
  } catch (error) {
    alertMessage(error.message);
  } finally {
    state.loading = false;
    $("choose").disabled = $("replace").disabled = false;
    renderMasks();
  }
}

function point(event) {
  const bounds = page.getBoundingClientRect();
  const clamp = (value) => Math.min(1, Math.max(0, value));
  return [clamp((event.clientX - bounds.left) / bounds.width),
    clamp((event.clientY - bounds.top) / bounds.height)];
}

function setDrawing(drawing, editing = null, pickingWord = false) {
  state.drawing = drawing;
  state.pickingWord = pickingWord;
  state.editing = editing;
  state.drag = null;
  $("draw").setAttribute("aria-pressed", drawing);
  $("draw").textContent = editing || pickingWord ? "Отменить разметку" : "Нарисовать маску";
  page.classList.toggle("drawing", drawing);
  $("effectOption").hidden = !drawing || !!editing || pickingWord || state.kind === "pdf";
  $("trim").hidden = !drawing || !!editing || state.kind !== "video";
  $("editHint").hidden = !editing && !pickingWord;
  if (pickingWord) $("editHint").textContent = pickingWord === "line"
    ? "Обведите одну строку. Проверьте чтение и включите маску галочкой."
    : "Обведите одно рукописное слово. После проверки включите маску галочкой.";
  if (editing) {
    $("editHint").textContent = state.kind === "video"
      ? "Обведите объект на текущем кадре. Остальные ключевые кадры сохранятся."
      : "Обведите область заново, чтобы изменить границы маски.";
  }
  renderMasks();
}

function replaceBounds(item, box, time) {
  const before = { box: item.box, keys: item.keys, polygon: item.polygon, corrected:item.corrected };
  if (state.kind === "video") {
    const keyTime = Math.max(item.start, Math.min(item.end, Math.round(time * 10000) / 10000));
    const existing = item.keys.findIndex(([value]) => Math.abs(value - keyTime) < 0.0005);
    if (existing < 0 && item.keys.length >= 400) {
      alertMessage("Достигнут предел ключевых кадров. Исправьте существующую точку или добавьте ручную маску.");
      return;
    }
    const keys = item.keys.slice();
    if (existing >= 0) {
      keys[existing] = [keys[existing][0], box];
    } else {
      keys.push([keyTime, box]);
      keys.sort(([a], [b]) => a - b);
    }
    item.keys = keys;
  } else {
    item.box = box;
    item.corrected = true;
    delete item.polygon;
  }
  state.history.push(() => Object.assign(item, before));
  alertMessage();
  setDrawing(false);
  if ($("autoLearn").checked) void learnSelection(item);
}

page.addEventListener("pointerdown", (event) => {
  const ready = state.kind === "video" ? video.readyState >= 2 : image.complete && image.naturalWidth;
  if (!state.drawing || event.button !== 0 || !ready) return;
  if (state.kind === "video") video.pause();
  const start = point(event);
  const time = state.frameTime ?? video.currentTime;
  if (state.kind === "video" && state.editing && !videoBox(state.editing, time)) {
    alertMessage("Перейдите к кадру внутри интервала этой маски.");
    return;
  }
  state.drag = { id: event.pointerId, start, box: [...start, ...start], time };
  page.setPointerCapture(event.pointerId);
});

function updateDrag(event) {
  if (state.drag?.id !== event.pointerId) return;
  const [x, y] = point(event);
  const [sx, sy] = state.drag.start;
  state.drag.box = [Math.min(x, sx), Math.min(y, sy), Math.max(x, sx), Math.max(y, sy)];
  renderMasks();
}

page.addEventListener("pointermove", updateDrag);
page.addEventListener("pointerup", (event) => {
  if (state.drag?.id !== event.pointerId) return;
  updateDrag(event);
  const { box, time } = state.drag;
  state.drag = null;
  if (box[2] - box[0] > 0.003 && box[3] - box[1] > 0.003) {
    if (state.pickingWord) {
      void readHandwriting(box, state.pickingWord);
      return;
    }
    if (state.editing) {
      replaceBounds(state.editing, box, time);
      return renderMasks();
    }
    const item = { page: state.page, box, label: "Ручная маска", text: "", effect: $("effect").value };
    if (state.kind === "video") {
      const start = $("from").valueAsNumber;
      const end = Math.min(state.duration, $("to").valueAsNumber);
      if (!(start >= 0 && end > start)) {
        alertMessage("Укажите корректный интервал ручной маски.");
        return renderMasks();
      }
      Object.assign(item, { start, end, keys: [[start, box]] });
      if (video.currentTime < start || video.currentTime > end) video.currentTime = start;
    }
    alertMessage();
    addFinding(item);
    if (state.kind !== "video") {
      selectFinding(item);
      if ($("autoLearn").checked) void learnSelection(item);
    }
    state.history.push(() => {
      if (state.selected === item) state.selected = null;
      item.row.remove();
      state.findings = state.findings.filter((finding) => finding !== item);
    });
  }
  renderMasks();
});
page.addEventListener("pointercancel", () => {
  state.drag = null;
  renderMasks();
});

async function download() {
  const masks = state.findings.filter((item) => item.active && inProfile(item)).map(({ page, box, effect, start, end, keys, polygon }) => {
    if (state.kind === "video") return { effect, start, end, keys };
    if (state.kind === "photo") return { box, effect, polygon };
    return { page, box, polygon };
  });
  if (state.scanning || state.loading || state.exporting || state.reading) return;
  alertMessage();
  state.exporting = true;
  $("download").textContent = `Подготовка ${formats[state.kind]}…`;
  renderMasks();
  try {
    const payload = state.kind === "video" ? { masks, audio: $("keepAudio").checked } : masks;
    const response = await post(`/api/export/${state.token}`, payload);
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = `redacted.${formats[state.kind].toLowerCase()}`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
  } catch (error) {
    alertMessage(error.message);
  } finally {
    state.exporting = false;
    updateDownloadLabel();
    renderMasks();
  }
}

function updateDownloadLabel() {
  $("download").textContent = `Скачать ${formats[state.kind]}`;
}

function updateVideo() {
  if (state.kind !== "video") return;
  const time = Number.isFinite(video.currentTime) ? video.currentTime : 0;
  $("seek").value = time;
  $("time").textContent = `${time.toFixed(1)} / ${state.duration.toFixed(1)} с`;
  $("play").textContent = video.paused ? "Воспроизвести" : "Пауза";
  paintMasks();
}

function videoFrame(_, frame) {
  if (state.kind === "video") {
    state.frameTime = frame.mediaTime;
    paintMasks(frame.mediaTime);
  }
  video.requestVideoFrameCallback(videoFrame);
}

if ("requestVideoFrameCallback" in video) video.requestVideoFrameCallback(videoFrame);
video.addEventListener("seeking", () => { state.frameTime = null; });
for (const event of ["timeupdate", "seeked", "loadeddata", "play", "pause", "ended"]) {
  video.addEventListener(event, updateVideo);
}
$("play").addEventListener("click", () => {
  if (video.paused) {
    void video.play().catch(() => alertMessage("Браузер не может воспроизвести этот MP4."));
  } else {
    video.pause();
  }
});
$("seek").addEventListener("input", () => { video.currentTime = $("seek").valueAsNumber; });
video.addEventListener("error", () => {
  if (state.kind === "video" && video.getAttribute("src")) alertMessage("Ошибка предпросмотра MP4.");
});

$("choose").addEventListener("click", () => picker.click());
$("replace").addEventListener("click", () => picker.click());
picker.addEventListener("change", () => {
  void openFile(picker.files[0]);
  picker.value = "";
});
$("previous").addEventListener("click", () => showPage(state.page - 1));
$("next").addEventListener("click", () => showPage(state.page + 1));
$("draw").addEventListener("click", () => setDrawing(!state.drawing));
$("editMask").addEventListener("click", () => {
  if (state.kind === "video") {
    video.pause();
    if (!videoBox(state.selected, video.currentTime)) {
      video.currentTime = state.selected.keys[0][0];
    }
  }
  setDrawing(true, state.selected);
});
$("undo").addEventListener("click", () => {
  setDrawing(false);
  state.history.pop()?.();
  renderMasks();
});
$("rescan").addEventListener("click", () => scan(true));
$("readPage").addEventListener("click", () => void readHandwriting());
$("readFields").addEventListener("click", () => void readHandwriting(undefined, "fields"));
for (const mode of ["word", "line"]) {
  $(mode === "word" ? "readWord" : "readLine").addEventListener("click", () => {
    const start = state.pickingWord !== mode;
    setDrawing(start, null, start && mode);
  });
}

async function readHandwriting(box, mode = "page") {
  const { token, page: number } = state;
  if (!token || state.reading || state.kind === "video") return;
  state.reading = true;
  alertMessage();
  setDrawing(false);
  try {
    const fields = mode === "fields";
    const categories = fileCategories().filter((kind) => profile.has(kind));
    const response = await post(`/api/handwriting/${token}/${number}`, { box, mode, categories });
    const { words, truncated, ocrFailed } = await response.json();
    if (state.token !== token) return;
    const seen = new Set(state.findings.filter((item) => item.handwritten).map((item) => item.original));
    for (const word of words) {
      const item = { ...word, page: number, effect: "solid", handwritten: true, formField: fields,
        label: fields ? word.label : word.uncertain ? "Почерк · низкая уверенность" :
          mode === "line" ? "Рукописная строка" : "Рукописное слово",
        source: fields ? "Бланк · проверить поле" + (word.lineCount > 1 ? " · строк " + word.lineCount : "") : "Проверить вручную" };
      const key = findingKey(item);
      if (!seen.has(key)) {
        addFinding(item, fields);
        seen.add(key);
      }
    }
    state.review[number].inkStatus = fields
      ? (ocrFailed ? "Ошибка чтения подписей. " : "") + `Найдено полей — ${words.length}. ` +
        (truncated ? "Показаны первые 100. " : "") + "Сверьте границы и пропуски с оригиналом. Чтение значений приблизительное."
      : words.length
      ? `Областей для проверки — ${words.length}. ` + (truncated ? "Показаны первые 400. " : "") +
        "Включите «Показать найденный текст», сравните с оригиналом и отметьте слова для скрытия."
      : "Слова не выделены. Попробуйте обвести одно слово вручную.";
  } catch (error) {
    if (token === state.token) alertMessage(error.message);
  } finally {
    if (token === state.token) {
      state.reading = false;
      renderMasks();
    }
  }
}
$("cancelFields").onclick = () => $("fieldDialog").close();
$("fieldDialog").onclose = () => {
  $("fieldRows").replaceChildren();
  $("saveFields").onclick = null;
};
$("reviewFields").onclick = () => {
  const {token, page} = state;
  const rows = [];
  $("fieldError").textContent = "";
  for (const item of state.findings) {
    if (!item.formField || item.page !== page || !inProfile(item)) continue;
    const row = document.createElement("div");
    const label = document.createElement("label");
    const check = document.createElement("input");
    check.type = "checkbox";
    label.append(check, " " + item.label);
    const input = document.createElement("input");
    input.setAttribute("aria-label", item.label);
    input.style.cssText = "display:block;width:100%;margin:5px 0 12px;padding:8px";
    input.autocomplete = "off";
    input.spellcheck = false;
    input.maxLength = 200;
    input.value = item.reviewedText ?? item.text;
    input.oninput = () => { check.checked = false; };
    row.append(label, input);
    $("fieldRows").append(row);
    rows.push({item, check, input});
  }
  $("saveFields").onclick = async () => {
    const selected = rows.filter(r => r.check.checked);
    if (!selected.length) {
      $("fieldError").textContent = "Отметьте проверенные значения.";
      return;
    }
    const fields = selected.map(r => ({kind:r.item.kind, text:r.input.value.trim(), confirmed:true}));
    $("saveFields").disabled = $("cancelFields").disabled = true;
    try {
      const result = await post(`/api/hub/reviewed-form/${token}/${page}`, fields);
      const source = await result.json();
      selected.forEach((r,i) => { r.item.reviewedText = fields[i].text; });
      $("fieldDialog").close();
      if (state.token === token) {
        state.review[page].inkStatus = `В графе сохранено сущностей — ${source.count}. Источник №${source.id}.`;
        renderMasks();
      }
    } catch (error) {
      $("fieldError").textContent = error.message;
    } finally {
      $("saveFields").disabled = $("cancelFields").disabled = false;
    }
  };
  $("fieldDialog").showModal();
};
$("fieldDialog").oncancel = event => { if ($("saveFields").disabled) event.preventDefault(); };
$("openProfile").addEventListener("click", () => {
  for (const input of profileOptions) input.checked = profile.has(input.value);
  $("scanEngine").value = $("scanEngine").disabled ? "local" : moduleSettings.engine;
  if ($("useRizzo")) $("useRizzo").checked = useRizzo;
  void refreshRizzoStatus();
  $("moduleMessage").textContent = "";
  openDictionaries();
  $("moduleRows").replaceChildren();
  moduleSettings.fields.forEach(addModuleRow);
  updateModuleCount();
  $("discoveryReport").textContent = "";
  draftPending = structuredClone(pdfSettings.pending || []);
  draftLayouts = structuredClone(pdfSettings.layouts);
  $("fastLayout").checked = pdfSettings.fast;
  showLayouts();
  $("profileDialog").showModal();
});
$("closeProfile").addEventListener("click", () => $("profileDialog").close());
$("resetProfile").addEventListener("click", () => {
  for (const input of profileOptions) input.checked = true;
});
$("applyProfile").addEventListener("click", applyProfile);
void refreshModelStatus();
window.addEventListener("focus", refreshModelStatus);
$("showValues").addEventListener("change", () => {
  for (const value of $("results").querySelectorAll(".result-value")) {
    value.hidden = !$("showValues").checked;
  }
});
$("download").addEventListener("click", () => {
  const pending = state.review.some((part) => part.stage === "attention");
  const empty = !state.findings.some((item) => item.active && inProfile(item));
  const suggestions = state.findings.filter(item => item.reviewOnly && !item.active && inProfile(item));
  const variants = suggestions.filter(item => item.nameVariant).length;
  const rizzoPending = suggestions.filter(item => item.rizzoCandidate).length;
  const indirect = suggestions.length - variants - rizzoPending;
  if (!pending && !empty && !suggestions.length) return void download();
  const summary = [];
  if (rizzoPending) summary.push("Непроверенные кандидаты Rizzo-PII — " + rizzoPending + ". Подтвердите нужные маски перед сохранением.");
  if (variants) summary.push("Не выбраны возможные варианты ФИО — " + variants + ". Проверьте их перед сохранением.");
  if (indirect) summary.push("Невыбранные подсказки о косвенных признаках — " + indirect + ". Проверьте, можно ли узнать человека по сочетанию полей.");
  if (state.review.some(part => part.nameReviewNeeded)) summary.push("Проверьте ФИО на фотографии. Основной поиск мог пропустить надписи.");
  if (state.review.some(part => part.stage === "attention" && (!part.nameReviewNeeded || part.reasons.length > 1))) summary.push("В файле есть участки, где автоматический поиск завершился частично.");
  if (empty) summary.push("Выбранных масок нет. Содержимое останется видимым.");
  $("exportSummary").textContent = summary.join(" ");
  $("exportReview").showModal();
});
$("backToReview").addEventListener("click", () => {
  $("exportReview").close();
  const suggestion = state.findings.find(item => item.reviewOnly && !item.active && inProfile(item));
  if (suggestion) {
    selectFinding(suggestion);
    suggestion.row.querySelector("input").focus();
  } else {
    $("issues").querySelector("button")?.focus();
  }
});
$("confirmExport").addEventListener("click", () => {
  $("exportReview").close();
  void download();
});
image.addEventListener("error", () => {
  if (state.kind !== "video") alertMessage("Не удалось загрузить предпросмотр. Откройте файл снова.");
});
window.addEventListener("dragover", (event) => {
  if ([...event.dataTransfer.types].includes("Files")) {
    event.preventDefault();
    $("drop").classList.add("active");
  }
});
window.addEventListener("dragleave", (event) => {
  if (!event.relatedTarget) $("drop").classList.remove("active");
});
window.addEventListener("drop", (event) => {
  event.preventDefault();
  $("drop").classList.remove("active");
  if ($("hubDialog") && $("hubDialog").open) {
    void ingestHubFiles(event.dataTransfer.files);
    return;
  }
  void openFile(event.dataTransfer.files[0]);
});

let hubMode = "graph";
let hubFocusEntity = null;
let hubSelectedEntity = null;
let hubActiveToken = "";
let hubActiveWorkspace = "default";
let gwPrepared = null;

const _nativeFetch = window.fetch.bind(window);
window.fetch = (input, init = {}) => {
  const url = typeof input === "string" ? input : input?.url || "";
  if (hubActiveToken && (url.startsWith("/api/hub/") || url.startsWith("/api/gateway/") || url.startsWith("/v1/"))) {
    const headers = new Headers(init.headers || {});
    if (!headers.has("X-Redactor-Token")) headers.set("X-Redactor-Token", hubActiveToken);
    return _nativeFetch(input, { ...init, headers });
  }
  return _nativeFetch(input, init);
};

function withHubTokenUrl(url) {
  if (!hubActiveToken) return url;
  return `${url}${url.includes("?") ? "&" : "?"}token=${encodeURIComponent(hubActiveToken)}`;
}

function isSanitized() {
  return $("hubSanitized").checked;
}

function updateClearanceBadge() {
  const badge = $("hubClearanceBadge");
  if (isSanitized()) {
    badge.dataset.raw = "0";
    badge.textContent = "DECLASSIFIED · ПСЕВДОНИМЫ";
  } else {
    badge.dataset.raw = "1";
    badge.textContent = "CLASSIFIED · RAW VAULT";
  }
}

function setHubTab(mode) {
  hubMode = mode;
  const tabs = {
    graph: "hubTabGraph", gateway: "hubTabGateway", business: "hubTabBusiness",
    entities: "hubTabEntities", timeline: "hubTabTimeline", lineage: "hubTabLineage",
    studio: "hubTabStudio", mmdp: "hubTabMmdp", sources: "hubTabSources", security: "hubTabSecurity",
  };
  for (const [key, id] of Object.entries(tabs)) {
    $(id).setAttribute("aria-pressed", String(key === mode));
  }
  $("hubGraphWrap").hidden = mode !== "graph";
  $("hubGatewayWrap").hidden = mode !== "gateway";
  $("hubGatewayWrap").style.display = mode === "gateway" ? "flex" : "none";
  $("hubMmdpWrap").hidden = mode !== "mmdp";
  $("hubMmdpWrap").style.display = mode === "mmdp" ? "flex" : "none";
  $("hubStudioWrap").hidden = mode !== "studio";
  $("hubStudioWrap").style.display = mode === "studio" ? "flex" : "none";
  $("hubSecurityWrap").hidden = mode !== "security";
  $("hubSecurityWrap").style.display = mode === "security" ? "flex" : "none";
  $("hubList").hidden = mode === "graph" || mode === "gateway" || mode === "mmdp" || mode === "studio" || mode === "security";
}

async function refreshHubStats() {
  updateClearanceBadge();
  try {
    const res = await fetch("/api/hub/stats");
    if (!res.ok) return;
    const s = await res.json();
    $("hubStats").textContent =
      `Источников: ${s.sources} · Бизнес-объектов: ${s.domainObjects || 0} · Открытых разрывов/действий: ${s.openActions || 0} · ` +
      `Сущностей: ${s.canonicalEntities} (Сквозных: ${s.crossDocumentEntities}) · Билдов: ${s.builds || 0}`;
  } catch {
    $("hubStats").textContent = "Локальная онтология недоступна.";
  }
}

async function refreshConnectors() {
  try {
    const res = await fetch("/api/hub/connectors");
    if (!res.ok) return;
    const { connectors = [] } = await res.json();
    const box = $("hubConnList");
    box.replaceChildren();
    for (const c of connectors) {
      const row = document.createElement("div");
      row.textContent = `• ${c.label} (${c.last_count} ф.)`;
      row.title = c.path;
      box.append(row);
    }
  } catch {}
}

function renderHubItems(items, renderer, emptyText) {
  const list = $("hubList");
  list.replaceChildren();
  if (!items.length) {
    const li = document.createElement("li");
    li.textContent = emptyText;
    list.append(li);
    return;
  }
  for (const item of items) list.append(renderer(item));
}

function svgEl(tag, attrs = {}) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, String(v));
  return el;
}

function nodeColor(node) {
  if (node.nodeType === "source") return "#334155";
  if (node.kind === "asset") return "#0ea5e9";
  if (node.kind === "org") return "#f59e0b";
  if (node.kind === "financial" || node.kind === "secret") return "#ef4444";
  return "#8b5cf6";
}

async function loadHubGraph(focusId = hubFocusEntity) {
  hubFocusEntity = focusId;
  $("hubResetFocus").hidden = focusId === null;
  setHubTab("graph");
  await refreshHubStats();
  const san = isSanitized() ? "1" : "0";
  const focusParam = focusId !== null ? `&focus=${focusId}` : "";
  const wsParam = `&workspace=${encodeURIComponent(hubActiveWorkspace)}`;
  const res = await fetch(`/api/hub/graph?sanitized=${san}${focusParam}${wsParam}`);
  const { nodes = [], edges = [] } = res.ok ? await res.json() : {};
  const svg = $("hubGraphSvg");
  svg.replaceChildren();
  const W = 820, H = 560, cx = W / 2, cy = H / 2;
  if (!nodes.length) {
    const txt = svgEl("text", { x: cx, y: cy, fill: "#64748b", "text-anchor": "middle", "font-size": "14" });
    txt.textContent = "Онтология пуста — загрузите файлы/ZIP или подключите папку слева.";
    svg.append(txt);
    return;
  }

  // Deterministic multi-ring + force relaxation layout.
  const entities = nodes.filter((n) => n.nodeType === "entity");
  const sources = nodes.filter((n) => n.nodeType === "source");
  const pos = new Map();
  entities.forEach((n, i) => {
    const isCenter = focusId !== null && n.entityId === focusId;
    const angle = (2 * Math.PI * i) / Math.max(1, entities.length);
    const r = isCenter ? 0 : Math.min(165, 75 + entities.length * 4);
    pos.set(n.id, { x: cx + r * Math.cos(angle), y: cy + r * Math.sin(angle), fixed: isCenter });
  });
  sources.forEach((n, i) => {
    const angle = (2 * Math.PI * i) / Math.max(1, sources.length) + 0.25;
    pos.set(n.id, { x: cx + 235 * Math.cos(angle), y: cy + 215 * Math.sin(angle), fixed: false });
  });

  for (let step = 0; step < 55; step++) {
    for (let i = 0; i < nodes.length; i++) {
      for (let j = i + 1; j < nodes.length; j++) {
        const a = pos.get(nodes[i].id), b = pos.get(nodes[j].id);
        let dx = b.x - a.x, dy = b.y - a.y;
        const dist2 = Math.max(120, dx * dx + dy * dy);
        const force = 1900 / dist2;
        if (!a.fixed) { a.x -= dx * force * 0.04; a.y -= dy * force * 0.04; }
        if (!b.fixed) { b.x += dx * force * 0.04; b.y += dy * force * 0.04; }
      }
    }
    for (const e of edges) {
      const a = pos.get(e.source), b = pos.get(e.target);
      if (!a || !b) continue;
      const dx = b.x - a.x, dy = b.y - a.y;
      const pull = e.relation === "CO_OCCURS" ? 0.018 : 0.012;
      if (!a.fixed) { a.x += dx * pull; a.y += dy * pull; }
      if (!b.fixed) { b.x -= dx * pull; b.y -= dy * pull; }
    }
    for (const p of pos.values()) {
      p.x = Math.max(58, Math.min(W - 58, p.x));
      p.y = Math.max(36, Math.min(H - 36, p.y));
    }
  }

  for (const e of edges) {
    const a = pos.get(e.source), b = pos.get(e.target);
    if (!a || !b) continue;
    const isCo = e.relation === "CO_OCCURS";
    svg.append(svgEl("line", {
      x1: a.x, y1: a.y, x2: b.x, y2: b.y,
      stroke: isCo ? "#38bdf866" : (e.relation === "CONTAINS" ? "#60a5fa88" : "#334155aa"),
      "stroke-width": Math.min(4, 1 + (e.weight || 1) * 0.45),
      "stroke-dasharray": isCo ? "4 3" : "",
    }));
  }

  for (const n of nodes) {
    const p = pos.get(n.id);
    const g = svgEl("g", { style: "cursor:pointer" });
    if (n.nodeType === "source") {
      g.append(svgEl("rect", {
        x: p.x - 11, y: p.y - 9, width: 22, height: 18, rx: 4,
        fill: "#1e293b", stroke: "#64748b", "stroke-width": "1.5",
      }));
    } else {
      const r = Math.min(18, 9 + (n.sourceCount || 1) * 2);
      g.append(svgEl("circle", {
        cx: p.x, cy: p.y, r, fill: nodeColor(n),
        stroke: n.entityId === hubSelectedEntity ? "#fff" : "#0f172a",
        "stroke-width": n.entityId === hubSelectedEntity ? "2.5" : "1.5",
      }));
    }
    const label = svgEl("text", {
      x: p.x, y: p.y + 22, fill: "#cbd5e1", "font-size": "10.5", "text-anchor": "middle",
    });
    label.textContent = (n.label || "").slice(0, 24);
    g.append(label);
    g.addEventListener("click", () => {
      if (n.nodeType === "entity") {
        void openObjectDossier(n.entityId);
      } else if (n.nodeType === "source") {
        void openSourceDetail(n.sourceId);
      }
    });
    g.addEventListener("dblclick", () => {
      if (n.nodeType === "entity") void loadHubGraph(n.entityId);
    });
    svg.append(g);
  }
}

async function openSourceDetail(sourceId) {
  const san = isSanitized() ? "1" : "0";
  const res = await fetch(`/api/hub/source/${sourceId}?sanitized=${san}`);
  if (!res.ok) return;
  const src = await res.json();
  const box = $("hubDossier");
  box.replaceChildren();
  const h3 = document.createElement("h3");
  h3.textContent = `[Source #${src.id}] ${src.name}`;
  const sub = document.createElement("div");
  sub.style.color = "#93a5c4";
  const revLabel = `rev #${src.revisionNum || 1} (${src.isCurrent === false ? "SUPERSEDED" : "CURRENT"})`;
  sub.textContent = `${src.kind.toUpperCase()} · ${revLabel} · ${src.title} · SHA256 ${src.sha256.slice(0, 14)}…`;
  const qaBar = document.createElement("div");
  qaBar.className = "range-controls";
  qaBar.style.marginTop = "8px";
  for (const [stLabel, stCode] of [["✓ Подтвердить (VERIFIED)", "VERIFIED"], ["⚑ Ошибка разбора", "FLAGGED"]]) {
    const b = document.createElement("button");
    b.textContent = stLabel;
    b.addEventListener("click", async () => {
      await fetch("/api/hub/verify", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Redactor": "local" },
        body: JSON.stringify({ targetKind: "source", targetId: src.id, status: stCode }),
      });
      await openSourceDetail(src.id);
    });
    qaBar.append(b);
  }
  const delBtn = document.createElement("button");
  delBtn.textContent = "Удалить источник";
  delBtn.addEventListener("click", async () => {
    const dr = await fetch(`/api/hub/source/${src.id}/delete`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Redactor": "local" },
      body: "{}",
    });
    if (dr.ok) {
      box.replaceChildren();
      const info = document.createElement("p");
      info.style.color = "#93a5c4";
      info.textContent = `Источник #${src.id} удалён из хранилища и индекса FTS5.`;
      box.append(info);
      await loadHubSources();
    } else {
      const ed = await dr.json().catch(() => ({}));
      sub.textContent = ed.error || "Ошибка удаления источника.";
    }
  });
  qaBar.append(delBtn);
  box.append(h3, sub, qaBar);

  if (src.entities.length) {
    const sec = document.createElement("div");
    sec.className = "hub-sec";
    const h4 = document.createElement("h4");
    h4.textContent = "Объекты в источнике";
    sec.append(h4);
    for (const ent of src.entities) {
      const pill = document.createElement("span");
      pill.className = "hub-pill";
      pill.textContent = `${ent.kind}: ${ent.value}`;
      pill.addEventListener("click", () => void openObjectDossier(ent.id));
      sec.append(pill);
    }
    box.append(sec);
  }
  if (src.text) {
    const sec = document.createElement("div");
    sec.className = "hub-sec";
    const h4 = document.createElement("h4");
    h4.textContent = "Содержимое (с учётом допуска)";
    const pre = document.createElement("div");
    pre.className = "hub-snippet";
    pre.textContent = src.text.slice(0, 1200);
    sec.append(h4, pre);
    box.append(sec);
  }
}

async function openObjectDossier(entityId) {
  hubSelectedEntity = entityId;
  const san = isSanitized() ? "1" : "0";
  const res = await fetch(`/api/hub/dossier/${entityId}?sanitized=${san}`);
  if (!res.ok) return;
  const d = await res.json();
  const box = $("hubDossier");
  box.replaceChildren();

  const tag = document.createElement("span");
  tag.className = `hub-tag ${d.sensitive ? "pii" : "op"}`;
  tag.textContent = `${d.kind.toUpperCase()} · ${d.clearance} · #${d.id}`;
  const h3 = document.createElement("h3");
  h3.textContent = d.value;
  const meta = document.createElement("div");
  meta.style.color = "#93a5c4";
  meta.textContent = `Упоминаний: ${d.mentionCount} · Источников: ${d.sourceCount} · Токен: ${d.pseudonym}`;

  const actions = document.createElement("div");
  actions.className = "range-controls";
  actions.style.marginTop = "8px";
  const pivotBtn = document.createElement("button");
  pivotBtn.textContent = "Фокус на графе";
  pivotBtn.addEventListener("click", () => void loadHubGraph(d.id));
  const dlBtn = document.createElement("button");
  dlBtn.textContent = "Досье .md";
  dlBtn.addEventListener("click", () => {
    window.open(`/api/hub/dossier/${d.id}?sanitized=${san}&format=md`, "_blank");
  });
  const pktBtn = document.createElement("button");
  pktBtn.textContent = "Пакет .zip";
  pktBtn.addEventListener("click", () => {
    window.open(`/api/hub/packet?focus=${d.id}`, "_blank");
  });
  actions.append(pivotBtn, dlBtn, pktBtn);
  box.append(tag, h3, meta, actions);

  if (d.linkedObjects.length) {
    const sec = document.createElement("div");
    sec.className = "hub-sec";
    const h4 = document.createElement("h4");
    h4.textContent = "Связанные объекты онтологии";
    sec.append(h4);
    for (const rel of d.linkedObjects) {
      const pill = document.createElement("span");
      pill.className = "hub-pill";
      pill.textContent = `${rel.kind}: ${rel.value} (${rel.sharedSources})`;
      pill.addEventListener("click", () => void openObjectDossier(rel.id));
      sec.append(pill);
    }
    box.append(sec);
  }

  if (d.facts.length) {
    const sec = document.createElement("div");
    sec.className = "hub-sec";
    const h4 = document.createElement("h4");
    h4.textContent = "Структурированные факты";
    sec.append(h4);
    for (const f of d.facts.slice(0, 10)) {
      const row = document.createElement("div");
      row.textContent = `• ${f.key}: ${f.value} [#${f.sourceId}]`;
      sec.append(row);
    }
    box.append(sec);
  }

  if (d.timeline.length) {
    const sec = document.createElement("div");
    sec.className = "hub-sec";
    const h4 = document.createElement("h4");
    h4.textContent = "Хронология";
    sec.append(h4);
    for (const ev of d.timeline.slice(0, 6)) {
      const row = document.createElement("div");
      row.textContent = `• ${ev.date}: ${ev.summary.slice(0, 95)}`;
      sec.append(row);
    }
    box.append(sec);
  }

  const mergeSec = document.createElement("div");
  mergeSec.className = "hub-sec";
  const mh4 = document.createElement("h4");
  mh4.textContent = "Entity Resolution (слияние дубликата)";
  const mwrap = document.createElement("div");
  mwrap.className = "hub-merge";
  const minput = document.createElement("input");
  minput.type = "number";
  minput.placeholder = "ID дубля";
  const mbtn = document.createElement("button");
  mbtn.textContent = "Слить в этот";
  mbtn.addEventListener("click", async () => {
    const secId = Number(minput.value);
    if (!secId) return;
    const mres = await fetch("/api/hub/merge", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Redactor": "local" },
      body: JSON.stringify({ primaryId: d.id, secondaryId: secId }),
    });
    if (mres.ok) {
      await openObjectDossier(d.id);
      if (hubMode === "graph") await loadHubGraph(hubFocusEntity);
      else if (hubMode === "entities") await loadHubEntities();
    }
  });
  mwrap.append(minput, mbtn);
  mergeSec.append(mh4, mwrap);
  box.append(mergeSec);
}

async function loadHubSources() {
  setHubTab("sources");
  await refreshHubStats();
  const res = await fetch(`/api/hub/sources?workspace=${encodeURIComponent(hubActiveWorkspace)}`);
  const { sources = [] } = res.ok ? await res.json() : {};
  renderHubItems(sources, (src) => {
    const li = document.createElement("li");
    const tag = document.createElement("span");
    tag.className = "hub-tag";
    tag.textContent = `${src.kind.toUpperCase()} · #${src.id} · rev#${src.revisionNum || 1}${src.isCurrent === false ? " (SUPERSEDED)" : ""}`;
    const title = document.createElement("strong");
    title.textContent = `${src.name} — ${src.title}`;
    const meta = document.createElement("div");
    meta.style.color = "#93a5c4";
    meta.textContent = `Объектов: ${src.entityCount} · Фактов: ${src.factCount} · Фрагментов: ${src.chunkCount}`;
    li.append(tag, title, meta);
    li.addEventListener("click", () => void openSourceDetail(src.id));
    return li;
  }, "Реестр пуст. Перетащите сюда файлы/архивы или подключите рабочую папку.");
}

async function loadHubEntities() {
  setHubTab("entities");
  await refreshHubStats();
  const sanitized = isSanitized() ? "1" : "0";
  const res = await fetch(`/api/hub/entities?sanitized=${sanitized}&workspace=${encodeURIComponent(hubActiveWorkspace)}`);
  const { entities = [] } = res.ok ? await res.json() : {};
  renderHubItems(entities, (ent) => {
    const li = document.createElement("li");
    const tag = document.createElement("span");
    tag.className = `hub-tag ${ent.sensitive ? "pii" : "op"}`;
    tag.textContent = `${ent.kind.toUpperCase()} · #${ent.id} · док: ${ent.sourceCount}`;
    const val = document.createElement("strong");
    val.textContent = ent.value;
    const docs = document.createElement("div");
    docs.style.color = "#93a5c4";
    docs.textContent = `Источники: ${ent.sources.map((s) => s.name).join(", ")}`;
    li.append(tag, val, docs);
    li.addEventListener("click", () => void openObjectDossier(ent.id));
    return li;
  }, "Объекты онтологии ещё не извлечены.");
}

async function loadHubTimeline() {
  setHubTab("timeline");
  await refreshHubStats();
  const sanitized = isSanitized() ? "1" : "0";
  const res = await fetch(`/api/hub/timeline?sanitized=${sanitized}&workspace=${encodeURIComponent(hubActiveWorkspace)}`);
  const { events = [] } = res.ok ? await res.json() : {};
  renderHubItems(events, (ev) => {
    const li = document.createElement("li");
    const tag = document.createElement("span");
    tag.className = "hub-tag op";
    tag.textContent = ev.date;
    const head = document.createElement("strong");
    head.textContent = `[Source #${ev.sourceId}] ${ev.sourceName} (${ev.section})`;
    const sum = document.createElement("div");
    sum.textContent = ev.summary;
    li.append(tag, head, sum);
    li.addEventListener("click", () => void openSourceDetail(ev.sourceId));
    return li;
  }, "В загруженных источниках пока не обнаружено датированных событий.");
}

async function runHubSearch() {
  const query = $("hubQuery").value.trim();
  if (!query) {
    await loadHubGraph(null);
    return;
  }
  setHubTab("sources");
  const res = await fetch("/api/hub/search", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: JSON.stringify({ query, sanitized: isSanitized(), limit: 25, workspaceId: hubActiveWorkspace }),
  });
  const { results = [] } = res.ok ? await res.json() : {};
  renderHubItems(results, (hit) => {
    const li = document.createElement("li");
    const tag = document.createElement("span");
    tag.className = "hub-tag";
    tag.textContent = `${hit.sourceKind.toUpperCase()} · #${hit.sourceId} · ${hit.section}`;
    const head = document.createElement("strong");
    head.textContent = `${hit.sourceName} (${hit.title})`;
    const snippet = document.createElement("div");
    snippet.className = "hub-snippet";
    snippet.textContent = hit.text.slice(0, 420);
    li.append(tag, head, snippet);
    li.addEventListener("click", () => void openSourceDetail(hit.sourceId));
    return li;
  }, "По запросу ничего не найдено.");
}

async function runHubAsk() {
  const question = $("hubQuery").value.trim();
  if (!question) return;
  const box = $("hubAipBox");
  box.hidden = false;
  box.textContent = "AIP анализирует онтологию, связи и первичные источники…";
  const res = await fetch("/api/hub/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: JSON.stringify({ question, sanitized: isSanitized(), model: true, workspaceId: hubActiveWorkspace }),
  });
  if (!res.ok) {
    box.textContent = "Не удалось выполнить аналитический запрос.";
    return;
  }
  const data = await res.json();
  box.textContent = `[AIP · ${data.mode} · ${data.clearance}]\n${data.answer}`;
}

async function ingestHubFiles(files) {
  const items = [...(files || [])];
  if (!items.length) return;
  $("hubStats").textContent = `Инжест в онтологию (${hubActiveWorkspace}, 0 / ${items.length})…`;
  let done = 0;
  for (const file of items) {
    await fetch(`/api/hub/ingest?workspace=${encodeURIComponent(hubActiveWorkspace)}`, {
      method: "POST",
      headers: { "X-Redactor": "local", "X-Filename": encodeURIComponent(file.name) },
      body: file,
    });
    done += 1;
    $("hubStats").textContent = `Инжест в онтологию (${hubActiveWorkspace}, ${done} / ${items.length})…`;
  }
  $("hubFiles").value = "";
  await refreshWorkspaces();
  await loadHubGraph(hubFocusEntity);
}

$("openHub").addEventListener("click", () => {
  $("hubDialog").showModal();
  void refreshWorkspaces();
  void refreshConnectors();
  void loadHubGraph(null);
});
$("closeHub").addEventListener("click", () => $("hubDialog").close());
$("hubUpload").addEventListener("click", () => $("hubFiles").click());
$("hubFiles").addEventListener("change", () => void ingestHubFiles($("hubFiles").files));
$("hubSearchBtn").addEventListener("click", () => void runHubSearch());
$("hubAskBtn").addEventListener("click", () => void runHubAsk());
$("hubPacketBtn").addEventListener("click", () => {
  const focus = hubSelectedEntity !== null ? `?focus=${hubSelectedEntity}` : "";
  window.open(withHubTokenUrl(`/api/hub/packet${focus}`), "_blank");
});
$("hubCloudBtn").addEventListener("click", async () => {
  const question = $("hubQuery").value.trim() || "Какие счета просрочены, какие платежи связаны и какие условия оплаты в договорах?";
  $("gwQuestion").value = question;
  await loadHubGateway();
  await prepareGatewayPacket();
});
$("hubAddUrl").addEventListener("click", async () => {
  const u = $("hubUrlInput").value.trim();
  if (!u) return;
  $("hubStats").textContent = `Инжест веб-источника ${u}…`;
  const res = await fetch("/api/hub/ingest-url", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: JSON.stringify({ url: u }),
  });
  if (res.ok) {
    $("hubUrlInput").value = "";
    await loadHubGraph(hubFocusEntity);
  } else {
    const err = await res.json().catch(() => ({}));
    $("hubStats").textContent = err.error || "Ошибка загрузки URL.";
  }
});
let syncEnabled = false;
let targetEnabled = false;
const evidenceNotes = {
  "invalid-lei":"Проверьте контрольную сумму LEI",
  "dated":"Нужен источник на указанную дату",
  "private":"Сверьте реквизиты с подтверждённым документом",
  "need-name":"Добавьте название к адресу или укажите LEI",
  "need-address":"Добавьте адрес к названию",
  "need-lei":"Нужен LEI или подтверждённый номер организации",
  "too-many":"Много совпадений. Укажите LEI",
  conflict:"Признаки расходятся. Проверьте источник",
  name:"Проверить название и его историю",
  address:"Проверить адрес",
  lei:"GLEIF · подтвердить регистрационный номер",
  local:"Достаточно локальных сведений"
};
let syncRevision = 0;
function clearSyncPanel() {
  ++syncRevision;
  $("syncList").replaceChildren();
  $("syncState").textContent = "";
  $("syncToggle").disabled = true;
  $("targetToggle").disabled = true;
}
async function registryAction(action="status",id) {
  const revision = ++syncRevision;
  const sanitized = $("hubSanitized").checked;
  const panel = $("syncState");
  panel.textContent = "Проверка…";
  $("syncList").replaceChildren();
  $("syncToggle").disabled = true;
  $("targetToggle").disabled = true;
  try {
    const response = await post("/api/hub/organizations/sync",{action,id,sanitized});
    const result = await response.json();
    if (revision!==syncRevision || !$("hubDialog").open) return;
    targetEnabled = result.target.enabled;
    $("targetToggle").disabled = false;
    $("targetToggle").textContent = targetEnabled ? "Отключить точечный автопоиск" : "Включить точечный автопоиск";
    syncEnabled = result.sources.BRREG.enabled;
    $("syncToggle").textContent = syncEnabled ? "Отключить автопроверку" : "Включить автопроверку";
    $("syncToggle").disabled = false;
    const total = Object.values(result.counts).reduce((a,b)=>a+b,0);
    panel.textContent = "Запросов " + total + " · кандидатов для проверки " + (result.counts.candidate || 0);
    if (result.resources) {
      const r = result.resources;
      const row = document.createElement("p");
      row.textContent = "Диспетчер · выполняется " + r.active + " · ожидает " + r.waiting +
        " · объединено повторов за сеанс " + Object.values(r.joined).reduce((a,b)=>a+b,0);
      panel.append(row);
    }
    for (const [source,info] of Object.entries(result.sources)) {
      const row = document.createElement("p");
      const last = info.last;
      row.textContent = source + " · " + (!last.at ? "ещё не проверялся" :
        new Date(last.at*1000).toLocaleString() + (last.error ? " · сбой, позиция сохранена" :
        " · добавлено фактов " + last.added + " · проверено запросов " + last.rechecked + " · новых кандидатов " + last.recovered));
      panel.append(row);
    }
    const probe = result.target.last;
    if (probe.at) {
      const note = document.createElement("p");
      note.textContent = "Точечный поиск · BRREG " + probe.codes.BRREG + " · GLEIF " + probe.codes.GLEIF +
        " · фактов " + probe.added + " · кандидатов " + probe.recovered +
        (probe.failed.length ? " · повтор после сбоя " + probe.failed.join(", ") : "");
      if (probe.utility) note.append(" · вторых проверок " + probe.utility.fallback +
        " · остановлено по порогу " + probe.utility.low + " · подтверждено первым источником " + probe.utility.satisfied);
      if (probe.waves?.length) {
        const cpu = probe.waves.map(w=>w.cpu).filter(n=>n!=null);
        const peak = key=>Math.max(...probe.waves.map(w=>w[key]));
        note.append(" · параллельно до " + peak("workers") +
          (cpu.length ? " · CPU до " + Math.max(...cpu) + "%" : "") +
          (peak("modelMs") ? " · оценка вызова модели " + peak("modelMs") + " мс" : "") +
          (peak("latencyMs") ? " · оценка задержки до " + peak("latencyMs") + " мс" : ""));
      }
      panel.append(note);
    }
    if (total>50) panel.append("Показано 50 запросов с приоритетом изменений.");
    const labels = {candidate:"Сверить",ambiguous:"Неоднозначно",missing:"Нет совпадения",insufficient:"Мало данных"};
    for (const entry of result.entries) {
      const row = document.createElement("p");
      row.textContent = entry.label + (entry.asof ? " · " + entry.asof : "") + " · " +
        labels[entry.status] + (entry.org ? " · " + entry.org : "") + " · повторов " + entry.attempts + " ";
      if (entry.needs?.length) row.append(entry.needs.map(k=>evidenceNotes[k]).join(" · ")+" ");
      if (entry.ranking?.length && !entry.checked) row.append("Ожидаемые совпадения на кБ · " +
        entry.ranking.map(([s,k])=>s+" "+k).join(" / ")+" ");
      if (entry.checked==="budget") row.append("Лимит запросов исчерпан. Повтор через 15 минут. ");
      if (entry.checked==="low") row.append("Поиск остановлен · малая ожидаемая польза. ");
      if (entry.checked==="unavailable") row.append("Нет подтверждения в реестре. ");
      if (entry.checked==="failed") row.append("Источник недоступен. ");
      const remove = document.createElement("button");
      remove.textContent = "Убрать из очереди";
      remove.onclick = () => registryAction("forget",entry.id);
      row.append(remove);
      $("syncList").append(row);
    }
  } catch(error) {
    if (revision===syncRevision) panel.textContent = error.message;
  }
}
$("syncPanel").ontoggle = () => { if ($("syncPanel").open) void registryAction(); };
$("syncToggle").onclick = () => registryAction(syncEnabled ? "disable" : "enable");
$("targetToggle").onclick = () => registryAction(targetEnabled ? "target-off" : "target-on");
$("targetNow").onclick = () => registryAction("complete");
$("syncNow").onclick = () => registryAction("run");
$("syncRefresh").onclick = () => registryAction();
$("orgImport").onclick = () => $("orgFile").click();
$("orgFile").onchange = async event => {
  const file = event.target.files[0];
  event.target.value = "";
  if (!file) return;
  const panel = $("orgResult");
  panel.textContent = "Загрузка…";
  try {
    const result = await (await post("/api/hub/organizations/import",file)).json();
    panel.textContent = "Добавлено фактов — " + result.added;
    if ($("syncPanel").open) void registryAction();
  } catch (error) { panel.textContent = error.message; }
};
$("orgKey").onchange = () => {
  $("orgAddress").value = "";
  $("orgAddress").hidden = $("orgKey").value !== "name";
  $("orgQuery").value = "";
  $("orgQuery").type = ["iban","client"].includes($("orgKey").value) ? "password" : "text";
  $("orgDay").disabled = $("orgKey").value === "org";
};
$("orgLookup").onclick = async () => {
  const kind = $("orgKey").value;
  const value = $("orgQuery").value.trim();
  const panel = $("orgResult");
  if (!value) return;
  const query = kind === "org" ? {org:value} : {fields:{[kind]:value},asof:$("orgDay").value};
  if (kind === "name" && $("orgAddress").value.trim()) query.fields.address = $("orgAddress").value.trim();
  query.sanitized = $("hubSanitized").checked;
  query.track = $("orgTrack").checked && kind !== "org";
  if (["iban","client"].includes(kind)) $("orgQuery").value = "";
  panel.textContent = "Поиск…";
  try {
    const result = await (await post("/api/hub/organizations/lookup",query)).json();
    if (!$("hubDialog").open || query.sanitized !== $("hubSanitized").checked) return;
    if ($("syncPanel").open) void registryAction();
    if (!result.events?.length) {
      panel.textContent = result.status === "ambiguous" ? "Неоднозначно. Найдено организаций — " + result.candidates : "Подтверждённых записей нет.";
      return;
    }
    panel.textContent = (result.review ? "Возможное совпадение · " : "") + result.org + " · вся история";
    const labels = {...fieldNames,postcode:"Индекс",city:"Город",lei:"LEI"};
    for (const item of result.events) {
      const row = document.createElement("p");
      row.textContent = [item.start || "?", item.end || "…"].join(" → ") + " · " +
        labels[item.field] + " · " + item.value + " · " + item.source;
      panel.append(row);
    }
  } catch (error) { panel.textContent = error.message; }
};
$("hubDialog").addEventListener("close", () => {
  $("orgAddress").value = "";
  $("orgQuery").value = "";
  $("orgResult").replaceChildren();
  clearSyncPanel();
});
$("noSyncBtn").addEventListener("click", async () => {
  const query = $("noQuery").value.trim();
  const municipality = $("noMuni").value.trim();
  $("hubStats").textContent = "Загрузка открытых данных Норвегии (Brønnøysundregistrene + TED)…";
  const res = await fetch("/api/hub/connectors/norway", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: JSON.stringify({ query, municipality, companyLimit: 10, tenderLimit: 8 }),
  });
  const data = await res.json().catch(() => ({}));
  if (res.ok) {
    $("hubStats").textContent =
      `Норвегия (NLOD): компаний ${data.companiesIngested} (ролей: ${data.rolesLoaded}, отчётов årsregnskap: ${data.accountsLoaded}), ` +
      `тендеров TED: ${data.tendersIngested} за ${data.durationSeconds} с.`;
    await loadHubBusiness();
  } else {
    $("hubStats").textContent = data.error || "Ошибка загрузки госданных Норвегии.";
  }
});
$("hubResetFocus").addEventListener("click", () => void loadHubGraph(null));
$("hubQuery").addEventListener("keydown", (e) => {
  if (e.key === "Enter") void (e.ctrlKey || e.metaKey ? runHubAsk() : runHubSearch());
});
$("hubTabGraph").addEventListener("click", () => void loadHubGraph(hubFocusEntity));
$("hubTabGateway").addEventListener("click", () => void loadHubGateway());
$("hubTabBusiness").addEventListener("click", () => void loadHubBusiness());
$("hubTabEntities").addEventListener("click", () => void loadHubEntities());
$("hubTabTimeline").addEventListener("click", () => void loadHubTimeline());
$("hubTabLineage").addEventListener("click", () => void loadHubLineage());
$("hubTabStudio").addEventListener("click", () => void loadHubStudio());
$("hubTabMmdp").addEventListener("click", () => void loadHubMmdp());
$("hubTabSources").addEventListener("click", () => void loadHubSources());
$("hubTabSecurity").addEventListener("click", () => void loadHubSecurity());

let activeWorkspacePacks = [];
let availablePacksCache = [];

function updateTopPacksBadge() {
  const badge = $("topPacksBadge");
  if (!badge) return;
  badge.textContent = activeWorkspacePacks.length
    ? `Пакеты: ${activeWorkspacePacks.length}`
    : "Пакеты: базовая защита";
}

function renderGatewayPacks(enabledList = []) {
  const bar = $("gwPacksBar");
  if (!bar) return;
  bar.replaceChildren();
  const title = document.createElement("span");
  title.style.color = "#6ee7b7";
  title.style.fontWeight = "600";
  title.textContent = "Community Packs:";
  bar.append(title);
  const enabledSet = new Set(enabledList || []);
  for (const p of availablePacksCache) {
    const label = document.createElement("label");
    label.style.fontSize = ".8rem";
    label.title = `${p.name} · v${p.version} · ${p.origin} · правил: ${p.ruleCount}`;
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.dataset.packId = p.id;
    cb.checked = enabledSet.has(p.id);
    label.append(cb, ` ${p.id}`);
    bar.append(label);
  }
  if (!availablePacksCache.length) {
    const empty = document.createElement("span");
    empty.style.color = "#93a5c4";
    empty.textContent = " нет установленных пакетов";
    bar.append(empty);
  }
}

async function ensureAvailablePacks() {
  if (availablePacksCache.length) return availablePacksCache;
  try {
    const res = await fetch("/api/packs");
    if (res.ok) {
      const { packs = [] } = await res.json();
      availablePacksCache = packs;
    }
  } catch {}
  return availablePacksCache;
}

async function refreshWorkspaces() {
  const res = await fetch("/api/gateway/workspaces");
  if (!res.ok) return [];
  const { workspaces = [] } = await res.json();
  const sel = $("hubWorkspaceSelect");
  const topSel = $("topWorkspaceSelect");
  if (sel) sel.replaceChildren();
  if (topSel) topSel.replaceChildren();
  for (const ws of workspaces) {
    if (sel) {
      const opt = document.createElement("option");
      opt.value = ws.id;
      opt.textContent = `${ws.id} · ${ws.policyMode} (${ws.sourceCount || 0} док.)`;
      sel.append(opt);
    }
    if (topSel) {
      const topt = document.createElement("option");
      topt.value = ws.id;
      topt.textContent = `${ws.id} (${ws.policyMode})`;
      topSel.append(topt);
    }
  }
  if (!workspaces.some((w) => w.id === hubActiveWorkspace) && workspaces.length) {
    hubActiveWorkspace = workspaces[0].id;
  }
  if (sel) sel.value = hubActiveWorkspace;
  if (topSel) topSel.value = hubActiveWorkspace;
  const activeWs = workspaces.find((w) => w.id === hubActiveWorkspace);
  activeWorkspacePacks = Array.isArray(activeWs?.enabledPacks) ? [...activeWs.enabledPacks] : [];
  updateTopPacksBadge();
  return workspaces;
}

function resetWorkspaceScopedUiState() {
  abortInFlightRequests();
  workspaceEpoch += 1;
  gwPrepared = null;
  if (state.token) {
    const oldToken = state.token;
    const oldWs = currentWorkspaceId();
    void fetch(`/api/close/${oldToken}`, {
      method: "POST",
      headers: { "X-Redactor": "local", "X-Salmon-Workspace": oldWs },
      keepalive: true,
    }).catch(() => {});
  }
  state.token = "";
  state.sizes = [];
  state.page = 0;
  state.findings = [];
  state.selected = null;
  state.review = [];
  state.editing = null;
  state.history = [];
  dictionaries = {};
  reviewNameVariants = false;
  if (typeof drafts !== "undefined" && drafts) drafts = undefined;
  if (layer) layer.replaceChildren();
  if (image) image.removeAttribute("src");
  if ($("gwOutboundOut")) $("gwOutboundOut").textContent = "";
  if ($("gwAnswerOut")) $("gwAnswerOut").textContent = "";
  if ($("gwPreparedMeta")) $("gwPreparedMeta").textContent = "";
  if (typeof renderFindings === "function") {
    try { renderFindings(); } catch {}
  }
}

async function switchActiveWorkspace(nextWs) {
  const clean = (nextWs || "default").trim().toLowerCase() || "default";
  if (clean !== hubActiveWorkspace) {
    resetWorkspaceScopedUiState();
  }
  hubActiveWorkspace = clean;
  if ($("hubWorkspaceSelect")) $("hubWorkspaceSelect").value = clean;
  if ($("topWorkspaceSelect")) $("topWorkspaceSelect").value = clean;
  const epoch = workspaceEpoch;
  await refreshWorkspaces();
  if (epoch !== workspaceEpoch) return;
  if ($("hubDialog")?.open) {
    if (hubMode === "gateway") await loadHubGateway();
    else if (hubMode === "sources") await loadHubSources();
    else if (hubMode === "entities") await loadHubEntities();
    else if (hubMode === "timeline") await loadHubTimeline();
    else await loadHubGraph(null);
  }
}

$("hubWorkspaceSelect").addEventListener("change", async () => {
  await switchActiveWorkspace($("hubWorkspaceSelect").value);
});
if ($("topWorkspaceSelect")) {
  $("topWorkspaceSelect").addEventListener("change", async () => {
    await switchActiveWorkspace($("topWorkspaceSelect").value);
  });
}
void refreshWorkspaces().catch(() => {});

$("hubNewWorkspaceBtn").addEventListener("click", async () => {
  const rawId = window.prompt("Код нового NDA-дела (латиница, цифры, '-', например: client-nordic):");
  if (!rawId) return;
  const name = window.prompt("Название пространства:", rawId) || rawId;
  const res = await fetch("/api/gateway/workspaces", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: JSON.stringify({ id: rawId.trim().toLowerCase(), name: name.trim(), policyMode: "STRICT_NDA" }),
  });
  const data = await res.json().catch(() => ({}));
  if (res.ok) {
    hubActiveWorkspace = data.id;
    await refreshWorkspaces();
    await loadHubGateway();
  } else {
    window.alert(data.error || "Не удалось создать NDA-пространство.");
  }
});

async function refreshGatewayAudit() {
  const res = await fetch(`/api/gateway/audit?workspace=${encodeURIComponent(hubActiveWorkspace)}&limit=12`);
  const box = $("gwAuditOut");
  if (!res.ok) {
    box.textContent = "Журнал аудита доступен для ролей AUDITOR / ANALYST / ADMIN.";
    return;
  }
  const { entries = [], chain = {} } = await res.json();
  const status = chain.valid ? `ЦЕПОЧКА ЦЕЛА (записей: ${chain.entries})` : `НАРУШЕНА ЦЕЛОСТНОСТЬ НА #${chain.brokenAtId}`;
  const lines = entries.map(
    (e) => `${new Date(e.ts * 1000).toLocaleTimeString()} | ${e.eventType} | ${e.decision} | ${e.provider} | ${e.payloadSha256.slice(0, 10)}… | chain:${e.entryHash.slice(0, 8)}`
  );
  box.textContent = `[AUDIT CHAIN · ${status}]\n` + (lines.length ? lines.join("\n") : "Событий пока нет.");
}

let gwProvidersCache = [];

function renderGatewayCitations(sourceIds) {
  const bar = $("gwCitationsBar");
  if (!bar) return;
  bar.replaceChildren();
  const uniqueIds = [...new Set((sourceIds || []).map((x) => Number(x)).filter((n) => Number.isFinite(n) && n > 0))];
  for (const sid of uniqueIds) {
    const pill = document.createElement("button");
    pill.type = "button";
    pill.className = "hub-pill";
    pill.textContent = `[Source #${sid}]`;
    pill.addEventListener("click", () => void openSourceDetail(sid));
    bar.append(pill);
  }
}

function populateGatewayProviderForm(provName) {
  const found = gwProvidersCache.find((p) => p.name === provName);
  $("gwProvUrl").value = found ? (found.baseUrl || "") : "";
  $("gwProvModel").value = found ? (found.modelName || "") : "";
  $("gwProvHosts").value = found ? (found.allowedHosts || []).join(", ") : "";
}

async function loadHubGateway() {
  setHubTab("gateway");
  await refreshHubStats();
  await ensureAvailablePacks();
  const workspaces = await refreshWorkspaces();
  const ws = workspaces.find((w) => w.id === hubActiveWorkspace) || {
    id: hubActiveWorkspace, policyMode: "STRICT_NDA", policyVersion: 1, maskOrgs: true, maskContracts: true,
    maskAmounts: false, requireApproval: true, allowedProviders: ["local", "mock"], enabledPacks: [],
  };
  $("gwPolicyBadge").textContent = `${ws.id} · ${ws.policyMode} · v${ws.policyVersion || 1}`;
  $("gwPolicyMode").value = ws.policyMode;
  $("gwMaskOrgs").checked = Boolean(ws.maskOrgs);
  $("gwMaskContracts").checked = Boolean(ws.maskContracts);
  $("gwMaskAmounts").checked = Boolean(ws.maskAmounts);
  $("gwRequireApproval").checked = Boolean(ws.requireApproval);
  renderGatewayPacks(ws.enabledPacks || []);
  $("gwProxyHint").textContent =
    `OpenAI SDK base_url: ${window.location.origin}/v1 · model: "salmon-rag/${ws.id}" · Authorization: Bearer slmn_...`;

  const termsRes = await fetch(`/api/gateway/workspaces/${encodeURIComponent(ws.id)}/terms`);
  if (termsRes.ok) {
    const { terms = [] } = await termsRes.json();
    $("gwTermsList").textContent = terms.length
      ? "Словарь NDA (AES-256-GCM): " + terms.map((t) => `${t.isException ? "[ИСКЛ.]" : `[${t.aliasPrefix}]`} ${t.term || "(зашифровано)"}`).join(" · ")
      : "Индивидуальный словарь NDA пока пуст (работают встроенные детекторы ПДн, компаний, ИНН/Org.nr и договоров).";
  }

  const provRes = await fetch("/api/gateway/providers");
  if (provRes.ok) {
    const { providers = [] } = await provRes.json();
    gwProvidersCache = providers;
    populateGatewayProviderForm($("gwProvName").value || "openai_compatible");
  }
  await refreshGatewayAudit();
}

async function saveGatewayPolicy() {
  const mode = $("gwPolicyMode").value;
  const enabledPacks = [...document.querySelectorAll('#gwPacksBar input[type="checkbox"][data-pack-id]:checked')]
    .map((el) => el.dataset.packId);
  const res = await fetch("/api/gateway/workspaces", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: JSON.stringify({
      id: hubActiveWorkspace,
      name: hubActiveWorkspace,
      policyMode: mode,
      maskOrgs: $("gwMaskOrgs").checked,
      maskContracts: $("gwMaskContracts").checked,
      maskAmounts: $("gwMaskAmounts").checked,
      requireApproval: $("gwRequireApproval").checked,
      enabledPacks,
      allowedProviders: mode === "LOCAL_ONLY" ? ["local"] : ["local", "mock", "openai_compatible", "gemini_openai", "anthropic"],
    }),
  });
  const d = await res.json().catch(() => ({}));
  if (res.ok) await loadHubGateway();
  else $("gwHashInfo").textContent = d.error || "Ошибка сохранения политики.";
}

async function addGatewayTerm() {
  const term = $("gwNewTerm").value.trim();
  if (!term) return;
  const isException = Boolean($("gwNewTermException")?.checked);
  const res = await fetch(`/api/gateway/workspaces/${encodeURIComponent(hubActiveWorkspace)}/terms`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: JSON.stringify({ term, kind: $("gwNewTermKind").value, isException }),
  });
  const d = await res.json().catch(() => ({}));
  if (res.ok) {
    $("gwNewTerm").value = "";
    if ($("gwNewTermException")) $("gwNewTermException").checked = false;
    await loadHubGateway();
  } else {
    $("gwTermsList").textContent = d.error || "Не удалось добавить NDA-термин.";
  }
}

async function saveGatewayProvider() {
  const pName = $("gwProvName").value || "openai_compatible";
  const hosts = $("gwProvHosts").value.split(",").map((s) => s.trim()).filter(Boolean);
  const body = {
    name: pName,
    baseUrl: $("gwProvUrl").value.trim(),
    modelName: $("gwProvModel").value.trim() || (pName === "anthropic" ? "claude-3-5-sonnet-latest" : pName === "gemini_openai" ? "gemini-2.5-flash" : "gpt-4o-mini"),
    allowedHosts: hosts,
    enabled: Boolean($("gwProvUrl").value.trim() && hosts.length),
  };
  if ($("gwProvKey").value.trim()) body.apiKey = $("gwProvKey").value.trim();
  const res = await fetch("/api/gateway/providers", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: JSON.stringify(body),
  });
  const d = await res.json().catch(() => ({}));
  $("gwProvKey").value = "";
  if (res.ok) {
    const idx = gwProvidersCache.findIndex((p) => p.name === d.name);
    if (idx >= 0) gwProvidersCache[idx] = d;
    else gwProvidersCache.push(d);
  }
  $("gwProxyHint").textContent = res.ok
    ? `Провайдер ${d.name} сохранён (${d.enabled ? "ВКЛЮЧЁН" : "ВЫКЛЮЧЕН"}, ключ: ${d.hasApiKey ? "AES-256-GCM" : "не задан"}).`
    : (d.error || "Ошибка настройки провайдера.");
}

async function prepareGatewayPacket() {
  const question = $("gwQuestion").value.trim();
  if (!question) {
    $("gwPayloadPreview").textContent = "Введите вопрос для проверки и подготовки NDA-пакета.";
    return;
  }
  gwPrepared = null;
  $("gwExecuteBtn").disabled = true;
  $("gwCompareBtn").disabled = true;
  $("gwCopyPayloadBtn").disabled = true;
  renderGatewayCitations([]);
  $("gwDecisionBadge").textContent = "SCANNING…";
  const res = await fetch("/api/gateway/prepare", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: JSON.stringify({
      workspaceId: hubActiveWorkspace,
      question,
      provider: $("gwProviderSelect").value,
      compareProviders: $("gwPolicyMode").value === "LOCAL_ONLY" ? ["local"] : [...new Set(["local", "mock", $("gwProviderSelect").value])],
      includeRag: true,
      useLocalModel: true,
    }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    $("gwDecisionBadge").textContent = "BLOCKED";
    $("gwPayloadPreview").textContent = data.error || "Подготовка пакета заблокирована.";
    return;
  }
  gwPrepared = data;
  $("gwDecisionBadge").textContent = `${data.decision} · ${data.maskedCount} замен`;
  const conflictCnt = (data.conflicts || []).length;
  $("gwHashInfo").textContent =
    `SHA-256: ${data.payloadSha256} · policy v${data.policyVersion || 1} · Источников: ${data.citations.length} · ` +
    `Конфликтов: ${conflictCnt} · 2nd-pass проверка: ${data.inspection.passed ? "PASS" : "LEAK DETECTED"}`;
  $("gwPayloadPreview").textContent = JSON.stringify(data.reviewTargets, null, 2);
  renderGatewayCitations((data.citations || []).map((c) => c.sourceId));
  const canSend = data.decision !== "DENY" && !(data.decision === "LOCAL_ONLY" && data.provider !== "local");
  $("gwExecuteBtn").disabled = !canSend || !data.approvalSha256;
  $("gwCompareBtn").disabled = data.decision === "DENY" || !data.comparisonSha256;
  $("gwCopyPayloadBtn").disabled = false;
  await refreshGatewayAudit();
}

async function executeGatewayPacket() {
  if (!gwPrepared) return;
  $("gwAnswerMeta").textContent = "Отправка утверждённого пакета через контролируемый egress-шлюз…";
  const res = await fetch("/api/gateway/execute", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: JSON.stringify({
      requestId: gwPrepared.requestId,
      approvedPayloadHash: gwPrepared.approvalSha256,
    }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    $("gwAnswerMeta").textContent = data.error || "Отправка отклонена шлюзом.";
    return;
  }
  const g = data.grounding || {};
  $("gwAnswerMeta").textContent =
    `Провайдер: ${data.provider} (${data.model}) · policy v${data.policyVersion || gwPrepared.policyVersion || 1} · ` +
    `Расшифровано псевдонимов: ${data.rehydratedCount} · ` +
    `Проверенные источники: ${(g.verifiedCitations || []).map((id) => `#${id}`).join(", ") || "нет"}` +
    ((g.invalidCitations || []).length ? ` · ВНИМАНИЕ неподтверждённые: ${g.invalidCitations.join(", ")}` : "");
  renderGatewayCitations(g.verifiedCitations || []);
  $("gwAnswerDeclassified").textContent = data.declassifiedAnswer || "—";
  $("gwAnswerRehydrated").textContent = data.rehydratedAnswer !== null ? data.rehydratedAnswer : "(требуется допуск CLASSIFIED)";
  await refreshGatewayAudit();
}

async function compareGatewayProviders() {
  if (!gwPrepared) return;
  const providers = gwPrepared.reviewTargets.compare.map(target => target.provider);
  $("gwAnswerMeta").textContent = `Сравнение провайдеров (${providers.join(", ")}) на утверждённом контексте…`;
  const res = await fetch("/api/gateway/compare", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: JSON.stringify({
      requestId: gwPrepared.requestId,
      approvedPayloadHash: gwPrepared.comparisonSha256,
      providers,
    }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    $("gwAnswerMeta").textContent = data.error || "Сравнение провайдеров отклонено.";
    return;
  }
  const results = data.results || [];
  $("gwAnswerMeta").textContent = `Сравнение завершено (${results.length}): ` +
    results.map((r) => `${r.provider}: ${r.status === "OK" ? `${r.durationMs}мс` : `${r.status} (${r.error})`}`).join(" · ");
  $("gwAnswerDeclassified").textContent = results.map((r) =>
    `=== ${r.provider} (${r.status === "OK" ? `${r.model || "n/a"}, ${r.durationMs}ms` : r.status}) ===\n${r.status === "OK" ? (r.declassifiedAnswer || "—") : (r.error || "blocked")}`
  ).join("\n\n");
  $("gwAnswerRehydrated").textContent = results.map((r) =>
    `=== ${r.provider} ===\n${r.status === "OK" ? (r.rehydratedAnswer !== null ? r.rehydratedAnswer : "(нужен допуск CLASSIFIED)") : (r.error || "blocked")}`
  ).join("\n\n");
  await refreshGatewayAudit();
}

async function manualRehydrateGateway() {
  const text = $("gwManualRehydrateInput").value;
  if (!text) return;
  const res = await fetch("/api/gateway/rehydrate", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: JSON.stringify({ workspaceId: hubActiveWorkspace, text }),
  });
  const d = await res.json().catch(() => ({}));
  if (res.ok) {
    $("gwAnswerRehydrated").textContent = d.text;
    $("gwAnswerMeta").textContent = `Ручная локальная расшифровка: заменено ${d.rehydratedCount}, отклонено чужих токенов: ${(d.rejectedTokens || []).length}`;
  } else {
    $("gwAnswerMeta").textContent = d.error || "Расшифровка запрещена.";
  }
}

$("gwProvName").addEventListener("change", () => populateGatewayProviderForm($("gwProvName").value));
$("gwSavePolicyBtn").addEventListener("click", () => void saveGatewayPolicy());
$("gwAddTermBtn").addEventListener("click", () => void addGatewayTerm());
$("gwSaveProvBtn").addEventListener("click", () => void saveGatewayProvider());
$("gwPrepareBtn").addEventListener("click", () => void prepareGatewayPacket());
$("gwExecuteBtn").addEventListener("click", () => void executeGatewayPacket());
$("gwCompareBtn").addEventListener("click", () => void compareGatewayProviders());
$("gwCopyPayloadBtn").addEventListener("click", async () => {
  if (!gwPrepared) return;
  try { await navigator.clipboard.writeText(JSON.stringify(gwPrepared.outboundPayload, null, 2)); } catch {}
});
$("gwManualRehydrateBtn").addEventListener("click", () => void manualRehydrateGateway());

async function loadHubSecurity(flashMsg = "") {
  setHubTab("security");
  await refreshHubStats();
  const res = await fetch("/api/hub/security/status");
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    $("secVaultStatus").textContent = data.error || "Нет доступа к статусу безопасности (проверьте токен).";
    return;
  }
  const p = data.principal, v = data.vault;
  if (p.maxClearance !== "CLASSIFIED" && !$("hubSanitized").checked) {
    $("hubSanitized").checked = true;
    updateClearanceBadge();
  }
  const egress = data.egressMode || "STRICT_ALLOWLIST";
  $("secVaultStatus").textContent =
    `Активная роль: ${p.role} (${p.actor}, допуск: ${p.maxClearance}) · Egress: ${egress} · Шифр: ${v.cipher} (${v.backend}) · ` +
    `Режим ключа: ${v.keyMode.toUpperCase()} · Статус ключа в ОЗУ: ${v.locked ? "ЗАБЛОКИРОВАН (LOCKED)" : "АКТИВЕН (UNLOCKED)"}`;
  $("secAnonRole").value = data.anonymousRole || "ADMIN";
  $("secEgressMode").value = egress;
  const tokenLines = (data.tokens || []).map(
    (t) => `#${t.id} [${t.active ? "ACTIVE" : "REVOKED"}] ${t.role} (${t.maxClearance}) — ${t.label}`
  );
  $("secOut").textContent =
    (flashMsg ? `${flashMsg}\n\n` : "") +
    (tokenLines.length ? `Выпущенные токены (SHA-256):\n${tokenLines.join("\n")}` : "Активных выпущенных токенов пока нет (или роль не имеет права rbac:manage).");
}

$("secApplyToken").addEventListener("click", () => {
  $("orgResult").replaceChildren();
  clearSyncPanel();
  hubActiveToken = $("secActiveToken").value.trim();
  void loadHubSecurity(hubActiveToken ? "Активный RBAC-токен применён к сессии." : "Возврат к локальной сессии по умолчанию.");
});
$("secSavePolicy").addEventListener("click", async () => {
  const res = await fetch("/api/hub/security/policy", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: JSON.stringify({ anonymousRole: $("secAnonRole").value }),
  });
  const d = await res.json().catch(() => ({}));
  await loadHubSecurity(res.ok ? `Политика по умолчанию обновлена: ${d.anonymousRole}` : (d.error || "Ошибка политики"));
});
$("secSaveEgressBtn").addEventListener("click", async () => {
  const res = await fetch("/api/hub/security/egress", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: JSON.stringify({ egressMode: $("secEgressMode").value }),
  });
  const d = await res.json().catch(() => ({}));
  await loadHubSecurity(res.ok ? `Глобальная политика egress обновлена: ${d.egressMode}` : (d.error || "Ошибка egress"));
});
$("secMintBtn").addEventListener("click", async () => {
  const label = $("secTokenLabel").value.trim() || "Оператор";
  const role = $("secTokenRole").value;
  const res = await fetch("/api/hub/security/tokens", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: JSON.stringify({ label, role, actor: label }),
  });
  const d = await res.json().catch(() => ({}));
  if (res.ok) {
    $("secTokenLabel").value = "";
    try { await navigator.clipboard.writeText(d.token); } catch {}
    await loadHubSecurity(`ВЫПУЩЕН ТОКЕН [${d.role}] (скопирован в буфер, сохраните — повторно не показывается):\n${d.token}`);
  } else {
    await loadHubSecurity(d.error || "Не удалось выпустить токен.");
  }
});
$("secLockBtn").addEventListener("click", async () => {
  $("orgResult").replaceChildren();
  clearSyncPanel();
  const res = await fetch("/api/hub/security/lock", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: "{}",
  });
  const d = await res.json().catch(() => ({}));
  if (res.ok) $("hubSanitized").checked = true;
  await loadHubSecurity(res.ok ? "Мастер-ключ стёрт из ОЗУ (VAULT LOCKED). Доступен только DECLASSIFIED контур." : (d.error || "Ошибка блокировки"));
});
$("secUnlockBtn").addEventListener("click", async () => {
  const res = await fetch("/api/hub/security/unlock", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: JSON.stringify({ passphrase: $("secPassInput").value }),
  });
  const d = await res.json().catch(() => ({}));
  $("secPassInput").value = "";
  await loadHubSecurity(res.ok ? "Хранилище разблокировано (VAULT UNLOCKED)." : (d.error || "Ошибка разблокировки"));
});
$("secSetPassBtn").addEventListener("click", async () => {
  const pw = $("secPassInput").value;
  const res = await fetch("/api/hub/security/mode", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: JSON.stringify({ mode: "passphrase", passphrase: pw }),
  });
  const d = await res.json().catch(() => ({}));
  $("secPassInput").value = "";
  await loadHubSecurity(res.ok ? "Мастер-ключ обёрнут парольной фразой PBKDF2-HMAC-SHA256 (600,000 итераций)." : (d.error || "Ошибка смены режима"));
});
$("secSetDpapiBtn").addEventListener("click", async () => {
  const res = await fetch("/api/hub/security/mode", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: JSON.stringify({ mode: "dpapi" }),
  });
  const d = await res.json().catch(() => ({}));
  await loadHubSecurity(res.ok ? "Мастер-ключ запечатан через Windows DPAPI." : (d.error || "Ошибка DPAPI"));
});
$("secMigrateBtn").addEventListener("click", async () => {
  const res = await fetch("/api/hub/security/migrate", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: "{}",
  });
  const d = await res.json().catch(() => ({}));
  await loadHubSecurity(res.ok ? `Миграция шифрования и VACUUM завершены: ${JSON.stringify(d.migrated)}` : (d.error || "Ошибка миграции"));
});
$("secRotateKeyBtn").addEventListener("click", async () => {
  const pw = $("secPassInput").value;
  const res = await fetch("/api/hub/security/rotate-key", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: JSON.stringify({ passphrase: pw }),
  });
  const d = await res.json().catch(() => ({}));
  $("secPassInput").value = "";
  await loadHubSecurity(res.ok ? `Ротация мастер-ключа завершена: ${JSON.stringify(d.rotated)} (выполнен VACUUM).` : (d.error || "Ошибка ротации ключа"));
});
$("secBackupBtn").addEventListener("click", async () => {
  const tr = await fetch("/api/hub/security/ticket", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: JSON.stringify({ target: "/api/hub/security/backup" }),
  });
  const td = await tr.json().catch(() => ({}));
  if (!tr.ok || !td.ticket) {
    await loadHubSecurity(td.error || "Не удалось выпустить одноразовый билет бэкапа.");
    return;
  }
  const a = document.createElement("a");
  a.href = `/api/hub/security/backup?ticket=${encodeURIComponent(td.ticket)}`;
  a.download = "salmon-encrypted-backup.zip";
  document.body.append(a);
  a.click();
  a.remove();
  await loadHubSecurity("Загружен зашифрованный архив бэкапа по одноразовому билету.");
});

const registryRoles = {
  BUYER: "Заказчик", WINNER: "Победитель", AUDITOR: "Аудитор", ACCOUNTANT: "Бухгалтер",
  MANAGER: "Руководитель", CHAIR: "Председатель", BOARD_MEMBER: "Член совета",
  DEPUTY: "Заместитель", REGISTERED_ORG: "Организация", REGISTERED_PERSON: "Участник",
};

function registrySourceButton(sourceId, label) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = label;
  button.addEventListener("click", () => void openSourceDetail(sourceId));
  return button;
}

async function showRegistryHistory(obj) {
  const panel = $("hubDossier");
  panel.textContent = "Загрузка связей…";
  const response = await fetch("/api/hub/objects/" + encodeURIComponent(obj.uuid) + "/history");
  if (!response.ok) {
    panel.textContent = "Не удалось получить историю связей.";
    return;
  }
  const { links } = await response.json();
  const heading = document.createElement("h3");
  heading.textContent = obj.title;
  panel.replaceChildren(heading);
  for (const item of links) {
    const row = document.createElement("div");
    row.className = "hub-sec";
    const role = registryRoles[item.relation] || item.relation;
    const left = item.fromUuid === obj.uuid ? obj.title : item.title;
    const right = item.fromUuid === obj.uuid ? item.title : obj.title;
    const description = document.createElement("div");
    description.textContent = left + " → " + role + " → " + right;
    const date = new Date(item.ingestedAt * 1000).toLocaleDateString("ru-RU");
    const state = item.current ? "Последняя загрузка" : "Архив";
    const source = registrySourceButton(item.sourceId, state + " · " + date + " · №" + item.sourceId);
    source.title = item.sourceName;
    row.append(description, source);
    panel.append(row);
  }
  if (!links.length) panel.append("В реестре пока нет связей для этой записи.");
}

async function loadHubBusiness() {
  setHubTab("business");
  await refreshHubStats();
  const san = isSanitized() ? "1" : "0";
  const wsQ = encodeURIComponent(hubActiveWorkspace);
  const [actRes, objRes, metRes, confRes] = await Promise.all([
    fetch(`/api/hub/actions?status=OPEN&sanitized=${san}&workspace=${wsQ}`),
    fetch(`/api/hub/objects?limit=500&sanitized=${san}&workspace=${wsQ}`),
    fetch(`/api/hub/metrics?workspace=${wsQ}`),
    fetch(`/api/hub/conflicts?workspace=${wsQ}`),
  ]);
  const { actions = [] } = actRes.ok ? await actRes.json() : {};
  const { objects = [] } = objRes.ok ? await objRes.json() : {};
  const metrics = metRes.ok ? await metRes.json() : null;
  const { conflicts = [] } = confRes.ok ? await confRes.json() : {};
  const combined = [];
  if (metrics) {
    combined.push({ kind: "kpi", metrics });
  }
  for (const c of conflicts) combined.push({ kind: "conflict", data: c });
  for (const a of actions) combined.push({ kind: "action", data: a });
  for (const o of objects) combined.push({ kind: "object", data: o });

  renderHubItems(combined, (entry) => {
    const li = document.createElement("li");
    if (entry.kind === "kpi") {
      const b = entry.metrics.businessOntology, q = entry.metrics.extractionQuality;
      li.innerHTML = "";
      const head = document.createElement("strong");
      head.style.color = "#6ee7b7";
      head.textContent =
        `KPI Бизнеса и Качества: Неоплаченных счетов: ${b.unpaidInvoicesCount} (просрочено: ${b.overdueInvoicesCount}) ` +
        `на сумму ${b.unpaidInvoicesTotalAmount} · Открытых разрывов: ${b.openDiscrepanciesTotal} · ` +
        `Конфликтов полей: ${conflicts.length} · Подтверждено источников (VERIFIED): ${q.verifiedSources}/${q.totalSources} (OCR OK: ${(q.ocrSuccessRate * 100).toFixed(0)}%)`;
      li.append(head);
      return li;
    }
    if (entry.kind === "conflict") {
      const c = entry.data;
      const tag = document.createElement("span");
      tag.className = "hub-tag pii";
      tag.textContent = `CONFLICT · ${c.objectType} · ${c.fieldName}`;
      const title = document.createElement("strong");
      title.textContent = `${c.title}: ` + (c.values || []).map((v) => `${v.value} [Source #${(v.sourceIds || []).join(", #")}]`).join(" ≠ ");
      li.append(tag, title);
      return li;
    }
    if (entry.kind === "action") {
      const a = entry.data;
      const tag = document.createElement("span");
      tag.className = "hub-tag pii";
      tag.textContent = `ACTION · ${a.severity} · ${a.actionType}`;
      const title = document.createElement("strong");
      title.textContent = a.title;
      const bar = document.createElement("div");
      bar.className = "range-controls";
      bar.style.marginTop = "6px";
      const execBtn = document.createElement("button");
      execBtn.className = "primary";
      execBtn.textContent = "Выполнить действие";
      execBtn.addEventListener("click", async (ev) => {
        ev.stopPropagation();
        await fetch(`/api/hub/actions/${a.id}`, {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Redactor": "local" },
          body: JSON.stringify({ decision: "EXECUTED" }),
        });
        await loadHubBusiness();
      });
      const disBtn = document.createElement("button");
      disBtn.textContent = "Отклонить";
      disBtn.addEventListener("click", async (ev) => {
        ev.stopPropagation();
        await fetch(`/api/hub/actions/${a.id}`, {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Redactor": "local" },
          body: JSON.stringify({ decision: "DISMISSED" }),
        });
        await loadHubBusiness();
      });
      if (a.actionType === "NORWAY_REGISTRY_RISK" && a.payload.sourceId) {
        bar.append(registrySourceButton(a.payload.sourceId, "Открыть досье BRREG"));
      }
      bar.append(execBtn, disBtn);
      li.append(tag, title, bar);
      return li;
    }
    const o = entry.data;
    const tag = document.createElement("span");
    tag.className = "hub-tag op";
    tag.textContent = `${o.objectType} · ${o.status.toUpperCase()}`;
    const title = document.createElement("strong");
    const amt = o.amount ? ` — ${o.amount} ${o.currency}` : "";
    const due = o.dueDate ? ` (срок: ${o.dueDate})` : "";
    title.textContent = `${o.title}${amt}${due}`;
    const lnk = document.createElement("div");
    lnk.style.color = "#93a5c4";
    lnk.textContent = o.links.length
      ? o.links.map((link) => {
          const role = registryRoles[link.relation] || link.relation;
          return link.fromUuid === o.uuid ? role + " → " + link.title : link.title + " → " + role;
        }).join(" · ")
      : "Источников " + o.sourceCount;
    li.append(tag, title, lnk);
    if (o.properties.equityHistory) {
      const history = document.createElement("div");
      history.textContent = "Капитал по годам · " + Object.entries(o.properties.equityHistory)
        .map(([year, value]) => year + "  " + value.amount.toLocaleString("ru-RU") + " " + value.currency)
        .join(" · ");
      if (Object.keys(o.properties.equityHistory).length) li.append(history);
    }
    const objBar = document.createElement("div");
    objBar.className = "range-controls";
    objBar.style.marginTop = "6px";
    if (o.links.some((link) => registryRoles[link.relation]) || o.properties.equityHistory || o.properties.noticeType) {
      const button = document.createElement("button");
      button.textContent = "Связи и источники";
      button.addEventListener("click", () => void showRegistryHistory(o));
      objBar.append(button);
    }
    const editBtn = document.createElement("button");
    editBtn.textContent = "Исправить поле";
    const editForm = document.createElement("div");
    editForm.hidden = true;
    editForm.className = "range-controls";
    editForm.style.marginTop = "6px";
    const amtIn = document.createElement("input");
    amtIn.type = "text"; amtIn.placeholder = "Сумма"; amtIn.value = o.amount != null ? String(o.amount) : "";
    amtIn.style.width = "95px";
    const curIn = document.createElement("input");
    curIn.type = "text"; curIn.placeholder = "Валюта"; curIn.value = o.currency || "";
    curIn.style.width = "64px";
    const dueIn = document.createElement("input");
    dueIn.type = "text"; dueIn.placeholder = "YYYY-MM-DD"; dueIn.value = o.dueDate || "";
    dueIn.style.width = "105px";
    const stIn = document.createElement("input");
    stIn.type = "text"; stIn.placeholder = "Статус"; stIn.value = o.status || "";
    stIn.style.width = "90px";
    const noteIn = document.createElement("input");
    noteIn.type = "text"; noteIn.placeholder = "Основание правки";
    noteIn.style.width = "160px";
    const saveBtn = document.createElement("button");
    saveBtn.className = "primary";
    saveBtn.textContent = "Сохранить";
    saveBtn.addEventListener("click", async (ev) => {
      ev.stopPropagation();
      const updates = {};
      if (amtIn.value.trim() !== "") updates.amount = amtIn.value.trim();
      if (curIn.value.trim() !== "") updates.currency = curIn.value.trim();
      if (dueIn.value.trim() !== "") updates.dueDate = dueIn.value.trim();
      if (stIn.value.trim() !== "") updates.status = stIn.value.trim();
      const r = await fetch(`/api/hub/objects/${encodeURIComponent(o.uuid)}/correct`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Redactor": "local" },
        body: JSON.stringify({ workspaceId: hubActiveWorkspace, updates, note: noteIn.value.trim() }),
      });
      if (r.ok) await loadHubBusiness();
      else {
        const d = await r.json().catch(() => ({}));
        noteIn.value = d.error || "Ошибка сохранения";
      }
    });
    editForm.append(amtIn, curIn, dueIn, stIn, noteIn, saveBtn);
    editBtn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      editForm.hidden = !editForm.hidden;
    });
    objBar.append(editBtn);
    li.append(objBar, editForm);
    return li;
  }, "Бизнес-объекты (Договоры, Счета, Контрагенты, Платежи) появятся автоматически при загрузке документов и таблиц.");
}

async function loadHubLineage() {
  setHubTab("lineage");
  await refreshHubStats();
  const res = await fetch("/api/hub/lineage");
  const { builds = [], edges = [], auditLog = [] } = res.ok ? await res.json() : {};
  const rows = [
    ...builds.map((b) => ({ kind: "build", b })),
    ...edges.slice(0, 25).map((e) => ({ kind: "edge", e })),
    ...auditLog.slice(0, 20).map((a) => ({ kind: "audit", a })),
  ];
  renderHubItems(rows, (r) => {
    const li = document.createElement("li");
    const tag = document.createElement("span");
    if (r.kind === "build") {
      tag.className = `hub-tag ${r.b.status === "SUCCEEDED" ? "op" : "pii"}`;
      tag.textContent = `BUILD #${r.b.id} · ${r.b.status}`;
      const t = document.createElement("strong");
      t.textContent = `${r.b.kind} ← ${r.b.trigger} (${r.b.metrics.durationMs || 0} мс, объектов: ${r.b.metrics.objectsTouched || 0})`;
      li.append(tag, t);
    } else if (r.kind === "edge") {
      tag.className = "hub-tag";
      tag.textContent = `LINEAGE · Build #${r.e.build_id}`;
      const t = document.createElement("span");
      t.textContent = `${r.e.upstream_ref}  ──[${r.e.transform}]──▶  ${r.e.downstream_ref}`;
      li.append(tag, t);
    } else {
      tag.className = "hub-tag";
      tag.textContent = `AUDIT · ${r.a.clearance}`;
      const t = document.createElement("span");
      t.textContent = `${r.a.operation} → ${r.a.target} (${r.a.actor})`;
      li.append(tag, t);
    }
    return li;
  }, "История сборок и трассировка данных пока пуста.");
}

async function refreshVtabs() {
  const res = await fetch("/api/hub/vtabs");
  if (!res.ok) return;
  const { virtualTables = [] } = await res.json();
  $("hubVtabList").textContent = virtualTables.length
    ? "Виртуальные таблицы (доступны в SQL как vtab_<имя>): " +
      virtualTables.map((v) => `vtab_${v.name} [${v.format}: ${v.columns.join(", ")}]`).join(" · ")
    : "Виртуальные таблицы не подключены (можно подключить внешний CSV, TSV, JSONL или SQLite без копирования в БД).";
}

async function loadHubMmdp() {
  setHubTab("mmdp");
  await refreshHubStats();
  await refreshVtabs();
}

for (const btn of document.querySelectorAll("[data-ds]")) {
  btn.addEventListener("click", () => {
    const ds = btn.getAttribute("data-ds");
    const san = isSanitized() ? "1" : "0";
    window.open(`/api/hub/dataset/${ds}?sanitized=${san}&fmt=csv`, "_blank");
  });
}
$("hubAddVtab").addEventListener("click", async () => {
  const name = $("hubVtabName").value.trim(), path = $("hubVtabPath").value.trim();
  if (!name || !path) return;
  const res = await fetch("/api/hub/vtabs", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: JSON.stringify({ name, path }),
  });
  if (res.ok) {
    $("hubVtabName").value = "";
    $("hubVtabPath").value = "";
    await refreshVtabs();
  } else {
    const err = await res.json().catch(() => ({}));
    $("hubSqlOut").textContent = err.error || "Ошибка подключения виртуальной таблицы.";
  }
});
$("hubRunSql").addEventListener("click", async () => {
  const sql = $("hubSqlInput").value.trim();
  if (!sql) return;
  const res = await fetch("/api/hub/sql", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: JSON.stringify({ sql, sanitized: isSanitized(), limit: 150 }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    $("hubSqlOut").textContent = `Ошибка SQL: ${data.error || res.statusText}`;
    return;
  }
  const header = `[${data.clearance} · Строк: ${data.count}]\n` + data.columns.join(" | ");
  const lines = data.rows.map((r) => r.map((v) => (v === null ? "NULL" : String(v))).join(" | "));
  $("hubSqlOut").textContent = [header, "─".repeat(64), ...lines].join("\n");
});

async function loadHubStudio() {
  setHubTab("studio");
  await refreshHubStats();
  const res = await fetch("/api/hub/pipelines");
  const { pipelines = [] } = res.ok ? await res.json() : {};
  $("hubPipeList").textContent = pipelines.length
    ? "Пайплайны: " + pipelines.map((p) => `${p.name} → ${p.target_object_type} (строк: ${p.last_rows})`).join(" · ")
    : "Сохранённых пайплайнов пока нет.";
}

$("hubRunHyper").addEventListener("click", async () => {
  const vtab = $("hubHyperVtab").value.trim();
  if (!vtab) return;
  const res = await fetch("/api/hub/hyperauto", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: JSON.stringify({ vtab, autoRun: true }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    $("hubPipeList").textContent = data.error || "Ошибка HyperAuto.";
    return;
  }
  $("hubHyperVtab").value = "";
  await loadHubStudio();
  $("hubPipeList").textContent += ` | Выполнено: Build #${data.run.buildId}, объектов: ${data.run.objectsUpserted}`;
});

$("simRunBtn").addEventListener("click", async () => {
  const payInv = $("simPayInv").value.trim(), payAmt = Number($("simPayAmt").value || 0);
  const hypo = payInv && payAmt > 0 ? [{ invoice: payInv, amount: payAmt, currency: "RUB" }] : [];
  const res = await fetch("/api/hub/simulate", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: JSON.stringify({
      dateShiftDays: Number($("simDays").value || 0),
      contractLimitDeltaPct: Number($("simLimitPct").value || 0),
      hypotheticalPayments: hypo,
      sanitized: isSanitized(),
    }),
  });
  const s = await res.json().catch(() => ({}));
  if (!res.ok) {
    $("simOut").textContent = s.error || "Ошибка симуляции.";
    return;
  }
  const lines = [
    `Горизонт: ${s.referenceDate} (${s.durationMs} мс в памяти, основная БД не изменена)`,
    `• Неоплачено счетов: ${s.baseline.unpaidCount} → ${s.projected.unpaidCount} (Δ ${s.delta.unpaidCount >= 0 ? "+" : ""}${s.delta.unpaidCount}), сумма: ${s.baseline.unpaidAmount} → ${s.projected.unpaidAmount} (Δ ${s.delta.unpaidAmount})`,
    `• Просрочено (OVERDUE): ${s.baseline.overdueCount} → ${s.projected.overdueCount} (Δ ${s.delta.overdueCount >= 0 ? "+" : ""}${s.delta.overdueCount}), сумма: ${s.baseline.overdueAmount} → ${s.projected.overdueAmount}`,
    `• Открытых разрывов/действий: ${s.baseline.openActionsCount} → ${s.projected.openActionsCount} (закрыто: ${s.resolvedActionsCount}, новых: ${s.newTriggeredActions.length})`,
    ...s.newTriggeredActions.map((a) => `  + [${a.severity}] ${a.actionType}: ${a.title}`),
  ];
  $("simOut").textContent = lines.join("\n");
});

$("ruleSaveBtn").addEventListener("click", async () => {
  const name = $("ruleName").value.trim(), sql = $("ruleSql").value.trim();
  if (!name || !sql) return;
  const res = await fetch("/api/hub/rules", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: JSON.stringify({ name, sql, severity: "HIGH", actionType: "CUSTOM_POLICY_ALERT" }),
  });
  const data = await res.json().catch(() => ({}));
  $("simOut").textContent = res.ok
    ? `Правило «${data.name}» сохранено и применено: срабатываний сейчас — ${data.matchesNow}, всего открытых действий — ${data.totalOpenActions}.`
    : (data.error || "Ошибка сохранения правила.");
  await refreshHubStats();
});
$("hubAddConn").addEventListener("click", async () => {
  const p = $("hubConnPath").value.trim();
  if (!p) return;
  $("hubStats").textContent = `Подключение и синхронизация папки ${p}…`;
  const res = await fetch("/api/hub/connectors", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: JSON.stringify({ path: p }),
  });
  if (res.ok) {
    $("hubConnPath").value = "";
    await refreshConnectors();
    await loadHubGraph(null);
  } else {
    const err = await res.json().catch(() => ({}));
    $("hubStats").textContent = err.error || "Ошибка подключения папки.";
  }
});
$("hubSyncBtn").addEventListener("click", async () => {
  $("hubStats").textContent = "Синхронизация всех подключённых папок…";
  await fetch("/api/hub/sync", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: "{}",
  });
  await refreshConnectors();
  await loadHubGraph(hubFocusEntity);
});
$("hubSanitized").addEventListener("change", () => {
  $("orgResult").replaceChildren();
  clearSyncPanel();
  updateClearanceBadge();
  if (hubSelectedEntity !== null) void openObjectDossier(hubSelectedEntity);
  if (hubMode === "graph") void loadHubGraph(hubFocusEntity);
  else if (hubMode === "business") void loadHubBusiness();
  else if (hubMode === "entities") void loadHubEntities();
  else if (hubMode === "timeline") void loadHubTimeline();
  else if (hubMode === "lineage") void loadHubLineage();
  else if (hubMode === "mmdp") $("hubRunSql").click();
  else if ($("hubQuery").value.trim()) void runHubSearch();
  else void loadHubSources();
});
window.addEventListener("pagehide", (event) => {
  if (state.token && !event.persisted) {
    void fetch(`/api/close/${state.token}`, {
      method: "POST", headers: { "X-Redactor": "local" }, keepalive: true,
    }).catch(() => {});
  }
});

const moduleKey = "salmon:document-fields:v1";
const fieldKinds = [...$("textCategories").querySelectorAll("input")];
let moduleSettings = {engine:"auto", fields:[]};
// Keep the user's phrases out of localStorage and the exported field modules.
let dictionaries = {};
let reviewNameVariants = false;
const dictionaryKind = $("dictionaryKind");
const dictionaryInputs = {terms:$("dictionaryTerms"), exceptions:$("dictionaryExceptions")};
let drafts;
for (const input of fieldKinds) {
  dictionaryKind.add(new Option(input.parentElement.textContent.trim(), input.value));
}

function dictionaryRows(value) {
  return value.split(/\r?\n/).map(s => s.trim()).filter(Boolean);
}

function showDictionary() {
  $("nameVariantSettings").hidden = dictionaryKind.value !== "name";
  const group = drafts[dictionaryKind.value];
  for (const [key, input] of Object.entries(dictionaryInputs)) input.value = group[key];
  updateDictionarySize();
}

function openDictionaries() {
  $("reviewNameVariants").checked = reviewNameVariants;
  drafts = Object.fromEntries(fieldKinds.map(({value}) => [value, {
    terms: dictionaries[value]?.terms.join("\n") || "",
    exceptions: dictionaries[value]?.exceptions.join("\n") || ""
  }]));
  $("dictionaryError").textContent = "";
  showDictionary();
}

function updateDictionarySize() {
  const rows = Object.values(drafts).flatMap(group => Object.values(group).flatMap(dictionaryRows));
  $("dictionaryCount").textContent = "(" + rows.length + ")";
  $("dictionarySize").textContent = rows.length + " / 256 строк · " +
    rows.reduce((n,s) => n + [...s].length,0) + " / 8192 знаков. До 96 знаков в строке.";
}

function readDictionaries() {
  const next = {};
  let count = 0, total = 0;
  for (const [kind, draft] of Object.entries(drafts)) {
    const terms = dictionaryRows(draft.terms);
    const exceptions = dictionaryRows(draft.exceptions);
    if (!(terms.length + exceptions.length)) continue;
    for (const s of [...terms, ...exceptions]) {
      const length = [...s].length;
      total += length;
      count++;
      if (length > 96 || !/[\p{L}\p{N}]/u.test(s) || /[\p{C}\p{Zl}\p{Zp}]/u.test(s)
          || count > 256 || total > 8192) {
        $("dictionaryPanel").open = true;
        dictionaryKind.value = kind;
        showDictionary();
        $("dictionaryError").textContent = "Проверьте лимиты. Каждая строка должна содержать букву или цифру и не иметь управляющих знаков.";
        $("dictionaryError").scrollIntoView({block:"nearest"});
        return null;
      }
    }
    next[kind] = {terms, exceptions};
  }
  return next;
}

dictionaryKind.onchange = showDictionary;
for (const [key,input] of Object.entries(dictionaryInputs)) {
  input.oninput = () => {
    drafts[dictionaryKind.value][key] = input.value;
    $("dictionaryError").textContent = "";
    updateDictionarySize();
  };
}
$("clearDictionary").onclick = () => {
  if (dictionaryKind.value === "name") $("reviewNameVariants").checked = false;
  drafts[dictionaryKind.value] = {terms:"",exceptions:""};
  $("dictionaryError").textContent = "";
  showDictionary();
};


function checkModules(fields) {
  if (!Array.isArray(fields) || fields.length > 32) throw Error("Допускается до 32 полей.");
  return fields.map((field) => {
    if (!field || Object.keys(field).sort().join() !== "enabled,kind,label,mode"
        || typeof field.label !== "string" || field.label.length > 64
        || !/[\p{L}\p{N}]/u.test(field.label) || /[\p{C}\p{Zl}\p{Zp}]/u.test(field.label)
        || !fieldKinds.some((input) => input.value === field.kind)
        || (!["line","code"].includes(field.mode) && !(typeof field.mode === "string" && field.mode.length <= 54 && /^shape:[A9]+(?:[./-][A9]+)*$/.test(field.mode))) || typeof field.enabled !== "boolean") {
      throw Error("Проверьте подписи полей и формат модулей.");
    }
    return {...field, label:field.label.trim().replace(/\s+/gu," ")};
  });
}

try {
  const saved = JSON.parse(localStorage.getItem(moduleKey));
  if (saved && ["local","auto"].includes(saved.engine)) {
    moduleSettings = {engine:saved.engine, fields:checkModules(saved.fields)};
  }
} catch {
  alertMessage("Не удалось восстановить модули. Проверьте профиль поиска.");
}

function updateModuleCount() {
  $("moduleCount").textContent = "(" + $("moduleRows").childElementCount + ")";
  $("addModule").disabled = $("moduleRows").childElementCount >= 32;
}

function addModuleRow(field) {
  const row = document.createElement("div");
  const enabled = document.createElement("input");
  enabled.type = "checkbox";
  enabled.checked = field.enabled;
  enabled.setAttribute("aria-label","Искать поле");
  const label = document.createElement("input");
  label.type = "text";
  label.placeholder = "Номер заявки";
  label.setAttribute("aria-label","Подпись поля");
  label.maxLength = 64;
  label.value = field.label;
  const kind = document.createElement("select");
  kind.setAttribute("aria-label","Категория поля");
  for (const input of fieldKinds) kind.add(new Option(input.parentElement.textContent.trim(),input.value));
  kind.value = field.kind;
  const mode = document.createElement("select");
  mode.setAttribute("aria-label","Длина значения");
  mode.add(new Option("Код","code"));
  mode.add(new Option("До конца строки","line"));
  if (field.mode.startsWith("shape:")) mode.add(new Option("Шаблон " + field.mode.slice(6),field.mode));
  mode.value = field.mode;
  const remove = document.createElement("button");
  remove.textContent = "Убрать";
  remove.onclick = () => { row.remove(); updateModuleCount(); };
  row.append(enabled,label,remove,kind,mode);
  $("moduleRows").append(row);
  updateModuleCount();
}

function readModuleRows() {
  return checkModules([...$("moduleRows").children].map(row => {
    const [enabled,label,,kind,mode] = row.children;
    return {label:label.value, kind:kind.value, mode:mode.value, enabled:enabled.checked};
  }));
}

$("addModule").onclick = () => addModuleRow({label:"",kind:"identifier",mode:"code",enabled:true});
$("importModules").onclick = () => $("moduleFile").click();
$("moduleFile").onchange = async event => {
  const file = event.target.files[0];
  event.target.value = "";
  if (!file) return;
  try {
    if (file.size > 32768) throw Error("Размер пакета превышает 32 КБ.");
    const pack = JSON.parse(await file.text());
    if (pack?.version !== 1 || !Array.isArray(pack.fields)) throw Error("Ожидается пакет Salmon версии 1.");
    const fields = checkModules(pack.fields);
    if (fields.length + $("moduleRows").childElementCount > 32) throw Error("В профиле помещается до 32 полей.");
    fields.forEach(addModuleRow);
    $("moduleMessage").textContent = "Добавлено полей — " + fields.length + ". Нажмите «Применить» для сохранения.";
  } catch (error) {
    $("moduleMessage").textContent = error instanceof SyntaxError ? "Файл содержит ошибку JSON." : error.message;
  }
};
$("exportModules").onclick = () => {
  try {
    const pack = {version:1, fields:readModuleRows()};
    const link = document.createElement("a");
    link.download = "salmon-fields.json";
    link.href = URL.createObjectURL(new Blob([JSON.stringify(pack,null,2)],{type:"application/json"}));
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href),1000);
  } catch (error) {
    $("moduleMessage").textContent = error.message;
  }
};
async function learnSelection(item) {
  if (!item?.active || state.kind === "video" || state.scanning || state.reading) return;
  const token = state.token;
  const box = item.box;
  const kind = item.kind || "identifier";
  const message = $("learnStatus");
  if (!profile.has(kind)) {
    message.textContent = "Включите категорию поля в профиле поиска.";
    return;
  }
  state.reading = true;
  message.textContent = "Проверяю шаблон поля…";
  renderMasks();
  try {
    const response = await post(`/api/learn/${token}/${item.page}`, {box, kind});
    const {field, tests} = await response.json();
    if (state.token !== token || !state.findings.includes(item) || !item.active || item.box !== box) {
      message.textContent = "Маска изменилась. Повторите обучение.";
      return;
    }
    const same = f => f.label.toLowerCase() === field.label.toLowerCase() && f.mode === field.mode;
    const old = moduleSettings.fields.find(same);
    if (old) {
      message.textContent = old.enabled ? "Такой шаблон уже подключён." : "Этот шаблон выключен в профиле поиска.";
      return;
    }
    const fields = checkModules([...moduleSettings.fields,field]);
    const next = {...moduleSettings,fields};
    localStorage.setItem(moduleKey, JSON.stringify(next));
    moduleSettings = next;
    message.textContent = "Подключён модуль «" + field.label + "». Пройдено проверок — " + tests + ".";
    for (const part of state.review) {
      if (state.token !== token) break;
      const scanResult = await post(`/api/scan/${token}/${part.number}`, {
        model:false, categories:[kind], modules:[field],
      });
      const result = await scanResult.json();
      for (const candidate of result.findings) {
        if (candidate.source !== "Модуль · " + field.label) continue;
        const [x0,y0,x1,y1] = candidate.box;
        const inSelection = part.number === item.page &&
          box[0] <= (x0+x1)/2 && (x0+x1)/2 <= box[2] &&
          box[1] <= (y0+y1)/2 && (y0+y1)/2 <= box[3];
        if (!inSelection && !state.findings.some(existing => existing.original === findingKey(candidate))) {
          addFinding(candidate);
        }
      }
    }
  } catch (error) {
    message.textContent = error.message;
  } finally {
    state.reading = false;
    renderMasks();
  }
}
$("learnMask").onclick = () => learnSelection(state.selected);

$("rejectModule").onclick = () => {
  const item = state.selected;
  if (!item?.learnedMode || item.active) return;
  const fields = moduleSettings.fields.map(field =>
    field.mode === item.learnedMode && field.kind === item.kind && item.source === "Модуль · " + field.label
      ? {...field, enabled:false} : field);
  const next = {...moduleSettings, fields};
  try {
    localStorage.setItem(moduleKey,JSON.stringify(next));
    moduleSettings = next;
    $("learnStatus").textContent = "Шаблон отключён. Остальные маски на странице можно проверить вручную.";
    $("rejectModule").hidden = true;
  } catch {
    $("learnStatus").textContent = "Не удалось сохранить изменение.";
  }
};
for (const input of fieldKinds) {
  $("manualCategory").add(new Option(input.parentElement.textContent.trim(),input.value));
}
$("manualCategory").onchange = () => {
  if (state.selected && !state.selected.source) state.selected.layoutKind = $("manualCategory").value;
};
const layoutKey = "salmon:pdf-layouts:v2";
let pdfSettings = {fast:false,layouts:[]};
let draftLayouts = [];
let draftPending = [];
try {
  const saved = JSON.parse(localStorage.getItem(layoutKey));
  if (Array.isArray(saved?.layouts)) pdfSettings = saved;
} catch {
  alertMessage("Проверьте сохранённые шаблоны PDF.");
}

let layoutRevision = 0;
async function showGroups(revision) {
  if (!draftLayouts.length) return;
  try {
    const response = await post("/api/check-layout",draftLayouts);
    const {groups} = await response.json();
    if (revision !== layoutRevision || !groups) return;
    $("layoutCount").textContent += " · групп " + groups.length;
    for (const label of $("layoutList").querySelectorAll("[data-layout-id]")) {
      const index = groups.findIndex(ids => ids.includes(label.dataset.layoutId));
      if (index >= 0 && groups[index].length > 1) label.append(" · группа " + (index+1));
    }
  } catch {
    // Group labels are optional while editing an offline profile.
  }
}

function showLayouts() {
  $("layoutCount").textContent = "(" + draftLayouts.length + ")";
  $("layoutList").replaceChildren();
  draftLayouts.forEach((layout,index) => {
    const row = document.createElement("div");
    row.className = "range-controls";
    const enabled = document.createElement("input");
    enabled.type = "checkbox";
    enabled.checked = layout.enabled;
    enabled.onchange = () => {layout.enabled = enabled.checked; showLayouts();};
    const label = document.createElement("label");
    label.dataset.layoutId = layout.id;
    const columns = layout.rules.filter(rule => rule.column).length;
    label.append(enabled, " " + (fieldNames[layout.rules[0].field] || layout.id.slice(0,6)) + " · полей " + layout.rules.length + " · столбцов " + columns);
    const remove = document.createElement("button");
    remove.textContent = "Убрать";
    remove.onclick = () => {draftLayouts.splice(index,1);showLayouts();};
    row.append(label,remove);
    const record = layoutStats[layout.id];
    if (record) {
      const summary = document.createElement("small");
      const checked = record.good + record.bad;
      summary.textContent = "Принято " + record.good + " из " + checked +
        " · " + record.ms.toFixed(3) + " мс · запусков " + record.runs;
      row.append(summary);
    }
    $("layoutList").append(row);
  });
  for (const item of draftPending) {
    const row = document.createElement("div");
    row.className = "range-controls";
    const remove = document.createElement("button");
    remove.textContent = "Убрать";
    remove.onclick = () => {draftPending = draftPending.filter(p => p !== item); showLayouts();};
    row.append("Проверка " + item.layout.id.slice(0,6) + " · " + (item.docs.length-1) + " из 2",remove);
    $("layoutList").append(row);
  }
  $("linkReport").replaceChildren();
  showGroups(++layoutRevision);
}

async function mergeLayouts(current, additions) {
  const merged = new Map(current.map(layout => [layout.id,layout]));
  for (const layout of additions) {
    const existing = merged.get(layout.id);
    if (!existing) merged.set(layout.id,layout);
    else if (JSON.stringify([existing.rules,existing.anchors]) !== JSON.stringify([layout.rules,layout.anchors])) {
      throw Error("Один идентификатор присвоен разным шаблонам.");
    }
  }
  const response = await post("/api/check-layout", [...merged.values()]);
  return (await response.json()).layouts;
}

const fieldNames = {history:"История организации",name:"Имя или организация",address:"Адрес",date:"Дата",amount:"Сумма",iban:"IBAN",client:"Код клиента"};
$("linkLayouts").onclick = () => $("linkFiles").click();
$("linkFiles").onchange = async event => {
  const files = Array.from(event.target.files);
  event.target.value = "";
  if (!files.length) return;
  const report = $("linkReport");
  const revision = layoutRevision;
  try {
    if (files.length < 2 || files.length > 40) throw Error("Выберите от 2 до 40 PDF.");
    const layouts = draftLayouts.filter(l => l.enabled && l.rules[0].field);
    const fields = layouts.map(l => l.rules[0].field);
    if (!fields.includes("name") || !fields.some(f => ["client","address","iban"].includes(f)))
      throw Error("Включите модуль имени и хотя бы один модуль адреса, кода клиента или IBAN.");
    if ($("trackOrgDocs").checked && !$("useOrgHistory").checked)
      throw Error("Для повторной проверки включите историю организаций.");
    const header = new TextEncoder().encode(JSON.stringify({layouts,sizes:files.map(f => f.size),track:$("trackOrgDocs").checked,labels:$("trackOrgDocs").checked ? files.map(f=>f.name) : undefined}));
    const prefix = new DataView(new ArrayBuffer(4));
    prefix.setUint32(0,header.length);
    const batch = new File([prefix,header,...files],"batch.bin");
    if (batch.size > 32*1024*1024) throw Error("Общий размер пакета больше 32 МБ.");
    report.textContent = "Сравниваю документы…";
    $("linkLayouts").disabled = true;
    const response = await post($("useOrgHistory").checked ? "/api/hub/organizations/compare" : "/api/link-layouts",batch);
    const {links} = await response.json();
    if (revision !== layoutRevision) return;
    report.textContent = "Возможных связей — " + links.length;
    for (const link of links) {
      const row = document.createElement("p");
      row.textContent = files[link.left].name + " ↔ " + files[link.right].name + " · " +
        link.evidence.map(f => fieldNames[f]).join(", ") + (link.review ? " · сверьте реквизиты" : "");
      report.append(row);
    }
  } catch (error) {
    report.textContent = error.message;
  } finally {
    $("linkLayouts").disabled = false;
  }
};

$("discoverLayouts").onclick = () => $("discoveryFile").click();
$("discoveryFile").onchange = async event => {
  const file = event.target.files[0];
  event.target.value = "";
  if (!file) return;
  const revision = layoutRevision;
  const report = $("discoveryReport");
  const button = $("discoverLayouts");
  button.disabled = true;
  report.textContent = "Определяю типы форм и проверяю модули…";
  try {
    const response = await post("/api/discover-layouts",file);
    const {layouts,reports} = await response.json();
    const merged = await mergeLayouts(draftLayouts,layouts);
    if (revision !== layoutRevision) throw Error("Профиль изменился. Повторите проверку.");
    const count = merged.length - draftLayouts.length;
    draftLayouts = merged;
    showLayouts();
    report.textContent = reports.map(r => (fieldNames[r.format] || r.format) + " · " + (r.passed ? "прошёл" : "отклонён") +
      " · обучение " + r.train + " · проверка " + (r.positive+r.negative) + " · ошибок " + r.errors).join(". ") +
      ". Новых модулей в профиле — " + count + (count ? ". Нажмите «Применить»." : ".");
  } catch (error) {
    report.textContent = error.message;
  } finally {
    button.disabled = false;
  }
};

$("loadLayouts").onclick = () => $("layoutFile").click();
$("layoutFile").onchange = async event => {
  const file = event.target.files[0];
  event.target.value = "";
  if (!file) return;
  try {
    if (file.size>163840) throw Error("Пакет превышает 160 КБ.");
    const pack = JSON.parse(await file.text());
    if (pack.version !== 2 || !Array.isArray(pack.layouts)) throw Error("Нужен пакет шаблонов PDF версии 2.");
    const merged = await mergeLayouts(draftLayouts,pack.layouts);
    if (!$("profileDialog").open) return;
    draftLayouts = merged;
    showLayouts();
    $("moduleMessage").textContent = "Для сохранения нажмите «Применить».";
  } catch(error) {
    $("moduleMessage").textContent = error.message;
  }
};
$("saveLayouts").onclick = () => {
  const link = document.createElement("a");
  link.download = "salmon-layouts.json";
  const data = JSON.stringify({version:2,layouts:draftLayouts});
  link.href = URL.createObjectURL(new Blob([data],{type:"application/json"}));
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href),1000);
};

$("teachLayout").onclick = async () => {
  const masks = state.findings.filter(item => item.active && inProfile(item) && (!item.source || item.corrected))
    .map(item => ({box:item.box, page:item.page, kind:item.layoutKind || item.kind || "identifier"}));
  const status = $("learnStatus");
  if (!masks.length) {
    status.textContent = "Добавьте маски или уточните границы найденных полей.";
    return;
  }
  state.reading = true;
  renderMasks();
  status.textContent = "Проверяю маски на страницах образца…";
  try {
    const response = await post("/api/learn-layout/"+state.token,masks);
    const {layouts} = await response.json();
    const merged = await mergeLayouts(pdfSettings.layouts,layouts);
    const next = {...pdfSettings,layouts:merged};
    localStorage.setItem(layoutKey,JSON.stringify(next));
    pdfSettings = next;
    status.textContent = "Проверено шаблонов страниц — " + layouts.length + ". Настройки доступны в профиле поиска.";
    state.review.forEach(part => {part.stage="queued";});
    await scan();
  } catch(error) {
    status.textContent = error.message;
  } finally {
    state.reading = false;
    renderMasks();
  }
};
const statisticsKey = "salmon:layout-performance:v1";
let layoutStats = {};
try {
  const stored = JSON.parse(localStorage.getItem(statisticsKey));
  if (stored && typeof stored === "object" && !Array.isArray(stored)) layoutStats = stored;
} catch {
  alertMessage("Не удалось загрузить статистику шаблонов.");
}

function trackLayoutTime(samples) {
  for (const [id,elapsed] of Object.entries(samples)) {
    const record = layoutStats[id] ??= {good:0,bad:0,runs:0,ms:0};
    record.ms += (elapsed-record.ms)/++record.runs;
  }
  try {
    localStorage.setItem(statisticsKey,JSON.stringify(layoutStats));
  } catch {
    $("learnStatus").textContent = "Статистика доступна только до закрытия вкладки.";
  }
}

function newLayoutMasks() {
  return state.findings.filter(item => item.page === state.page && item.active && !item.source &&
    !item.layoutReviewed && inProfile(item));
}

function layoutFindings() {
  return state.findings.filter(item => item.page === state.page && item.layoutId && inProfile(item)
    && pdfSettings.layouts.some(layout => layout.enabled && layout.id === item.layoutId));
}

$("reviewLayout").onclick = async () => {
  const page = state.page;
  const review = state.review[page];
  if (!review || review.layoutReviewed || state.reading || state.scanning) return;
  const items = layoutFindings();
  const additions = newLayoutMasks();
  if (!items.length && !additions.length) return;
  const status = $("learnStatus");
  state.reading = true;
  renderMasks();
  try {
    const stats = structuredClone(layoutStats);
    const revisions = new Set();
    for (const item of items) {
      const record = stats[item.layoutId] ??= {good:0,bad:0,runs:0,ms:0};
      if (item.active && !item.corrected) record.good++;
      else record.bad++;
      if (item.corrected && item.active) revisions.add(item.layoutId);
    }
    let layouts = structuredClone(pdfSettings.layouts);
    let pending = structuredClone(pdfSettings.pending || []);
    let updates = 0;
    let failed = 0;
    if (additions.length) revisions.add(null);
    for (const id of revisions) {
      const selected = id ? items.filter(item => item.layoutId === id && item.active) : additions;
      const masks = selected.map(item => ({page,box:item.box,kind:item.layoutKind || item.kind || "identifier"}));
      try {
        const queue = pending.filter(row => row.parent === id);
        const response = await post("/api/learn-layout/"+state.token,{masks,pending:queue.map(row => row.layout)});
        const {candidate,document:doc,content,checked} = await response.json();
        if (candidate && candidate.id !== id && !layouts.some(layout => layout.id === candidate.id)) {
          if (pending.length >= 12) throw Error("Очередь заполнена");
          pending.push({parent:id,layout:candidate,docs:[doc],pages:[content]});
        }
        for (const row of queue) {
          const key = row.layout.id;
          if (!(key in checked) || row.docs.includes(doc) || row.pages.includes(content)) continue;
          if (!checked[key]) {
            pending = pending.filter(item => item !== row);
            failed++;
            continue;
          }
          row.docs.push(doc);
          row.pages.push(content);
          if (row.docs.length < 3) continue;
          layouts = await mergeLayouts(layouts,[row.layout]);
          if (id) layouts.find(layout => layout.id === id).enabled = false;
          pending = pending.filter(item => item !== row);
          updates++;
        }
      } catch {
        failed++;
      }
    }
    const next = {...pdfSettings,layouts,pending};
    localStorage.setItem(layoutKey,JSON.stringify(next));
    pdfSettings = next;
    layoutStats = stats;
    review.layoutReviewed = true;
    for (const item of additions) item.layoutReviewed = true;
    localStorage.setItem(statisticsKey,JSON.stringify(stats));
    status.textContent = "Проверено масок — " + (items.length + additions.length) + ". Подключено — " + updates +
      ". На проверке — " + pending.length + (pending.length ? ". Подтверждайте такие же поля в других PDF. Прогресс в профиле" : "") +
      (failed ? ". Не удалось обновить — " + failed + ". Сохранены прежние версии." : ".");
  } catch (error) {
    status.textContent = error.message;
  } finally {
    state.reading = false;
    renderMasks();
  }
};
