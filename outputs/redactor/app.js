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
  void openFile(event.dataTransfer.files[0]);
});
window.addEventListener("pagehide", (event) => {
  if (state.token && !event.persisted) {
    void fetch(`/api/close/${state.token}`, {
      method: "POST", headers: { "X-Redactor": "local" }, keepalive: true,
    }).catch(() => {});
  }
});
