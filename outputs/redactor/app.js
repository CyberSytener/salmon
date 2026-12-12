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
  review: [], editing: null, history: [],
};
const formats = { pdf: "PDF", photo: "PNG", video: "MP4" };
const profileOptions = [...$("profileDialog").querySelectorAll('input[type="checkbox"]')];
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

async function refreshModelStatus() {
  const label = $("modelStatus");
  try {
    const response = await fetch("/api/model");
    if (!response.ok) throw new Error();
    const { available } = await response.json();
    label.dataset.state = available ? "ready" : "unavailable";
    label.textContent = available ? "DeepSeek доступен" : "DeepSeek недоступен";
  } catch {
    label.dataset.state = "unavailable";
    label.textContent = "Статус DeepSeek неизвестен";
  }
}

async function post(path, body = {}) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "X-Redactor": "local" },
    body: body instanceof File ? body : JSON.stringify(body),
  });
  if (!response.ok) {
    const message = await response.json().then((value) => value.error).catch(() => "");
    throw new Error(message || "Не удалось связаться с локальным приложением.");
  }
  return response;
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
  $("download").disabled = state.scanning || state.exporting || state.loading;
  $("openProfile").disabled = state.scanning || state.exporting || state.loading;
  $("editMask").disabled = !state.selected || state.selected.page !== state.page || !!state.editing;
  $("undo").disabled = !state.history.length;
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
    const src = `/api/page/${state.token}/${number}`;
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
  checkbox.addEventListener("change", () => {
    const before = item.active;
    item.active = checkbox.checked;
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
    value.textContent = item.text;
    value.hidden = !$("showValues").checked;
    view.append(value);
    if (inProfile(item)) $("valuesOption").hidden = false;
  }
  const meta = document.createElement("small");
  const details = [position, item.source];
  meta.textContent = details.filter(Boolean).join(" · ");
  if (meta.textContent) view.append(meta);
  view.addEventListener("click", () => selectFinding(item));
  element.append(checkbox, view);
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
    const found = state.findings.filter((item) => item.source && inProfile(item)).length;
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
  const searchesText = categories.some((kind) => !objectCategories.has(kind));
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
      updateSearch();
      const reasons = [];
      try {
        const response = await post(`/api/scan/${token}/${part.number}`, { model, categories });
        const result = await response.json();
        if (state.token !== token) return;
        if (result.ocrFailed) reasons.push("Часть текста не удалось распознать.");
        if (result.detectorFailed) reasons.push("Детекторы лиц и номеров недоступны.");
        if (result.model === "unavailable") {
          reasons.push("DeepSeek не завершил поиск.");
          model = false;
          void refreshModelStatus();
        } else if (result.model === "partial") {
          reasons.push("Часть ответа DeepSeek не удалось сопоставить с текстом.");
        } else if (searchesText && !model) {
          reasons.push("Контекстный поиск пропущен после сбоя DeepSeek.");
        }
        for (const item of result.findings) {
          const key = findingKey(item);
          if (seen.has(key)) continue;
          seen.add(key);
          addFinding(item);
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
  return JSON.stringify([item.page, item.kind, item.box, item.keys?.[0]]);
}

function applyProfile() {
  if (state.scanning || state.exporting || state.loading) return;
  const before = fileCategories().filter((kind) => profile.has(kind));
  profile = new Set(profileOptions.filter((input) => input.checked).map((input) => input.value));
  try {
    localStorage.setItem(profileStorageKey, JSON.stringify([...profile]));
  } catch {
    // Keep the selection in the current tab.
  }
  $("profileDialog").close();
  if (!state.token) return;
  const after = fileCategories().filter((kind) => profile.has(kind));
  if (before.join() === after.join()) return;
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
  if (!file || state.loading || state.exporting) return;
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
      scanning: false, drag: null, drawing: false,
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

function setDrawing(drawing, editing = null) {
  state.drawing = drawing;
  state.editing = editing;
  state.drag = null;
  $("draw").setAttribute("aria-pressed", drawing);
  $("draw").textContent = editing ? "Отменить разметку" : "Нарисовать маску";
  page.classList.toggle("drawing", drawing);
  $("effectOption").hidden = !drawing || !!editing || state.kind === "pdf";
  $("trim").hidden = !drawing || !!editing || state.kind !== "video";
  $("editHint").hidden = !editing;
  if (editing) {
    $("editHint").textContent = state.kind === "video"
      ? "Обведите объект на текущем кадре. Остальные ключевые кадры сохранятся."
      : "Обведите область заново, чтобы изменить границы маски.";
  }
  renderMasks();
}

function replaceBounds(item, box, time) {
  const before = { box: item.box, keys: item.keys, polygon: item.polygon };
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
    delete item.polygon;
  }
  state.history.push(() => Object.assign(item, before));
  alertMessage();
  setDrawing(false);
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
    return { page, box };
  });
  if (state.scanning || state.loading || state.exporting) return;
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
$("openProfile").addEventListener("click", () => {
  for (const input of profileOptions) input.checked = profile.has(input.value);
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
  if (!pending && !empty) return void download();
  const summary = [];
  if (pending) summary.push("В файле есть участки, где автоматический поиск завершился частично.");
  if (empty) summary.push("Выбранных масок нет. Содержимое останется видимым.");
  $("exportSummary").textContent = summary.join(" ");
  $("exportReview").showModal();
});
$("backToReview").addEventListener("click", () => {
  $("exportReview").close();
  $("issues").querySelector("button")?.focus();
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

const _nativeFetch = window.fetch.bind(window);
window.fetch = (input, init = {}) => {
  const url = typeof input === "string" ? input : input?.url || "";
  if (hubActiveToken && url.startsWith("/api/hub/")) {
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
    graph: "hubTabGraph", business: "hubTabBusiness", entities: "hubTabEntities",
    timeline: "hubTabTimeline", lineage: "hubTabLineage", studio: "hubTabStudio",
    mmdp: "hubTabMmdp", sources: "hubTabSources", security: "hubTabSecurity",
  };
  for (const [key, id] of Object.entries(tabs)) {
    $(id).setAttribute("aria-pressed", String(key === mode));
  }
  $("hubGraphWrap").hidden = mode !== "graph";
  $("hubMmdpWrap").hidden = mode !== "mmdp";
  $("hubMmdpWrap").style.display = mode === "mmdp" ? "flex" : "none";
  $("hubStudioWrap").hidden = mode !== "studio";
  $("hubStudioWrap").style.display = mode === "studio" ? "flex" : "none";
  $("hubSecurityWrap").hidden = mode !== "security";
  $("hubSecurityWrap").style.display = mode === "security" ? "flex" : "none";
  $("hubList").hidden = mode === "graph" || mode === "mmdp" || mode === "studio" || mode === "security";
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
  const res = await fetch(`/api/hub/graph?sanitized=${san}${focusParam}`);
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
  sub.textContent = `${src.kind.toUpperCase()} · ${src.title} · SHA256 ${src.sha256.slice(0, 14)}…`;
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
  const res = await fetch("/api/hub/sources");
  const { sources = [] } = res.ok ? await res.json() : {};
  renderHubItems(sources, (src) => {
    const li = document.createElement("li");
    const tag = document.createElement("span");
    tag.className = "hub-tag";
    tag.textContent = `${src.kind.toUpperCase()} · #${src.id}`;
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
  const res = await fetch(`/api/hub/entities?sanitized=${sanitized}`);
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
  const res = await fetch(`/api/hub/timeline?sanitized=${sanitized}`);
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
    body: JSON.stringify({ query, sanitized: isSanitized(), limit: 25 }),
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
    body: JSON.stringify({ question, sanitized: isSanitized(), model: true }),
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
  $("hubStats").textContent = `Инжест в онтологию (0 / ${items.length})…`;
  let done = 0;
  for (const file of items) {
    await fetch("/api/hub/ingest", {
      method: "POST",
      headers: { "X-Redactor": "local", "X-Filename": encodeURIComponent(file.name) },
      body: file,
    });
    done += 1;
    $("hubStats").textContent = `Инжест в онтологию (${done} / ${items.length})…`;
  }
  $("hubFiles").value = "";
  await loadHubGraph(hubFocusEntity);
}

$("openHub").addEventListener("click", () => {
  $("hubDialog").showModal();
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
  const question = $("hubQuery").value.trim() || "Сделай аналитическую сводку по найденным объектам и рискам";
  const box = $("hubAipBox");
  box.hidden = false;
  box.textContent = "Формирование DECLASSIFIED-промпта (0% ПДн) для внешнего ИИ…";
  const res = await fetch("/api/hub/cloud-bridge", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Redactor": "local" },
    body: JSON.stringify({ question }),
  });
  if (!res.ok) {
    box.textContent = "Не удалось подготовить Cloud Bridge промпт.";
    return;
  }
  const data = await res.json();
  try { await navigator.clipboard.writeText(data.safePrompt); } catch {}
  box.textContent = `[SAFE CLOUD BRIDGE · СКОПИРОВАНО В БУФЕР · Цитат: ${data.citations}]\n${data.safePrompt}`;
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
    await loadHubGraph(null);
  } else {
    $("hubStats").textContent = data.error || "Ошибка загрузки госданных Норвегии.";
  }
});
$("hubResetFocus").addEventListener("click", () => void loadHubGraph(null));
$("hubQuery").addEventListener("keydown", (e) => {
  if (e.key === "Enter") void (e.ctrlKey || e.metaKey ? runHubAsk() : runHubSearch());
});
$("hubTabGraph").addEventListener("click", () => void loadHubGraph(hubFocusEntity));
$("hubTabBusiness").addEventListener("click", () => void loadHubBusiness());
$("hubTabEntities").addEventListener("click", () => void loadHubEntities());
$("hubTabTimeline").addEventListener("click", () => void loadHubTimeline());
$("hubTabLineage").addEventListener("click", () => void loadHubLineage());
$("hubTabStudio").addEventListener("click", () => void loadHubStudio());
$("hubTabMmdp").addEventListener("click", () => void loadHubMmdp());
$("hubTabSources").addEventListener("click", () => void loadHubSources());
$("hubTabSecurity").addEventListener("click", () => void loadHubSecurity());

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
  $("secVaultStatus").textContent =
    `Активная роль: ${p.role} (${p.actor}, допуск: ${p.maxClearance}) · Шифр: ${v.cipher} (${v.backend}) · ` +
    `Режим ключа: ${v.keyMode.toUpperCase()} · Статус ключа в ОЗУ: ${v.locked ? "ЗАБЛОКИРОВАН (LOCKED)" : "АКТИВЕН (UNLOCKED)"}`;
  $("secAnonRole").value = data.anonymousRole || "ADMIN";
  const tokenLines = (data.tokens || []).map(
    (t) => `#${t.id} [${t.active ? "ACTIVE" : "REVOKED"}] ${t.role} (${t.maxClearance}) — ${t.label}`
  );
  $("secOut").textContent =
    (flashMsg ? `${flashMsg}\n\n` : "") +
    (tokenLines.length ? `Выпущенные токены (SHA-256):\n${tokenLines.join("\n")}` : "Активных выпущенных токенов пока нет (или роль не имеет права rbac:manage).");
}

$("secApplyToken").addEventListener("click", () => {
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

async function loadHubBusiness() {
  setHubTab("business");
  await refreshHubStats();
  const san = isSanitized() ? "1" : "0";
  const [actRes, objRes, metRes] = await Promise.all([
    fetch(`/api/hub/actions?status=OPEN&sanitized=${san}`),
    fetch(`/api/hub/objects?sanitized=${san}`),
    fetch("/api/hub/metrics"),
  ]);
  const { actions = [] } = actRes.ok ? await actRes.json() : {};
  const { objects = [] } = objRes.ok ? await objRes.json() : {};
  const metrics = metRes.ok ? await metRes.json() : null;
  const combined = [];
  if (metrics) {
    combined.push({ kind: "kpi", metrics });
  }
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
        `Подтверждено источников (VERIFIED): ${q.verifiedSources}/${q.totalSources} (OCR OK: ${(q.ocrSuccessRate * 100).toFixed(0)}%)`;
      li.append(head);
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
      ? `Связи: ${o.links.map((l) => `${l.relation} → ${l.title}`).join(" · ")}`
      : `UUID: ${o.uuid.slice(0, 12)}… · Источников: ${o.sourceCount}`;
    li.append(tag, title, lnk);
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
