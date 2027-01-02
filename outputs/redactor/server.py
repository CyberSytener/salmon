import io
from hashlib import sha256
import json
import math
import os
import re
import secrets
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import RLock
from urllib.error import URLError
from urllib.parse import parse_qs, unquote, urlsplit
from urllib.request import ProxyHandler, Request, build_opener

import pymupdf
from PIL import Image, ImageDraw

import hub
from resource_dispatch import LOAD, POOL
import handwriting
import form_fields
import document_modules
import phrase_index
import indirect
import layout_modules
import discovery
import form_learning
import org_memory
import media
from model_contract import SYSTEM_PROMPT
import evidence_contract
import norway_open_data
import pdf_verify
import perf_metrics
import saap_hooks
import salmon_packs
import security


HERE = Path(__file__).resolve().parent
def _default_tessdata():
    env_dir = os.environ.get("REDACTOR_TESSDATA")
    if env_dir:
        return Path(env_dir).resolve()
    local = (media.WORK / "tessdata").resolve()
    if local.is_dir():
        return local
    for candidate in (
        Path("/usr/share/tesseract-ocr/5/tessdata"),
        Path("/usr/share/tesseract-ocr/4.00/tessdata"),
        Path("/usr/share/tessdata"),
    ):
        if candidate.is_dir():
            return candidate
    return local


TESSDATA = _default_tessdata()
HOST = "127.0.0.1"
PORT = int(os.environ.get("REDACTOR_PORT", "8770"))
MODEL_PORT = int(os.environ.get("REDACTOR_MODEL_PORT", "8769"))
MODEL_URL = f"http://{HOST}:{MODEL_PORT}/v1"
MODEL_KEY = os.environ.get("REDACTOR_MODEL_KEY", "")
MODEL_TIMEOUT = int(os.environ.get("REDACTOR_MODEL_TIMEOUT", "45"))
MAX_BYTES = 32 * 1024 * 1024
MAX_PAGES = 40
DOCUMENT_LIFETIME = 30 * 60
DOCUMENTS = {}
LOCK = RLock()  # PyMuPDF calls must not run concurrently in one process.
DOCUMENT_LOCK = RLock()
LOCAL_HTTP = build_opener(ProxyHandler({}))

LABELS = {
    "name": "ФИО",
    "address": "Адрес",
    "contact": "Контакт",
    "identifier": "Номер документа / ID",
    "financial": "Финансовые данные",
    "secret": "Секрет",
    "other": "Чувствительные данные",
}
TEXT_CATEGORIES = frozenset(LABELS)
SCAN_CATEGORIES = TEXT_CATEGORIES | media.OBJECT_CATEGORIES
EMAIL = re.compile(r"(?<![\w.])[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
EMAIL_LABEL = re.compile(r"e-?mail:", re.IGNORECASE)
SPACED_EMAIL = re.compile(
    r"(?<![\w.])[\w.+-]{1,64}[ \t]{0,3}(?:[@＠]|\[at\]|\(at\))[ \t]{0,3}"
    r"[\w-]{1,63}(?:[ \t]{0,2}[.．][ \t]{0,2}[\w-]{1,63}){1,5}\b", re.I)
OCR_PHONE = re.compile(
    r"(?i)(?<!\w)(?:тел(?:ефон)?\.?|phone|mobile|telefon|tlf\.?)\s*[:=]?\s*"
    r"(\+?[0-9OoОоIl][0-9OoОоIl ().-]{6,20}[0-9OoОоIl])(?!\w)")
STREET_PREFIX = re.compile(r"(?i)(?:^|(?<=\s))(?:ул\.|улица|пер\.|переулок|пр-?т\.?|проспект|ш\.|шоссе|наб\.|б-р)\s+$")


def valid_luhn(text):
    digits = [int(ch) for ch in text if ch.isdigit()]
    if not 13 <= len(digits) <= 19 or len(set(digits)) == 1:
        return False
    # Restrict to major payment card IIN ranges (Visa 4, MC 51-55/2221-2720, Amex 34/37, Mir 2200-2204, Discover/UnionPay 6).
    prefix2, prefix4 = int("".join(map(str, digits[:2]))), int("".join(map(str, digits[:4])))
    if not (digits[0] in (4, 6) or prefix2 in (34, 37) or 51 <= prefix2 <= 55
            or 2200 <= prefix4 <= 2204 or 2221 <= prefix4 <= 2720):
        return False
    total = 0
    for idx, digit in enumerate(reversed(digits)):
        if idx % 2 == 1:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return total % 10 == 0


def valid_iban(text):
    return layout_modules.valid_value("iban",text)


def valid_snils(text):
    digits = [int(ch) for ch in text if ch.isdigit()]
    if len(digits) != 11 or len(set(digits[:9])) == 1:
        return False
    num9 = int("".join(map(str, digits[:9])))
    if num9 <= 1001998:
        return False
    total = sum(digits[i] * (9 - i) for i in range(9))
    check = 0 if total in (100, 101) else (total % 101)
    if check == 100:
        check = 0
    return check == digits[9] * 10 + digits[10]


RULES = [
    ("contact", re.compile(
        r"(?<!\w)(?:\+\d[\d ().-]{7,19}\d|\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4}|8[ (.-]*\d{3}[ ).-]+\d{3}[ .-]\d{2}[ .-]\d{2})(?!\d)"
    )),
    ("secret", re.compile(r"(?i)(?:пароль|password|api[_ -]?key|access[_ -]?token|secret[_ -]?key|токен)\s*[:=]\s*([^\s,;]+)")),
    ("secret", re.compile(
        r"(?<!\w)(?:sk-(?:live|test|proj)-[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|"
        r"eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,})(?![\w-])"
    )),
    ("financial", re.compile(r"(?<!\w)[A-Z]{2}\d{2}(?:[ -]?[A-Z0-9]{4}){2,7}(?:[ -]?[A-Z0-9]{1,3})?(?!\w)"), valid_iban),
    ("financial", re.compile(r"(?<!\d)(?:(?:\d{4}[ -]){3}\d{1,4}|\d{4}[ -]\d{6}[ -]\d{5}|\d{16})(?!\d)"), valid_luhn),
    ("identifier", re.compile(r"(?<!\d)\d{3}-\d{3}-\d{3}[ ]\d{2}(?!\d)"), valid_snils),
    ("identifier", re.compile(
        r"(?i)(?:документ\s+клиента|паспорт(?:\s+клиента|\s+гражданина|\s+рф)?|номер\s+паспорта|"
        r"identitetsnummer|fødselsnummer|passport(?:\s+no\.?|\s+number)?|client\s+document)\s*(?:[:=#-]|\s)\s*"
        r"([A-Z]{2}\d{5,12}|\d{2}[ ]\d{2}[ ]\d{6}|\d{11})(?!\w)"
    )),
]
MODEL_SCHEMA = {
    "type": "object",
    "properties": {
        "matches": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "line": {"type": "integer"},
                    "quote": {"type": "string"},
                    "kind": {"enum": list(LABELS)},
                },
                "required": ["line", "quote", "kind"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["matches"],
    "additionalProperties": False,
}


def _norm_ws(workspace_id):
    return (str(workspace_id).strip().lower() if workspace_id is not None else "") or "default"


def new_document(data, workspace_id="default"):
    ws_id = _norm_ws(workspace_id)
    if data.startswith(b"%PDF-"):
        if len(data) > MAX_BYTES:
            raise ValueError("Допустим PDF до 32 МБ.")
        with LOCK, pymupdf.open(stream=data, filetype="pdf") as pdf:
            if pdf.needs_pass:
                raise ValueError("Снимите пароль с PDF перед загрузкой.")
            if not 1 <= len(pdf) <= MAX_PAGES:
                raise ValueError(f"Допустимо от 1 до {MAX_PAGES} страниц.")
            sizes = []
            for page in pdf:
                if not (1 <= page.rect.width <= 4000 and 1 <= page.rect.height <= 4000):
                    raise ValueError("Размер одной из страниц выходит за пределы прототипа.")
                sizes.append([page.rect.width, page.rect.height])
        info = {"kind": "pdf", "pages": sizes}
    elif data.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")):
        if len(data) > MAX_BYTES:
            raise ValueError("Допустимо фото до 32 МБ.")
        info = {"kind": "photo", "pages": [media.picture(data).size]}
    elif data[4:8] == b"ftyp":
        info = media.video_info(data)
        info.update(kind="video", pages=[[info["width"], info["height"]]])
    else:
        raise ValueError("Выберите PDF, JPG, PNG или MP4.")
    with DOCUMENT_LOCK:
        if len(DOCUMENTS) >= 4:
            del DOCUMENTS[next(iter(DOCUMENTS))]
        token = secrets.token_urlsafe(24)
        DOCUMENTS[token] = (time.monotonic() + DOCUMENT_LIFETIME, data, info, ws_id)
    return {"token": token, "workspaceId": ws_id, **info}


def get_document(token, workspace_id="default"):
    ws_id = _norm_ws(workspace_id)
    with DOCUMENT_LOCK:
        entry = DOCUMENTS.get(token)
        if not entry:
            raise ValueError("Сессия завершилась. Откройте PDF снова.")
        if len(entry) == 3:
            expires, data, info = entry
            doc_ws = "default"
        else:
            expires, data, info, doc_ws = entry
        if expires <= time.monotonic():
            DOCUMENTS.pop(token, None)
            raise ValueError("Сессия завершилась. Откройте PDF снова.")
        if doc_ws != ws_id:
            raise PermissionError("Документ принадлежит другому рабочему пространству.")
        DOCUMENTS[token] = (time.monotonic() + DOCUMENT_LIFETIME, data, info, doc_ws)
        return data, info


def close_document(token, workspace_id="default"):
    ws_id = _norm_ws(workspace_id)
    with DOCUMENT_LOCK:
        entry = DOCUMENTS.get(token)
        if not entry:
            return False
        doc_ws = entry[3] if len(entry) >= 4 else "default"
        if doc_ws != ws_id:
            raise PermissionError("Документ принадлежит другому рабочему пространству.")
        DOCUMENTS.pop(token, None)
        return True


def page_image(page, maximum):
    scale = min(2.5, maximum / max(page.rect.width, page.rect.height))
    pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csRGB)
    return Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)


def needs_ocr(page, words):
    return not words or bool(page.get_image_info()) or page.first_annot or page.first_widget


def join_email_fragments(lines):
    """Rejoin an OCR-split domain suffix only on the same baseline, preserving original boxes."""
    merged = {}
    for text, spans in lines.values():
        if merged and spans:
            previous, boxes = merged[len(merged)]
            left, right = boxes[-1][2], spans[0][2]
            overlap = min(left[3], right[3]) - max(left[1], right[1])
            together = previous + " " + text
            if (0 <= right[0]-left[2] < .055 and overlap > 0
                    and any(m.start() < len(previous) < m.end() for m in SPACED_EMAIL.finditer(together))):
                offset = len(previous) + 1
                merged[len(merged)] = together, boxes + [(a+offset, b+offset, box) for a, b, box in spans]
                continue
        merged[len(merged)+1] = text, spans
    return merged


def page_lines(page, *, words=None, language=None):
    if words is None:
        words = page.get_text("words")
    ocr = language is not None or needs_ocr(page, words)
    with POOL.slot("ocr" if ocr else "document"):
        return _page_lines(page,words,language,ocr)


def _page_lines(page,words,language,ocr):
    ocr_failure = False
    _t0_pl = time.perf_counter()
    if ocr:
        rotation = page.rotation
        try:
            # Partial OCR otherwise returns boxes in the rotated coordinates of its temporary page.
            if words and rotation:
                page.set_rotation(0)
            dpi = min(180, int(3000 * 72 / max(page.rect.width, page.rect.height)))
            text_page = page.get_textpage_ocr(
                full=not words, dpi=dpi, language=language or "rus+eng+nor", tessdata=str(TESSDATA)
            )
            words = page.get_text("words", textpage=text_page)
        except (RuntimeError, ValueError):
            ocr_failure = True
        finally:
            if page.rotation != rotation:
                page.set_rotation(rotation)
        perf_metrics.PERF_TRACKER.record("ocr_primary", (time.perf_counter() - _t0_pl) * 1000.0, operation="page_lines")
    else:
        perf_metrics.PERF_TRACKER.record("pdf_parsing", (time.perf_counter() - _t0_pl) * 1000.0, operation="page_lines")
    w, h = page.rect.width, page.rect.height
    grouped = {}
    split_budget = 8
    for x0, y0, x1, y1, word, block, line, _ in words:
        rect = pymupdf.Rect(x0, y0, x1, y1) * page.rotation_matrix
        rect &= page.rect
        if not rect.is_empty:
            parts = [(word,rect)]
            # Split fused labels only when the PDF supplies exact glyph positions.
            fused = re.fullmatch(r"([A-Za-z]{1,12}:)([0-9]{1,12}[-/.][0-9]{1,12})",word)
            if fused and not page.rotation and len(grouped)<90 and split_budget:
                split_budget -= 1
                clip = pymupdf.Rect(x0-1,y0-1,x1+1,y1+1)
                value = page.search_for(fused[2],clip=clip)
                if len(value)==1 and x0<value[0].x0<x1:
                    parts = [(fused[1],pymupdf.Rect(x0,y0,value[0].x0,y1)),(fused[2],value[0])]
            for part,box in parts:
                grouped.setdefault((block, line), []).append(
                    (part, (box.x0 / w, box.y0 / h, box.x1 / w, box.y1 / h))
                )
    result = {}
    for group in grouped.values():
        text, spans = "", []
        for word, box in group:
            if text and len(text) + len(word) > 700:
                result[len(result) + 1] = (text, spans)
                text, spans = "", []
            if text:
                text += " "
            start = len(text)
            text += word
            spans.append((start, len(text), box))
        result[len(result) + 1] = (text, spans)
    return join_email_fragments(result) if ocr else result, ocr_failure


def normalize_email_hyphens(text):
    if "\u00ad" not in text:
        return text
    # PDF extraction can represent a visible email hyphen as U+00AD. Keep word offsets.
    candidate = text.replace("\u00ad", "-")
    for match in EMAIL.finditer(candidate):
        start, end = match.span()
        text = text[:start] + match.group() + text[end:]
    return text


def normalize_soft_hyphens(text, categories=TEXT_CATEGORIES):
    if "\u00ad" not in text:
        return text
    if "contact" in categories:
        text = normalize_email_hyphens(text)
    candidate = text.replace("\u00ad", "-")
    for rule in RULES:
        kind, pattern = rule[0], rule[1]
        validator = rule[2] if len(rule) > 2 else None
        if kind not in categories:
            continue
        for match in pattern.finditer(candidate):
            value = match.group(1 if match.lastindex else 0)
            if validator and not validator(value):
                continue
            start, end = match.span()
            text = text[:start] + match.group() + text[end:]
    return re.sub(r"(?<=\d)\u00ad|\u00ad(?=\d)", "-", text)


def model_chunks(lines):
    chunk, size = {}, 0
    for line_id, (text, _) in lines.items():
        if chunk and size + len(text) > 2200:
            yield chunk
            chunk, size = {}, 0
        chunk[line_id] = text
        size += len(text)
    if chunk:
        yield chunk


RULES_ONLY = os.environ.get("REDACTOR_RULES_ONLY") == "1"


def model_available():
    if RULES_ONLY:
        return False
    if not MODEL_KEY:
        return False
    request = Request(f"{MODEL_URL}/models", headers={"Authorization": f"Bearer {MODEL_KEY}"})
    try:
        with LOCAL_HTTP.open(request, timeout=1) as response:
            return bool(json.load(response).get("data"))
    except (OSError, ValueError, AttributeError):
        return False


def ask_model(chunk):
    digest = sha256(json.dumps(chunk,ensure_ascii=False).encode()).digest()
    return POOL.once("model",digest,lambda:_ask_model(chunk))


def _ask_model(chunk):
    if not MODEL_KEY:
        raise ConnectionError("The local LLM was not started by the launcher")
    request = {
        "model": "deepseek-r1",
        "temperature": 0,
        "max_tokens": 1250,
        "chat_template_kwargs": {"enable_thinking": False},
        "response_format": {"type": "json_schema", "schema": MODEL_SCHEMA},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(chunk, ensure_ascii=False)},
        ],
    }
    body = json.dumps(request, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {MODEL_KEY}"}
    url = f"{MODEL_URL}/chat/completions"
    with POOL.slot("model"), LOAD.inference(), LOCAL_HTTP.open(Request(url, body, headers), timeout=MODEL_TIMEOUT) as response:
        answer = json.load(response)["choices"][0]["message"]["content"]
    matches = json.loads(answer)["matches"]
    if not isinstance(matches, list):
        raise ValueError("Invalid model response")
    return matches


def scan_page(page_number, lines, use_model, categories=TEXT_CATEGORIES, *,
              raster_text=False, review_indirect=False, norwegian_review=None, ocr_emails=(), table_lines=None, page_aspect=None, alternate=None, projection=None, modules=()):
    found, unique = [], set()
    email_findings = []
    lines = {number: (normalize_soft_hyphens(text, categories), spans) for number, (text, spans) in lines.items()}

    def add(line, start, stop, kind, source, *, email=False):
        text, spans = line
        boxes = [box for left, right, box in spans if left < stop and start < right]
        if not boxes:
            return
        box = (
            min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes),
        )
        if box in unique:
            return
        unique.add(box)
        if page_aspect is not None and (kind == "contact" or (kind == "name" and raster_text)):
            # OCR word rectangles can clip ascenders and descenders.
            x0, y0, x1, y1 = box
            dy = (y1 - y0) * (0.27 if projection else 0.22 if email else 0.14)
            # Perspective resampling can move the outer strokes of a word by several pixels.
            dx = (y1-y0) * .48 * page_aspect if projection and email else dy * page_aspect
            box = (max(0, x0 - dx), max(0, y0 - dy), min(1, x1 + dx), min(1, y1 + dy))
            previous = next((item for item in email_findings if email and media.overlap(item["box"], box) >= 0.65), None)
            if previous is not None:
                left, top, right, bottom = previous["box"]
                previous["box"] = (min(left, box[0]), min(top, box[1]), max(right, box[2]), max(bottom, box[3]))
                return
        item = {
            "page": page_number, "box": box, "kind": kind, "label": LABELS[kind],
            "text": text[start:stop], "source": source,
        }
        found.append(item)
        if email:
            email_findings.append(item)

    if "contact" in categories:
        extra = ((normalize_email_hyphens(text), spans) for text, spans in ocr_emails)
        for line in (*lines.values(), *extra):
            for match in EMAIL.finditer(line[0]):
                add(line, *match.span(), "contact", "Правило", email=True)
            for match in SPACED_EMAIL.finditer(line[0]):
                if not EMAIL.fullmatch(match.group()):
                    add(line, *match.span(), "contact", "Email с помехами", email=True)
        for line in lines.values():
            for match in OCR_PHONE.finditer(line[0]):
                value = match[1]
                if 8 <= sum(c.isalnum() for c in value) <= 15 and sum(c.isdecimal() for c in value) >= 6:
                    add(line, *match.span(1), "contact", "Телефон с подписью")

    covered = set()
    for number, line in lines.items():
        text, spans = line
        for start, stop, kind, source, mode in document_modules.detect(text, modules, categories):
            previous_count = len(found)
            add(line, start, stop, kind, source)
            if mode.startswith("shape:") and len(found) > previous_count:
                found[-1]["learnedMode"] = mode
                if any(a == start and b == stop for a,b,_ in spans):
                    covered.add(number)
        for rule in RULES:
            kind, pattern = rule[0], rule[1]
            validator = rule[2] if len(rule) > 2 else None
            if kind not in categories:
                continue
            for match in pattern.finditer(text):
                group_index = 1 if match.lastindex else 0
                if validator and not validator(match.group(group_index)):
                    continue
                start, stop = match.span(group_index)
                add(line, start, stop, kind, "Правило")

    for hit in document_modules.spatial_fields(lines, modules, categories):
        add(*hit)

    if table_lines and "identifier" in categories:
        for line, start, stop, kind, source in document_modules.spatial_fields(
                table_lines, modules, {"identifier"}):
            add(line, start, stop, kind, source + " · OCR таблицы")

    status = "off"
    if use_model and categories and len(covered) == len(lines) and lines:
        status = "modules"
    elif use_model and categories:
        status = "ok"
        for chunk in model_chunks({k:v for k,v in lines.items() if k not in covered}):
            try:
                matches = ask_model(chunk)
            except (OSError, URLError, ValueError, KeyError, IndexError, TypeError):
                status = "unavailable"
                break
            for match in matches:
                if not isinstance(match, dict):
                    status = "partial"
                    continue
                line_id, quote, kind = (match.get(key) for key in ("line", "quote", "kind"))
                if isinstance(kind, str) and kind in TEXT_CATEGORIES and kind not in categories:
                    continue
                if (type(line_id) is not int or line_id not in chunk
                        or not isinstance(quote, str) or not quote.strip()
                        or not isinstance(kind, str) or kind not in categories):
                    status = "partial"
                    continue
                line_text = chunk[line_id]
                occurrences = list(re.finditer(re.escape(quote), line_text, re.IGNORECASE))
                target_line = lines[line_id]
                if not occurrences and ("\u00ad" in line_text or "\u00ad" in quote):
                    normalized_line = line_text.replace("\u00ad", "-")
                    occurrences = list(re.finditer(
                        re.escape(quote.replace("\u00ad", "-")), normalized_line, re.IGNORECASE
                    ))
                    if occurrences:
                        target_line = (normalized_line, lines[line_id][1])
                if not occurrences:
                    status = "partial"
                for occurrence in occurrences:
                    start, stop = occurrence.span()
                    if kind == "address":
                        prefix_match = STREET_PREFIX.search(target_line[0][:start])
                        if prefix_match:
                            start = prefix_match.start()
                    add(target_line, start, stop, kind, "Локальная LLM")
    # Exceptions apply only to this dictionary, never to another detector.
    for _, kind, index, mode in modules:
        if mode == "dictionary" and kind in categories:
            for line in lines.values():
                for start, stop in index.spans(line[0]):
                    add(line, start, stop, kind, "Словарь")

    if raster_text and "name" in categories:
        for _, kind, index, mode in modules:
            if mode != "dictionary" or kind != "name" or not hasattr(index, "variants"):
                continue
            for line in lines.values():
                for start, stop, term, reason in index.variants.spans(line[0]):
                    before = len(found)
                    add(line, start, stop, "name", "OCR · " + reason)
                    if len(found) > before:
                        found[-1].update(reviewOnly=True, nameVariant=True, suggestion=term,
                                         label="Вариант ФИО · проверить")

    if review_indirect and "other" in categories:
        for source in (lines, norwegian_review):
            if not source:
                continue
            for line, start, stop, reason in indirect.suggestions(source):
                before = len(found)
                add(line, start, stop, "other", reason)
                if len(found) == before:
                    continue
                if source is not lines:
                    if any(media.overlap(old["box"], found[-1]["box"]) > .5 for old in found[:-1]):
                        found.pop()
                        continue
                    reason += " · OCR NO"
                found[-1].update(reviewOnly=True, source=reason, label="Косвенные признаки · проверить")

    if projection:
        # Grow the mask in the rectified plane, then map all four corners back to the page.
        for item in found:
            item["box"], item["polygon"] = media.project_box(item["box"], *projection)
        found = [item for item in found if item["box"][2] > item["box"][0] and item["box"][3] > item["box"][1]]
    if alternate:
        original, original_extra, original_aspect = alternate
        additional, _ = scan_page(page_number, original, False, categories, page_aspect=original_aspect,
                                   ocr_emails=original_extra.values(), modules=modules)
        for item in additional:
            if not any(not old.get("reviewOnly") and old["kind"] == item["kind"] and media.overlap(old["box"], item["box"]) > .5
                       for old in found):
                found.append(item)
    for item in found:
        if "evidence" not in item:
            ev = evidence_contract.adapt_finding_auto(
                item,
                ocr_used=bool(raster_text),
            )
            item["evidence"] = ev.to_ui_meta()
    # Isolated SAAP Cycle 03 integration hooks (all DISABLED by default).
    _hook_ctx = {"page": page_number, "ocrUsed": bool(raster_text), "categories": sorted(categories)}
    found = saap_hooks.REGISTRY.run_findings_hook("address_detection", found, _hook_ctx)
    found = saap_hooks.REGISTRY.run_findings_hook("evidence_arbitration", found, _hook_ctx)
    return found, status


def scan_layout(number, lines, use_model, text, modules, options, layouts, fast, failed, stats=None):
    extra, timings, complete = [], {}, False
    if layouts and not failed and not options.get("projection"):
        extra,timings,complete = layout_modules.route(lines,layouts,text,number,LABELS,stats)
    skip = complete and fast
    findings,status = scan_page(number,lines,use_model and not skip,text,modules=modules,**options)
    seen = {tuple(item["box"]) for item in findings if not item.get("reviewOnly")}
    findings.extend(item for item in extra if tuple(item["box"]) not in seen)
    if any(item.get("reviewOnly") for item in findings):
        required = {tuple(item["box"]) for item in findings if not item.get("reviewOnly")}
        findings = [item for item in findings if not item.get("reviewOnly") or tuple(item["box"]) not in required]
    return dict(findings=findings,model="template" if skip else status,ocrFailed=failed,
                templateHits=len(extra),layoutTimings=timings)


def form_ocr(image, language=None):
    with LOCK, pymupdf.open() as pdf:
        page = pdf.new_page(width=image.width/2, height=image.height/2)
        page.insert_image(page.rect, stream=media.as_png(image))
        return page_lines(page, language=language)


def restored_lines(image, aligned):
    corrected, transform = aligned
    with pymupdf.open() as pdf:
        page = pdf.new_page(width=corrected.width / 2, height=corrected.height / 2)
        page.insert_image(page.rect, stream=media.as_png(corrected))
        lines, _ = page_lines(page)
    return lines, (corrected.size, image.size, transform)


def table_ocr(image):
    """Suppress long grid lines only in a temporary OCR image."""
    import numpy as np
    cv = media.cv2
    gray = np.array(image.convert("L"))
    ink = cv.threshold(gray, 160, 255, cv.THRESH_BINARY_INV)[1]
    length = max(45, round(min(gray.shape) / 18))
    horizontal = cv.morphologyEx(ink, cv.MORPH_OPEN, np.ones((1, length), np.uint8))
    if cv.countNonZero(horizontal) < 3 * length:
        return {}, False
    vertical = cv.morphologyEx(ink, cv.MORPH_OPEN, np.ones((length, 1), np.uint8))
    if cv.countNonZero(vertical) < 2 * length:
        return {}, False
    gray[cv.dilate(horizontal | vertical, np.ones((3, 3), np.uint8)) > 0] = 255
    return form_ocr(Image.fromarray(gray).convert("RGB"))


def scan_text_inputs(page, categories, *, photo=None, review_indirect=False):
    words = page.get_text("words")
    lines, failed = page_lines(page, words=words)
    extra = {}
    aspect = page.rect.height / page.rect.width if not words and "name" in categories else None
    if "contact" in categories and needs_ocr(page, words):
        # An English-only pass can recover addresses where multilingual OCR misreads '@'.
        extra, email_failed = page_lines(page, words=words, language="eng")
        failed |= email_failed
        aspect = page.rect.height / page.rect.width
    alternate = projection = table_lines = None
    if categories and not words:
        image = photo if photo is not None else page_image(page, 2400)
        try:
            aligned = media.flatten_sheet(image) or media.deskew_text(image)
            if aligned:
                restored, mapping = restored_lines(image, aligned)
                if restored:
                    alternate = (lines, extra, aspect)
                    projection = mapping
                    lines, extra = restored, {}
                    aspect = aligned[0].height / aligned[0].width
            if "identifier" in categories:
                table_lines, table_failed = table_ocr(aligned[0] if projection else image)
                failed |= table_failed
        except media.cv2.error:
            failed = True
    norwegian_review = None
    if review_indirect and "other" in categories and not words and not projection and indirect.retry_norwegian(lines):
        norwegian_review, retry_failed = page_lines(page, words=words, language="nor")
        failed |= retry_failed
    return lines, failed, {"raster_text": not words, "norwegian_review": norwegian_review, "table_lines": table_lines, "ocr_emails": extra.values(), "page_aspect": aspect,
                           "alternate": alternate, "projection": projection}


def scan_deskewed_emails(image):
    aligned = media.deskew_text(image)
    if aligned is None:
        return [], False
    corrected, to_source = aligned
    with LOCK, pymupdf.open() as pdf:
        page = pdf.new_page(width=corrected.width / 2, height=corrected.height / 2)
        page.insert_image(page.rect, stream=media.as_png(corrected))
        lines, failed = page_lines(page, language="eng")
    found, _ = scan_page(0, {}, False, {"contact"}, ocr_emails=lines.values(),
                         page_aspect=corrected.height / corrected.width)
    fused = []
    for text, spans in lines.values():
        for start, stop, box in spans:
            word = normalize_email_hyphens(text[start:stop])
            label = EMAIL_LABEL.match(word)
            if label and EMAIL.fullmatch(word[label.end():]):
                boundary = media.email_after_colon(corrected, box, label.end() / len(word))
                if boundary is not None:
                    fused.append((word[label.end():].casefold(), box, boundary))
    for item in found:
        box = item["box"]
        boundary = next((left for email, word_box, left in fused
                         if item["text"].casefold() == email and media.overlap(box, word_box) > 0.5), None)
        if boundary is not None:
            box = (boundary, box[1], box[2], box[3])
        item["box"], polygon = media.project_box(box, corrected.size, image.size, to_source)
        if boundary is not None:
            item["polygon"] = polygon
    return [item for item in found if item["box"][0] < item["box"][2] and item["box"][1] < item["box"][3]], failed


def photo_inputs(image,text,review_indirect=False):
    with LOCK, pymupdf.open() as pdf:
        page = pdf.new_page(width=image.width / 2, height=image.height / 2)
        page.insert_image(page.rect, stream=media.as_png(image))
        lines,failed,options = scan_text_inputs(page,text,photo=image,review_indirect=review_indirect)
        return lines,failed,options


def scan_photo(data, use_model, categories=SCAN_CATEGORIES, *, extracted=None, modules=(), review_indirect=False):
    if modules or review_indirect:
        return _scan_photo(data,use_model,categories,extracted,modules,review_indirect)
    def process():
        text = []
        return _scan_photo(data,use_model,categories,text,()),text
    result,lines = POOL.once("ocr",(sha256(data).digest(),frozenset(categories),bool(use_model)),process)
    if extracted is not None:
        extracted.extend(lines)
    return result


def stacked_photo_hits(lines, variants, w, h, region):
    """Map normalized crop coordinates back to the entire photograph."""
    x, y, width, height_px = region
    hits = []
    for name, (a, b, c, d), height in variants.stacked(lines):
        a, c = (x + a * width) / w, (x + c * width) / w
        b, d = (y + b * height_px) / h, (y + d * height_px) / h
        dy = 0.14 * height * height_px / h
        dx = dy * h / w
        box = (max(0, a-dx), max(0, b-dy), min(1, c+dx), min(1, d+dy))
        hits.append(dict(page=0, box=box, kind="name", text=name, reviewOnly=True,
                         nameVariant=True, label="Вариант ФИО · проверить",
                         source="OCR · светлая надпись на двух строках"))
    return hits


def dark_panels(channel):
    """Bound the extra OCR work to two compact dark regions away from photo edges."""
    import numpy as np
    cv = media.cv2
    h, w = channel.shape
    mask = cv.morphologyEx((channel < 135).astype(np.uint8), cv.MORPH_CLOSE,
                           np.ones((5, 5), np.uint8))
    _, _, stats, _ = cv.connectedComponentsWithStats(mask)
    candidates = []
    for x, y, width, height, area in stats[1:].tolist():
        if (min(width, height) < 48 or x == 0 or y == 0
                or x + width >= w or y + height >= h
                or area < 0.42 * width * height or area > 0.3 * w * h
                or not 0.4 <= width / height <= 2.5):
            continue
        patch = channel[y:y+height, x:x+width]
        if np.count_nonzero(patch > 180) >= 0.01 * width * height:
            candidates.append((area, (x, y, width, height)))
    return [box for _, box in sorted(candidates, reverse=True)[:2]]


def light_photo_names(image, variants):
    """Isolate large light lettering in a temporary copy, retaining page coordinates."""
    import numpy as np
    cv = media.cv2
    if max(image.size) < 600:
        preview = image.resize((image.width * 2, image.height * 2))
    else:
        preview = image.copy()
        preview.thumbnail((1200, 1200))
    w, h = preview.size
    channel = np.asarray(preview).min(axis=2)
    bright = (channel > 180).astype(np.uint8)
    _, labels, stats, _ = cv.connectedComponentsWithStats(bright)
    keep = (stats[:, 4] > w*h*0.00012) & (stats[:, 2] < w*0.4) & (stats[:, 3] < h*0.4)
    keep[0] = False
    failed = False
    if keep.sum() >= 6:
        mask = np.where(keep[labels], 0, 255).astype(np.uint8)
        lines, failed = form_ocr(Image.fromarray(mask).convert("RGB"), language="eng")
        hits = stacked_photo_hits(lines, variants, w, h, (0, 0, w, h))
        if hits:
            return hits, failed
    hits = []
    for region in dark_panels(channel):
        x, y, width, height = region
        patch = preview.crop((x, y, x + width, y + height))
        scale = min(5, 900 / max(width, height))
        patch = patch.resize((round(width * scale), round(height * scale)))
        negative = Image.fromarray(255 - np.asarray(patch).min(axis=2)).convert("RGB")
        lines, error = form_ocr(negative, language="eng")
        failed |= error
        hits.extend(stacked_photo_hits(lines, variants, w, h, region))
    return hits, failed


def cleaned_photo_form(image):
    """Suppress long rules and dotted leaders for OCR only, retaining the original pixels for export."""
    import numpy as np

    cv = media.cv2
    gray = np.array(image.convert("L"))
    if np.count_nonzero(gray > 200) < gray.size * 0.55:
        return None
    h, w = gray.shape
    ink = cv.threshold(gray, 160, 255, cv.THRESH_BINARY_INV)[1]
    length = max(45, min(h, w) // 20)
    horizontal = cv.morphologyEx(ink, cv.MORPH_OPEN, np.ones((1, length), np.uint8))
    vertical = cv.morphologyEx(ink, cv.MORPH_OPEN, np.ones((length, 1), np.uint8))
    n, labels, stats, _ = cv.connectedComponentsWithStats(ink)
    limit = max(3, max(w, h) // 340)
    dots = (stats[:, 2] <= limit) & (stats[:, 3] <= limit)
    dots[0] = False
    small = dots[labels].astype(np.uint8) * 255
    groups = cv.morphologyEx(small, cv.MORPH_CLOSE, np.ones((1, limit * 2), np.uint8))
    groups = cv.morphologyEx(groups, cv.MORPH_OPEN, np.ones((1, limit * 5), np.uint8))
    rules = horizontal | vertical | (groups & small)
    if cv.countNonZero(rules) < length:
        return None
    gray[cv.dilate(rules, np.ones((3, 3), np.uint8)) > 0] = 255
    return Image.fromarray(gray).convert("RGB")


PHOTO_EDGE_THRESHOLD = 0.30


def photo_name_box(box, gray, threshold):
    """Follow clipped strokes on the two horizontal edges of a small name mask."""
    import numpy as np

    x, y, u, v = box
    if not threshold or v - y > 0.04 or u - x > 0.5:
        return box
    h, w = gray.shape
    a, b, c, d = math.floor(x * w), math.floor(y * h), math.ceil(u * w), math.ceil(v * h)
    height = d - b
    if height < 12:
        return box
    limit = math.floor(height * 0.30)

    def extent(strip, inside):
        # Start at the boundary. Do not jump across whitespace or follow a thin rule.
        counts = np.count_nonzero(strip < 145, axis=0)
        if len(counts) < 2 or counts[0] <= height * 0.06:
            return 0
        # Require a stroke through the boundary, not a nearby isolated mark.
        if (
            inside.shape[1] < 3
            or np.count_nonzero((strip[:, 0] < 145) & (inside < 145).all(axis=1)) <= height * 0.06
        ):
            return 0
        gaps = np.flatnonzero(counts <= height * 0.06)
        if not len(gaps):
            return 0
        end = int(gaps[0])
        if end < 2 or counts[:end].max() < height * threshold:
            return 0
        return end + 1

    left = extent(gray[b:d, max(0, a - limit) : a][:, ::-1], gray[b:d, a : min(c, a + 3)])
    right = extent(gray[b:d, c : c + limit], gray[b:d, max(a, c - 3) : c])
    return (max(0, x - left / w), y, min(1, u + right / w), v)


def form_name_suggestions(image, index, found):
    cleaned = cleaned_photo_form(image)
    if cleaned is None:
        return [], False
    lines, failed = form_ocr(cleaned, language="eng")
    hits = []
    existing = [hit["box"] for hit in found if hit["kind"] == "name"]
    for text, spans in lines.values():
        candidates = [(a, b, None) for a, b in index.spans(text)
                      if phrase_index._name_key(text[a:b]) in index.variants.exact]
        candidates.extend(index.variants.form_variants(text))
        for start, stop, suggestion in candidates:
            name = text[start:stop]
            boxes = [box for left, right, box in spans if left < stop and start < right]
            if not boxes:
                continue
            x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
            x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
            dy = (y1 - y0) * 0.20
            dx = dy * image.height / image.width
            box = (max(0, x0 - dx), max(0, y0 - dy), min(1, x1 + dx), min(1, y1 + dy))
            if any(media.overlap(box, other) > 0.35 for other in existing):
                continue
            existing.append(box)
            hits.append(
                dict(
                    page=0,
                    box=box,
                    kind="name",
                    text=name,
                    reviewOnly=True,
                    nameVariant=True,
                    formRetry=True,
                    label="Вариант ФИО · проверить",
                    source="OCR · повторный поиск без линий бланка",
                )
            )
            if suggestion:
                hits[-1]["suggestion"] = suggestion
    return hits, failed


def _scan_photo(data,use_model,categories,extracted,modules,review_indirect=False):
    image = media.picture(data)
    detected, detector_failed = [], False
    objects = categories & media.OBJECT_CATEGORIES
    if objects:
        try:
            detected = media.photo_findings(image, objects)
        except (ValueError, media.cv2.error):
            detector_failed = True
    found, model, ocr_failure = [], "off", False
    name_review_needed = False
    original_gray = None
    text = categories & TEXT_CATEGORIES
    if text:
        # Use native pixels for boundary checks, including when OCR uses a reduced image.
        check_edges = PHOTO_EDGE_THRESHOLD and "name" in text and any(
            kind == "name" and mode == "dictionary" and hasattr(index, "variants")
            and index.variants.exact for _, kind, index, mode in modules
        )
        original_gray = image.convert("L") if check_edges else None
        image.thumbnail((2400, 2400))
        lines,ocr_failure,email_options = photo_inputs(image,text,review_indirect)
        if extracted is not None:
            extracted.extend(txt for txt, _ in lines.values() if txt.strip())
        found, model = scan_page(0, lines, use_model, text, modules=modules, review_indirect=review_indirect, **email_options)
        if "name" in text:
            for _, kind, index, mode in modules:
                if (kind != "name" or mode != "dictionary" or not hasattr(index, "variants")
                        or not index.variants.exact):
                    continue
                name_review_needed = not any(hit["kind"] == "name" for hit in found)
                try:
                    if name_review_needed:
                        recovered, failed = light_photo_names(image, index.variants)
                        ocr_failure |= failed
                        found.extend(recovered)
                    if max(image.size) >= 900 and index.variants.has_latin_names():
                        extra, failed = form_name_suggestions(image, index, found)
                        ocr_failure |= failed
                        found.extend(extra)
                except media.cv2.error:
                    ocr_failure = True
        if "contact" in text:
            try:
                emails,failed = scan_deskewed_emails(image)
                ocr_failure |= failed
            except media.cv2.error:
                emails, ocr_failure = [], True
            for email in emails:
                box = email["box"]
                if "polygon" in email:
                    x0, y0, x1, y1 = box
                    value = email["text"].casefold()
                    found = [item for item in found if not (
                        item["kind"] == "contact" and (
                            media.overlap(item["box"], box) >= 0.65
                            or (item["text"].casefold() in value
                                and x0 <= (item["box"][0] + item["box"][2]) / 2 <= x1
                                and y0 <= (item["box"][1] + item["box"][3]) / 2 <= y1)))]
                    found.append(email)
                    continue
                previous = next((item for item in found if item["kind"] == "contact"
                                 and media.overlap(item["box"], box) >= 0.65), None)
                if previous is None:
                    found.append(email)
                elif "polygon" not in previous:
                    left, top, right, bottom = previous["box"]
                    email["box"] = (min(left, box[0]), min(top, box[1]), max(right, box[2]), max(bottom, box[3]))
                    previous.update(email)
    if original_gray is not None:
        import numpy as np
        gray = np.asarray(original_gray)
        for item in found:
            if (item["kind"] == "name" and not item.get("polygon")
                    and (item.get("nameVariant") or item.get("source") == "Словарь")):
                item["box"] = photo_name_box(item["box"], gray, PHOTO_EDGE_THRESHOLD)
    object_boxes = [item["box"] for item in detected]
    for item in found:
        x0, y0, x1, y1 = item["box"]
        x, y = (x0 + x1) / 2, (y0 + y1) / 2
        is_email = item["kind"] == "contact" and EMAIL.fullmatch(item["text"])
        if is_email or not any(left <= x <= right and top <= y <= bottom for left, top, right, bottom in object_boxes):
            detected.append({**item, "effect": "solid"})
    return {"findings": detected, "model": model, "ocrFailed": ocr_failure,
            "detectorFailed": detector_failed, "nameReviewNeeded": name_review_needed}


def scan_categories(options):
    selected = options.get("categories")
    if "categories" not in options:
        return SCAN_CATEGORIES
    if (not isinstance(selected, list) or len(selected) > len(SCAN_CATEGORIES)
            or any(not isinstance(kind, str) or kind not in SCAN_CATEGORIES for kind in selected)):
        raise ValueError("Некорректные категории поиска.")
    return frozenset(selected)


def masks_by_page(items, total):
    if not isinstance(items, list) or len(items) > 5000:
        raise ValueError("Некорректный список масок.")
    grouped = {}
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Некорректная маска.")
        number, box = item.get("page"), item.get("box")
        if (type(number) is not int or not 0 <= number < total
                or not isinstance(box, list) or len(box) != 4
                or any(type(v) not in (int, float) or not 0 <= v <= 1 for v in box)
                or not (box[0] < box[2] and box[1] < box[3])):
            raise ValueError("Маска выходит за пределы страницы.")
        polygon = item.get("polygon")
        if polygon is not None:
            media.checked_masks([{"effect": "solid", "box": box, "polygon": polygon}])
        grouped.setdefault(number, []).append((box, polygon))
    return grouped


def export_pdf(data, items):
    with LOCK, POOL.slot("document"), pymupdf.open(stream=data, filetype="pdf") as original, pymupdf.open() as cleaned:
        masks = masks_by_page(items, len(original))
        with perf_metrics.PERF_TRACKER.measure("export", operation="export_pdf"):
            for number, page in enumerate(original):
                image = page_image(page, 2400)
                width, height = image.size
                paint = ImageDraw.Draw(image)
                pad = max(2, math.ceil(max(width / page.rect.width, height / page.rect.height)))
                for (x0, y0, x1, y1), polygon in masks.get(number, []):
                    if polygon:
                        paint.polygon([(round(x*width), round(y*height)) for x, y in polygon], fill="black", outline="black")
                        continue
                    paint.rectangle(
                        (math.floor(x0 * width) - pad, math.floor(y0 * height) - pad,
                         math.ceil(x1 * width) + pad, math.ceil(y1 * height) + pad),
                        fill="black",
                    )
                raw = io.BytesIO()
                image.save(raw, format="PNG")
                target = cleaned.new_page(width=page.rect.width, height=page.rect.height)
                target.insert_image(target.rect, stream=raw.getvalue())
            cleaned.set_metadata({})
            cat = cleaned.pdf_catalog()
            if cat:
                pages_ref = cleaned.xref_get_key(cat, "Pages")[1]
                cleaned.update_object(cat, f"<</Type/Catalog/Pages {pages_ref}>>")
            cleaned.xref_set_key(-1, "Info", "null")
            output = cleaned.tobytes(garbage=4, deflate=True)
        with perf_metrics.PERF_TRACKER.measure("verification", operation="export_pdf"):
            pdf_verify.verify_exported_pdf(output, len(original), masks)
        return output


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def send(self, content, mime, status=200, attachment=None):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' blob:; media-src 'self' blob:; "
                         "style-src 'self' 'unsafe-inline'; script-src 'self'; "
                         "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        if attachment:
            self.send_header("Content-Disposition", f'attachment; filename="{attachment}"')
        self.end_headers()
        self.wfile.write(content)

    def json(self, value, status=200):
        self.send(json.dumps(value, ensure_ascii=False).encode(), "application/json; charset=utf-8", status)

    def parse(self):
        route = urlsplit(self.path).path.strip("/").split("/")
        host_hdr = (self.headers.get("Host") or "").strip().lower()
        is_v1 = route[:1] == ["v1"]
        allowed_hosts = {f"{HOST}:{PORT}".lower()}
        if is_v1 and HOST == "127.0.0.1":
            allowed_hosts.add(f"localhost:{PORT}")
        if host_hdr not in allowed_hosts:
            raise PermissionError()
        origin = (self.headers.get("Origin") or "").strip().lower().rstrip("/")
        if self.command == "POST" and origin:
            allowed_origins = {f"http://{HOST}:{PORT}".lower()}
            if is_v1 and HOST == "127.0.0.1":
                allowed_origins.add(f"http://localhost:{PORT}")
            if origin not in allowed_origins:
                raise PermissionError()
        if self.command == "POST" and self.headers.get("X-Redactor") != "local":
            if is_v1 and (self.headers.get("Authorization") or "").lower().startswith("bearer "):
                return route
            raise PermissionError()
        return route

    def body(self, maximum):
        size = int(self.headers.get("Content-Length", "0"))
        if not 0 < size <= maximum:
            raise ValueError("Файл пуст или превышает допустимый размер.")
        return self.rfile.read(size)

    def do_GET(self):
        self.route()

    def do_POST(self):
        self.route()

    def extract_token(self):
        hdr = (self.headers.get("X-Redactor-Token") or "").strip()
        if hdr:
            return hdr
        auth = (self.headers.get("Authorization") or "").strip()
        if auth.lower().startswith("bearer "):
            return auth[7:].strip()
        query = parse_qs(urlsplit(self.path).query)
        return (query.get("token", [""])[0] or "").strip()

    def hub_auth(self, permission, *, wants_classified=False, target="", require_token=False):
        req_path = target or urlsplit(self.path).path
        query = parse_qs(urlsplit(self.path).query)
        ticket = (query.get("ticket", [""])[0] or "").strip()
        if self.command == "GET" and ticket:
            principal = hub.default_hub().rbac.consume_download_ticket(ticket, req_path)
            perms = security.ROLE_PERMISSIONS.get(principal["role"], frozenset())
            if permission not in perms or (wants_classified and "read:classified" not in perms):
                raise security.AccessDeniedError(f"Тикет не имеет разрешения '{permission}'.")
            return principal
        tok = self.extract_token()
        if require_token and not tok:
            raise security.AuthError("Для внешнего OpenAI-прокси /v1/* требуется заголовок Authorization: Bearer slmn_...")
        return hub.default_hub().rbac.authorize(
            tok,
            permission,
            wants_classified=wants_classified,
            target=req_path,
        )

    def hub_ws_auth(self, permission, workspace_id, *, wants_classified=False, target="", require_token=False):
        principal = self.hub_auth(permission, wants_classified=wants_classified, target=target, require_token=require_token)
        ws = hub.default_hub().gateway.authorize_workspace(principal, workspace_id)
        return principal, ws

    def _effective_workspace_for_query(self, principal, explicit_ws):
        """Force workspace scoping if caller passed workspace or token has explicit workspace grants."""
        if explicit_ws is not None and str(explicit_ws).strip():
            ws_id = str(explicit_ws).strip().lower()
            hub.default_hub().gateway.authorize_workspace(principal, ws_id)
            return ws_id
        token_id = principal.get("tokenId")
        if token_id is not None:
            grants = hub.default_hub().gateway.list_workspace_grants(token_id)
            if grants:
                return grants[0]["workspaceId"]
        return None

    def gateway_options(self, allowed):
        options = json.loads(self.body(64 * 1024))
        if not isinstance(options, dict) or set(options) - allowed:
            raise ValueError("Unsupported Gateway request fields")
        for key in ("includeRag", "useLocalModel"):
            if key in options and not isinstance(options[key], bool):
                raise ValueError("Expected a boolean Gateway option")
        for key in ("question", "text"):
            if key in options and not isinstance(options[key], str):
                raise ValueError(f"Expected a string {key}")
        for key in ("provider", "referenceDate", "approvedPayloadHash"):
            if key in options and options[key] is not None and (not isinstance(options[key], str) or not options[key].strip()):
                raise ValueError(f"Expected a non-empty string {key}")
        if "messages" in options and options["messages"] is None:
            raise ValueError("Expected a messages array")
        return options

    def gateway_workspace(self, options):
        from nda_gateway import validate_workspace_id
        values = [*self.headers.get_all("X-Salmon-Workspace", []),
                  *parse_qs(urlsplit(self.path).query, keep_blank_values=True).get("workspace", [])]
        if "workspaceId" in options:
            values.append(options["workspaceId"])
        if any(not isinstance(v, str) or not v.strip() for v in values):
            raise ValueError("Invalid workspace selector")
        scopes = {validate_workspace_id(v) for v in values}
        if len(scopes) > 1:
            raise security.AccessDeniedError("Conflicting workspace selectors")
        return next(iter(scopes), None)

    def request_workspace(self):
        hdr = (self.headers.get("X-Salmon-Workspace") or "").strip()
        if hdr:
            return _norm_ws(hdr)
        query = parse_qs(urlsplit(self.path).query)
        qws = (query.get("workspace", [""])[0] or "").strip()
        return _norm_ws(qws)

    def route(self):
        try:
            self.dispatch(self.parse())
        except pdf_verify.PDFVerificationError as pdf_err:
            self.json({"error": str(pdf_err), "code": pdf_err.code, "page": pdf_err.page}, 500)
        except security.SecurityError as sec_error:
            msg = str(sec_error)
            if msg.startswith("{"):
                try:
                    self.json(json.loads(msg), sec_error.status)
                    return
                except ValueError:
                    pass
            self.json({"error": msg}, sec_error.status)
        except PermissionError as perm_err:
            msg = str(perm_err) or "Доступ разрешён только из локального приложения."
            self.json({"error": msg}, 403)
        except (pymupdf.FileDataError, ValueError, IndexError, OverflowError) as error:
            message = str(error) if type(error) is ValueError else "Не удалось прочитать файл."
            self.json({"error": message}, 400)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError):
            pass
        except Exception:
            self.json({"error": "Обработка прервалась. Попробуйте снова."}, 500)

    def dispatch(self, route):
        if self.command == "GET" and route == ["api", "health"]:
            self.json({"app": "local-redactor"})
        elif self.command == "GET" and route == ["api", "model"]:
            self.json({"available": model_available(), "rulesOnly": RULES_ONLY})
        elif self.command == "GET" and route == ["api", "metrics", "perf"]:
            self.json({
                "load": LOAD.snapshot(),
                "dispatcher": POOL.status(),
                "perf": perf_metrics.PERF_TRACKER.summary(),
            })
        elif self.command == "GET" and route == ["api", "saap", "hooks"]:
            self.json({"hooks": saap_hooks.REGISTRY.status()})
        elif self.command == "GET" and route == ["api", "detectors", "rizzo"]:
            try:
                import rizzo_detector as _rizzo
                self.json(_rizzo.diagnostic_status(verify_hashes=False))
            except ModuleNotFoundError:
                self.json({
                    "detectorId": "model:rizzo-pii",
                    "enabledByDefault": False,
                    "packagedInPortable": False,
                    "available": False,
                    "loaded": False,
                    "status": "NOT_PACKAGED",
                    "containsPii": False,
                })
        elif self.command == "GET" and route == ["api", "diagnostics"]:
            import diagnose as _diag
            self.json(_diag.run_diagnostics(hub_instance=hub.default_hub()))
        elif self.command == "GET" and route == ["api", "packs"]:
            loaded = salmon_packs.load_builtin_packs()
            self.json({
                "packs": [
                    {
                        "id": p["id"], "version": p["version"], "name": p["name"],
                        "origin": p["origin"], "license": p["license"],
                        "countries": p["countries"], "languages": p["languages"],
                        "industries": p["industries"], "ruleCount": len(p["rules"]),
                        "signed": p["signed"], "signatureProvenanceOnly": True,
                    }
                    for p in loaded
                ]
            })
        elif self.command == "POST" and route == ["api", "packs", "validate"]:
            raw = self.body(salmon_packs.MAX_PACK_BYTES)
            compiled = salmon_packs.validate_pack(raw, run_tests=True)
            self.json({
                "ok": True,
                "id": compiled["id"],
                "version": compiled["version"],
                "origin": compiled["origin"],
                "ruleCount": len(compiled["rules"]),
                "signatureProvenanceOnly": True,
            })
        elif self.command == "POST" and route == ["api", "packs", "import-presidio"]:
            raw = self.body(salmon_packs.MAX_PACK_BYTES).decode("utf-8")
            pack = salmon_packs.import_presidio_recognizer(raw)
            self.json({"ok": True, "pack": pack, "validated": False})
        elif self.command == "GET" and route == [""]:
            self.send((HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif self.command == "GET" and route == ["app.js"]:
            self.send((HERE / "app.js").read_bytes(), "text/javascript; charset=utf-8")
        elif self.command == "POST" and route == ["api", "open"]:
            self.json(new_document(self.body(media.VIDEO_LIMIT), workspace_id=self.request_workspace()))
        elif len(route) == 4 and route[:2] == ["api", "page"] and self.command == "GET":
            (data, info), number = get_document(route[2], workspace_id=self.request_workspace()), int(route[3])
            if not 0 <= number < len(info["pages"]) or info["kind"] == "video":
                raise ValueError("Страница недоступна.")
            if info["kind"] == "photo":
                image = media.picture(data)
                image.thumbnail((1550, 1550))
            else:
                with LOCK, pymupdf.open(stream=data, filetype="pdf") as pdf:
                    image = page_image(pdf[number], 1350)
            self.send(media.as_png(image), "image/png")
        elif len(route) == 4 and route[:2] == ["api", "handwriting"] and self.command == "POST":
            (data, info), number = get_document(route[2], workspace_id=self.request_workspace()), int(route[3])
            options = json.loads(self.body(1024))
            if not isinstance(options, dict) or not 0 <= number < len(info["pages"]) or info["kind"] == "video":
                raise ValueError("Выберите страницу PDF или фото.")
            selection = media.checked_box(options["box"]) if "box" in options else None
            if info["kind"] == "photo":
                image = media.picture(data)
                image.thumbnail((2600, 2600))
            else:
                with LOCK, pymupdf.open(stream=data, filetype="pdf") as pdf:
                    image = page_image(pdf[number], 2600)
            if options.get("mode") == "fields":
                response = form_fields.read(image, form_ocr, scan_categories(options) & TEXT_CATEGORIES)
                for word in response["words"]:
                    word["label"] = LABELS[word["kind"]]
                self.json(response)
            else:
                self.json(handwriting.recognize(image, selection, line=options.get("mode")=="line"))
        elif route==["api","hub","organizations","sync"] and self.command=="POST":
            options = json.loads(self.body(4096))
            action = options.get("action") if isinstance(options,dict) else None
            if action not in ("status","enable","disable","run","forget","complete","target-on","target-off"):
                raise ValueError("Проверьте действие.")
            permission = "read:classified" if action=="status" else "ingest" if action=="forget" else "vault:manage"
            principal = self.hub_auth(permission,wants_classified=True)
            vault = hub.default_hub()
            sync = vault.registry
            if action=="forget":
                with vault.lock,vault.conn:
                    vault.conn.execute("DELETE FROM org_pending WHERE id=?",(str(options.get("id","")),))
            if action in ("enable","disable"):
                sync.enable(action=="enable")
            if action=="run":
                sync.run(manual=True)
            if action=="complete":
                sync.complete()
            if action in ("target-on","target-off"):
                sync.planner.enable(action=="target-on")
            if action!="status":
                vault.foundry.log_audit("ORG_SYNC",action,actor=principal["actor"],clearance="CLASSIFIED")
            pending = sync.mem.pending(options.get("sanitized") is not False)
            sync.planner.annotate(pending["entries"])
            self.json(dict(sources=sync.status(),target=sync.planner.state(),resources=POOL.status(),**pending))
        elif route==["api","hub","organizations","import"] and self.command=="POST":
            principal = self.hub_auth("ingest",wants_classified=True)
            rows = json.loads(self.body(8*1024*1024))
            if not isinstance(rows,list) or len(rows)>20000:
                raise ValueError("Нужен массив до 20 000 записей.")
            vault = hub.default_hub()
            added = org_memory.Memory(vault).save(rows)
            vault.foundry.log_audit("ORG_HISTORY_IMPORT","confirmed",actor=principal["actor"],
                                    details={"added":added},clearance="CLASSIFIED")
            self.json({"added":added})
        elif route==["api","hub","organizations","lookup"] and self.command=="POST":
            self.hub_auth("read:classified",wants_classified=True)
            options = json.loads(self.body(8192))
            if not isinstance(options,dict):
                raise ValueError("Проверьте запрос.")
            memory = org_memory.Memory(hub.default_hub())
            if options.get("org"):
                result = dict(org=options["org"],status="direct")
            else:
                lookup = memory.resolve
                if options.get("track") is True:
                    self.hub_auth("ingest",wants_classified=True)
                    lookup = memory.track
                result = lookup(options.get("fields"),asof=options.get("asof"))
            if result.get("org"):
                result["events"] = memory.history(result["org"])
                if options.get("sanitized") is not False:
                    result["org"] = "ORG-" + memory.idx("key",result["org"])[5:15]
                    for event in result["events"]:
                        event.pop("org",None)
                        event["value"] = "REF-" + memory.idx(event["field"],event["value"])[5:15]
                        event["source"] = "SRC-" + memory.idx("source",event["source"])[5:15]
            self.json(result)
        elif route in (["api","discover-layouts"],["api","link-layouts"],["api","hub","organizations","compare"]) and self.command=="POST":
            memory = None
            if route[1]=="hub":
                self.hub_auth("read:classified",wants_classified=True)
                memory = org_memory.Memory(hub.default_hub())
            def extract(data):
                with LOCK,pymupdf.open(stream=data,filetype="pdf") as pdf:
                    if not len(pdf) or pdf.needs_pass:
                        raise ValueError("Нужен доступный PDF с текстовым слоем.")
                    lines,failed = page_lines(pdf[0],words=pdf[0].get_text("words"))
                    if failed or not lines:
                        raise ValueError("Не удалось прочитать первую страницу PDF.")
                    return lines
            data = self.body(MAX_BYTES)
            if route[1]=="discover-layouts":
                samples = discovery.read_pack(data,extract)
                self.json(discovery.discover(samples,TEXT_CATEGORIES))
            else:
                # A length-prefixed JSON header followed by the unmodified PDFs.
                size = int.from_bytes(data[:4],"big")
                if not 0<size<=163840:
                    raise ValueError("Проверьте заголовок пакета.")
                header = json.loads(data[4:4+size])
                sizes = header.get("sizes") if isinstance(header,dict) else None
                if (not isinstance(sizes,list) or not 2<=len(sizes)<=40 or
                        not all(type(n)==int and n>0 for n in sizes) or sum(sizes)+size+4!=len(data)):
                    raise ValueError("Выберите от 2 до 40 PDF общей величиной до 32 МБ.")
                layouts = layout_modules.validate(header.get("layouts"),TEXT_CATEGORIES)
                offset = size+4
                pages = []
                for n in sizes:
                    pages.append(extract(data[offset:offset+n]))
                    offset += n
                track = memory is not None and header.get("track") is True
                labels = header.get("labels")
                if track:
                    self.hub_auth("ingest",wants_classified=True)
                    if (not isinstance(labels,list) or len(labels)!=len(pages)
                            or not all(isinstance(v,str) and 1<=len(v)<=255 for v in labels)):
                        raise ValueError("Проверьте названия документов.")
                self.json({"links":form_learning.relationships(pages,layouts,memory=memory,track=track,labels=labels)})
        elif route == ["api","check-layout"] and self.command=="POST":
            layouts = layout_modules.validate(json.loads(self.body(163840)),TEXT_CATEGORIES)
            self.json({"layouts":layouts,"groups":layout_modules.library_groups(layouts)})
        elif route[:2] == ["api","learn-layout"] and len(route)==3 and self.command=="POST":
            (data,info) = get_document(route[2], workspace_id=self.request_workspace())
            examples = json.loads(self.body(196608))
            pending = []
            reviewing = isinstance(examples,dict)
            if reviewing:
                pending = layout_modules.validate(examples.get("pending"),TEXT_CATEGORIES)
                examples = examples.get("masks")
            if info["kind"]!="pdf" or not isinstance(examples,list) or not 1<=len(examples)<=128:
                raise ValueError("Выберите от 1 до 128 масок в PDF.")
            grouped = {}
            for row in examples:
                if (not isinstance(row,dict) or type(row.get("page")) is not int
                        or not 0<=row["page"]<len(info["pages"]) or not isinstance(row.get("kind"),str)
                        or "box" not in row):
                    raise ValueError("Проверьте разметку страницы.")
                grouped.setdefault(row["page"],[]).append((media.checked_box(row["box"]),row["kind"]))
            if reviewing and len(grouped)!=1:
                raise ValueError("Проверяйте одну страницу за раз.")
            if len(grouped)>12:
                raise ValueError("Выберите до 12 разных образцов страниц.")
            generated = {}
            with LOCK,pymupdf.open(stream=data,filetype="pdf") as pdf:
                for number,masks in grouped.items():
                    lines,failed = page_lines(pdf[number])
                    if failed:
                        raise ValueError("Ошибка OCR на странице "+str(number+1))
                    if reviewing:
                        proof = discovery.review(lines,masks,pending)
                        proof["document"] = sha256(data).hexdigest()
                        if proof["checked"]:
                            self.json(proof)
                            return
                    layout,_ = layout_modules.learn(lines,masks,TEXT_CATEGORIES)
                    generated[layout["id"]] = layout
            if reviewing:
                proof["candidate"] = layout
                self.json(proof)
            else:
                self.json({"layouts":list(generated.values())})
        elif len(route) == 4 and route[:2] == ["api", "learn"] and self.command == "POST":
            (data, info), number = get_document(route[2], workspace_id=self.request_workspace()), int(route[3])
            options = json.loads(self.body(1024))
            if (not isinstance(options, dict) or not isinstance(options.get("kind"), str)
                    or options["kind"] not in TEXT_CATEGORIES or "box" not in options
                    or not 0 <= number < len(info["pages"]) or info["kind"] == "video"):
                raise ValueError("Выберите поле на странице PDF или фото.")
            box = media.checked_box(options["box"])
            if info["kind"] == "photo":
                image = media.picture(data)
                image.thumbnail((2400, 2400))
                lines, failed = form_ocr(image)
            else:
                with LOCK, pymupdf.open(stream=data, filetype="pdf") as pdf:
                    lines, failed = page_lines(pdf[number])
            if failed:
                raise ValueError("Не удалось прочитать подпись поля.")
            self.json(document_modules.learn(lines, box, options["kind"], TEXT_CATEGORIES))
        elif len(route) == 4 and route[:2] == ["api", "scan"] and self.command == "POST":
            ws_id = self.request_workspace()
            (data, info), number = get_document(route[2], workspace_id=ws_id), int(route[3])
            options = json.loads(self.body(196608))
            if not isinstance(options, dict):
                raise ValueError("Некорректные настройки поиска.")
            if not 0 <= number < len(info["pages"]):
                raise ValueError("Страница недоступна.")
            if "rizzo" in options and not isinstance(options["rizzo"], bool):
                raise ValueError("Некорректная настройка детектора Rizzo.")
            use_rizzo = options.get("rizzo") is True
            modules = document_modules.compile_modules(options.get("modules", []), TEXT_CATEGORIES)
            modules.extend(phrase_index.compile_dictionaries(options.get("dictionaries", {}), TEXT_CATEGORIES,
                                                           review_names=options.get("reviewNameVariants") is True))
            layouts = layout_modules.validate(options.get("layouts",[]),TEXT_CATEGORIES)
            use_model = not RULES_ONLY and options.get("model") is True
            categories = scan_categories(options)
            text = categories & TEXT_CATEGORIES
            review = options.get("reviewIndirect") is True and "other" in text
            if info["kind"] == "video":
                objects = categories & media.OBJECT_CATEGORIES
                self.json({"findings": media.video_findings(data, info, objects), "model": "off"})
            elif info["kind"] == "photo":
                self.json(scan_photo(data, use_model, categories, modules=modules, review_indirect=review))
            elif not text:
                self.json({"findings": [], "model": "off", "ocrFailed": False})
            else:
                with LOCK, pymupdf.open(stream=data, filetype="pdf") as pdf:
                    lines, ocr_failure, email_options = scan_text_inputs(pdf[number], text, review_indirect=review)
                email_options["review_indirect"] = review
                result = scan_layout(number,lines,use_model,text,modules,email_options,layouts,
                                     options.get("templateOnly") is True,ocr_failure,options.get("layoutStats"))
                req_packs = options.get("packIds")
                if isinstance(req_packs, list) and req_packs:
                    wanted = {str(x).strip() for x in req_packs if isinstance(x, str)}
                    active_packs = [p for p in salmon_packs.load_builtin_packs() if p["id"] in wanted]
                    if active_packs:
                        with perf_metrics.PERF_TRACKER.measure("pack_detection", operation="api_scan"):
                            pack_hits = salmon_packs.scan_lines_with_packs(lines, active_packs, categories=text)
                        existing_boxes = {(f.get("kind"), tuple(f.get("box") or ())) for f in result["findings"]}
                        for ph in pack_hits:
                            key = (ph["kind"], tuple(ph["box"]))
                            if key in existing_boxes:
                                continue
                            finding = {
                                "page": number,
                                "box": ph["box"],
                                "kind": ph["kind"],
                                "label": LABELS.get(ph["kind"], ph["kind"]),
                                "text": ph["text"],
                                "source": ph["source"],
                                "reviewOnly": bool(ph.get("reviewOnly")),
                            }
                            ev = evidence_contract.adapt_pack_finding(
                                finding,
                                pack_id=ph["packId"],
                                pack_version=ph["packVersion"],
                                ocr_used=bool(email_options.get("raster_text")),
                                workspace_id=ws_id,
                                checksum_valid=ph.get("checksumValid"),
                            )
                            finding["evidence"] = ev.to_ui_meta()
                            result["findings"].append(finding)
                            existing_boxes.add(key)
                if use_rizzo:
                    try:
                        import rizzo_detector as _rizzo
                    except ModuleNotFoundError:
                        result["rizzo"] = "unavailable"
                        result["rizzoMeta"] = {
                            "detectorId": "model:rizzo-pii",
                            "status": "unavailable",
                            "ok": False,
                            "errorCode": "NOT_PACKAGED",
                            "containsPii": False,
                        }
                    else:
                        rz_res = _rizzo.augment_pdf_findings(
                            pdf_bytes=data,
                            page_number=number,
                            lines=lines,
                            baseline_findings=result["findings"],
                            categories=text,
                            labels_map=LABELS,
                            enabled=True,
                            ocr_used=bool(email_options.get("raster_text")),
                            ocr_failed=bool(ocr_failure),
                            projection=email_options.get("projection"),
                            workspace_id=ws_id,
                        )
                        result["findings"] = rz_res.findings
                        result["rizzo"] = rz_res.status
                        result["rizzoMeta"] = rz_res.to_safe_meta()
                if ("identifier" in text and not ocr_failure and not result["templateHits"]
                        and not email_options.get("projection")):
                    result["unfamiliar"] = discovery.unfamiliar(lines,layouts)
                self.json(result)
        elif len(route) == 3 and route[:2] == ["api", "export"] and self.command == "POST":
            data, info = get_document(route[2], workspace_id=self.request_workspace())
            options = json.loads(self.body(3 * 1024 * 1024))
            if info["kind"] == "photo":
                self.send(media.export_photo(data, options), "image/png", attachment="redacted.png")
            elif info["kind"] == "video":
                if not isinstance(options, dict):
                    raise ValueError("Некорректные настройки экспорта.")
                output = media.export_video(data, info, options.get("masks"), options.get("audio") is True)
                self.send(output, "video/mp4", attachment="redacted.mp4")
            else:
                self.send(export_pdf(data, options), "application/pdf", attachment="redacted.pdf")
        elif len(route) == 3 and route[:2] == ["api", "close"] and self.command == "POST":
            close_document(route[2], workspace_id=self.request_workspace())
            self.json({})
        elif route == ["api", "hub", "security", "status"] and self.command == "GET":
            vault_hub = hub.default_hub()
            principal = vault_hub.rbac.resolve_principal(self.extract_token())
            can_manage = "rbac:manage" in principal["permissions"]
            self.json({
                "principal": principal,
                "vault": vault_hub.vault.status(),
                "anonymousRole": vault_hub.rbac.get_anonymous_role(),
                "egressMode": vault_hub.rbac.get_egress_mode(),
                "roles": list(security.ROLES),
                "tokens": vault_hub.rbac.list_tokens() if can_manage else [],
            })
        elif route == ["api", "hub", "security", "egress"] and self.command == "POST":
            principal = self.hub_auth("rbac:manage")
            options = json.loads(self.body(2 * 1024))
            if not isinstance(options, dict):
                raise ValueError("Некорректная политика egress.")
            self.json(hub.default_hub().rbac.set_egress_mode(
                str(options.get("egressMode", "STRICT_ALLOWLIST")), actor=principal["actor"]
            ))
        elif route == ["api", "hub", "security", "rotate-key"] and self.command == "POST":
            principal = self.hub_auth("vault:manage")
            options = json.loads(self.body(4 * 1024)) if int(self.headers.get("Content-Length", "0")) else {}
            pw = str(options.get("passphrase", "")) if isinstance(options, dict) else ""
            self.json(hub.default_hub().rotate_master_key(pw, actor=principal["actor"]))
        elif route == ["api", "hub", "security", "backup"] and self.command == "GET":
            self.hub_auth("vault:manage")
            payload = hub.default_hub().export_encrypted_backup()
            self.send(payload, "application/zip", attachment="salmon-encrypted-backup.zip")
        elif route == ["api", "hub", "security", "ticket"] and self.command == "POST":
            principal = self.hub_auth("read:declassified")
            options = json.loads(self.body(4 * 1024))
            if not isinstance(options, dict) or not str(options.get("target", "")).startswith("/api/"):
                raise ValueError("Укажите корректный target path (/api/...).")
            self.json(hub.default_hub().rbac.create_download_ticket(principal, str(options["target"])))
        elif route == ["api", "hub", "security", "tokens"] and self.command == "POST":
            principal = self.hub_auth("rbac:manage")
            options = json.loads(self.body(4 * 1024))
            if not isinstance(options, dict):
                raise ValueError("Некорректные параметры токена RBAC.")
            self.json(hub.default_hub().rbac.create_token(
                str(options.get("label", "")),
                str(options.get("role", "CONTRACTOR")),
                actor_name=str(options.get("actor", "")),
                ttl_hours=options.get("ttlHours"),
                created_by=principal["actor"],
            ))
        elif route == ["api", "hub", "security", "revoke"] and self.command == "POST":
            principal = self.hub_auth("rbac:manage")
            options = json.loads(self.body(2 * 1024))
            if not isinstance(options, dict) or options.get("id") is None:
                raise ValueError("Укажите id токена для отзыва.")
            self.json(hub.default_hub().rbac.revoke_token(int(options["id"]), actor=principal["actor"]))
        elif route == ["api", "hub", "security", "policy"] and self.command == "POST":
            principal = self.hub_auth("rbac:manage")
            options = json.loads(self.body(2 * 1024))
            if not isinstance(options, dict):
                raise ValueError("Некорректная политика RBAC.")
            self.json(hub.default_hub().rbac.set_anonymous_role(
                str(options.get("anonymousRole", "ADMIN")), actor=principal["actor"]
            ))
        elif route == ["api", "hub", "security", "lock"] and self.command == "POST":
            principal = self.hub_auth("vault:manage")
            st = hub.default_hub().vault.lock()
            hub.default_hub().foundry.log_audit("VAULT_LOCK", "memory_keys_wiped", actor=principal["actor"])
            self.json({"vault": st})
        elif route == ["api", "hub", "security", "unlock"] and self.command == "POST":
            principal = self.hub_auth("read:classified")
            options = json.loads(self.body(4 * 1024)) if int(self.headers.get("Content-Length", "0")) else {}
            pw = str(options.get("passphrase", "")) if isinstance(options, dict) else ""
            st = hub.default_hub().vault.unlock(pw)
            hub.default_hub().foundry.upgrade_norway_records()
            hub.default_hub().foundry.log_audit("VAULT_UNLOCK", st["keyMode"], actor=principal["actor"], clearance="CLASSIFIED")
            self.json({"vault": st})
        elif route == ["api", "hub", "security", "mode"] and self.command == "POST":
            principal = self.hub_auth("vault:manage")
            options = json.loads(self.body(4 * 1024))
            if not isinstance(options, dict):
                raise ValueError("Некорректные параметры защиты мастер-ключа.")
            st = hub.default_hub().vault.set_protection_mode(
                str(options.get("mode", "dpapi")), str(options.get("passphrase", ""))
            )
            hub.default_hub().foundry.log_audit("VAULT_KEY_MODE", st["keyMode"], actor=principal["actor"], clearance="CLASSIFIED")
            self.json({"vault": st})
        elif route == ["api", "hub", "security", "migrate"] and self.command == "POST":
            self.hub_auth("vault:manage")
            self.json(hub.default_hub().migrate_encrypt_at_rest())
        elif route == ["api", "hub", "stats"] and self.command == "GET":
            principal = self.hub_auth("read:declassified")
            query = parse_qs(urlsplit(self.path).query)
            ws_id = self._effective_workspace_for_query(principal, query.get("workspace", [None])[0])
            self.json(hub.default_hub().stats(workspace_id=ws_id))
        elif route == ["api", "hub", "sources"] and self.command == "GET":
            query = parse_qs(urlsplit(self.path).query)
            sanitized = query.get("sanitized", ["1"])[0] != "0"
            ws_id = query.get("workspace", ["default"])[0]
            self.hub_ws_auth("read:declassified", ws_id, wants_classified=not sanitized)
            self.json({"sources": hub.default_hub().list_sources(sanitized=sanitized, workspace_id=ws_id)})
        elif len(route) == 4 and route[:3] == ["api", "hub", "source"] and self.command == "GET":
            query = parse_qs(urlsplit(self.path).query)
            sanitized = query.get("sanitized", ["1"])[0] != "0"
            principal = self.hub_auth("read:declassified", wants_classified=not sanitized)
            src_data = hub.default_hub().get_source(int(route[3]), sanitized=sanitized)
            hub.default_hub().gateway.authorize_workspace(principal, src_data.get("workspaceId", "default"))
            self.json(src_data)
        elif route == ["api", "hub", "entities"] and self.command == "GET":
            query = parse_qs(urlsplit(self.path).query)
            kind = query.get("kind", [None])[0]
            if kind and kind not in (SCAN_CATEGORIES | hub.OPERATIONAL_CATEGORIES):
                raise ValueError("Некорректная категория сущности.")
            min_sources = int(query.get("min_sources", ["1"])[0])
            sanitized = query.get("sanitized", ["0"])[0] == "1"
            ws_id = query.get("workspace", [None])[0]
            if ws_id is not None:
                self.hub_ws_auth("read:declassified", ws_id, wants_classified=not sanitized)
            else:
                self.hub_auth("read:declassified", wants_classified=not sanitized)
            self.json({"entities": hub.default_hub().entities(kind=kind, min_sources=min_sources, sanitized=sanitized, workspace_id=ws_id)})
        elif route == ["api", "hub", "graph"] and self.command == "GET":
            query = parse_qs(urlsplit(self.path).query)
            focus = query.get("focus", [None])[0]
            sanitized = query.get("sanitized", ["1"])[0] != "0"
            ws_id = query.get("workspace", [None])[0]
            if ws_id is not None:
                self.hub_ws_auth("read:declassified", ws_id, wants_classified=not sanitized)
            else:
                self.hub_auth("read:declassified", wants_classified=not sanitized)
            self.json(hub.default_hub().graph(
                focus_entity_id=int(focus) if focus else None,
                sanitized=sanitized,
                workspace_id=ws_id,
            ))
        elif route == ["api", "hub", "timeline"] and self.command == "GET":
            query = parse_qs(urlsplit(self.path).query)
            sanitized = query.get("sanitized", ["1"])[0] != "0"
            ws_id = query.get("workspace", [None])[0]
            if ws_id is not None:
                self.hub_ws_auth("read:declassified", ws_id, wants_classified=not sanitized)
            else:
                self.hub_auth("read:declassified", wants_classified=not sanitized)
            self.json({"events": hub.default_hub().timeline(sanitized=sanitized, workspace_id=ws_id)})
        elif len(route) == 4 and route[:3] == ["api", "hub", "dossier"] and self.command == "GET":
            query = parse_qs(urlsplit(self.path).query)
            sanitized = query.get("sanitized", ["1"])[0] != "0"
            self.hub_auth("read:declassified", wants_classified=not sanitized)
            entity_id = int(route[3])
            if query.get("format", ["json"])[0] == "md":
                md = hub.default_hub().export_dossier(entity_id, sanitized=sanitized).encode("utf-8")
                self.send(md, "text/markdown; charset=utf-8", attachment=f"dossier-{entity_id}.md")
            else:
                self.json(hub.default_hub().object_dossier(entity_id, sanitized=sanitized))
        elif route == ["api", "hub", "connectors"] and self.command == "GET":
            self.hub_auth("lineage:read")
            self.json({"connectors": hub.default_hub().list_connectors()})
        elif route == ["api", "hub", "connectors", "norway"] and self.command == "POST":
            principal = self.hub_auth("ingest")
            options = json.loads(self.body(8 * 1024))
            if not isinstance(options, dict):
                raise ValueError("Некорректные параметры коннектора норвежских госданных.")
            hub.default_hub().rbac.check_external_egress("norway_open_data", "https://data.brreg.no", actor=principal["actor"])
            raw_orgnrs = options.get("orgnrs")
            if isinstance(raw_orgnrs, str):
                raw_orgnrs = [x.strip() for x in raw_orgnrs.replace(";", ",").split(",") if x.strip()]
            self.json(norway_open_data.ingest_norway_open_data(
                hub.default_hub(),
                company_query=str(options.get("query", "")),
                orgnrs=raw_orgnrs if isinstance(raw_orgnrs, list) and raw_orgnrs else None,
                municipality=str(options.get("municipality", "")),
                nace=str(options.get("nace", "")),
                company_limit=int(options.get("companyLimit", 10)),
                tender_query=str(options.get("tenderQuery", "")),
                tender_limit=int(options.get("tenderLimit", 8)),
                doffin_api_key=str(options.get("doffinApiKey", "") or os.environ.get("DOFFIN_API_KEY", "")),
                archive_dir=media.WORK / "norway-open-data",
                use_model=bool(options.get("useModel", False)) and model_available(),
            ))
        elif route == ["api", "hub", "connectors"] and self.command == "POST":
            self.hub_auth("ingest")
            options = json.loads(self.body(8 * 1024))
            if not isinstance(options, dict) or not str(options.get("path", "")).strip():
                raise ValueError("Укажите путь локальной папки для коннектора.")
            conn_info = hub.default_hub().register_connector(str(options["path"]), options.get("label"))
            synced = hub.default_hub().sync_connectors(conn_info["id"], use_model=model_available())
            self.json({"connector": conn_info, "sync": synced[0] if synced else None})
        elif route == ["api", "hub", "sync"] and self.command == "POST":
            self.hub_auth("ingest")
            options = json.loads(self.body(4 * 1024)) if int(self.headers.get("Content-Length", "0")) else {}
            cid = options.get("id") if isinstance(options, dict) else None
            self.json({"synced": hub.default_hub().sync_connectors(cid, use_model=model_available())})
        elif route == ["api", "hub", "merge"] and self.command == "POST":
            self.hub_auth("verify")
            options = json.loads(self.body(4 * 1024))
            if not isinstance(options, dict):
                raise ValueError("Некорректные параметры слияния объектов.")
            self.json(hub.default_hub().merge_entities(options.get("primaryId"), options.get("secondaryId")))
        elif route == ["api","hub","v1","records"] and self.command=="POST":
            def unique_fields(pairs):
                result = dict(pairs)
                if len(result)!=len(pairs):
                    raise ValueError("Повторяющиеся ключи JSON.")
                return result
            try:
                payload = json.loads(self.body(4*1024*1024),object_pairs_hook=unique_fields)
            except RecursionError:
                raise ValueError("Слишком глубокая структура JSON.") from None
            query = parse_qs(urlsplit(self.path).query)
            ws_id = query.get("workspace", ["default"])[0] or "default"
            self.hub_ws_auth("ingest", ws_id)
            self.json(hub.default_hub().ingest_records(payload, workspace_id=ws_id))
        elif route == ["api","hub","v1","context"] and self.command=="POST":
            principal = self.hub_auth("read:declassified")
            options = json.loads(self.body(16384))
            if not isinstance(options,dict) or set(options)-{"query","limit","budget","workspaceId"} or "query" not in options:
                raise ValueError("Нужен запрос к обезличенным данным.")
            ws_id = self._effective_workspace_for_query(principal, options.pop("workspaceId", None))
            self.json(hub.default_hub().evidence_context(**options, workspace_id=ws_id))
        elif route == ["api", "hub", "ask"] and self.command == "POST":
            options = json.loads(self.body(16 * 1024))
            if not isinstance(options, dict):
                raise ValueError("Некорректный аналитический запрос.")
            sanitized = options.get("sanitized", True) is not False
            ws_id = str(options.get("workspaceId") or "default")
            self.hub_ws_auth("read:declassified", ws_id, wants_classified=not sanitized)
            self.json(hub.default_hub().ask(
                str(options.get("question", "")),
                sanitized=sanitized,
                use_model=options.get("model", True) is not False,
                workspace_id=ws_id,
            ))
        elif route == ["api", "hub", "cloud-bridge"] and self.command == "POST":
            options = json.loads(self.body(32 * 1024))
            if not isinstance(options, dict):
                raise ValueError("Некорректный запрос Cloud Bridge.")
            ws_id = str(options.get("workspaceId") or "default")
            if "rehydrate" in options:
                self.hub_ws_auth("read:classified", ws_id, wants_classified=True)
                self.json({"text": hub.default_hub().rehydrate_pseudonyms(str(options.get("rehydrate", "")), workspace_id=ws_id)})
            else:
                self.hub_ws_auth("read:declassified", ws_id)
                self.json(hub.default_hub().prepare_cloud_bridge(str(options.get("question", "")), workspace_id=ws_id))
        elif route == ["api", "hub", "ingest-url"] and self.command == "POST":
            self.hub_auth("ingest")
            options = json.loads(self.body(8 * 1024))
            if not isinstance(options, dict) or not str(options.get("url", "")).strip():
                raise ValueError("Укажите URL источника.")
            self.json(hub.default_hub().ingest_url(str(options["url"]), use_model=model_available()))
        elif route == ["api", "hub", "ingest-imap"] and self.command == "POST":
            self.hub_auth("ingest")
            options = json.loads(self.body(8 * 1024))
            if not isinstance(options, dict):
                raise ValueError("Некорректные параметры IMAP.")
            ingested = hub.default_hub().ingest_imap(
                str(options.get("host", "")),
                str(options.get("username", "")),
                str(options.get("password", "")),
                port=int(options.get("port", 993)),
                folder=str(options.get("folder", "INBOX")),
                limit=int(options.get("limit", 15)),
                unread_only=bool(options.get("unreadOnly", False)),
                use_model=model_available(),
            )
            self.json({"ingested": len(ingested), "sources": ingested})
        elif route == ["api", "hub", "packet"] and self.command == "GET":
            principal = self.hub_auth("export:declassified")
            query = parse_qs(urlsplit(self.path).query)
            ws_id = self._effective_workspace_for_query(principal, query.get("workspace", [None])[0])
            focus = query.get("focus", [None])[0]
            entity_id = int(focus) if focus else None
            fname = f"declassified-entity-{entity_id}.zip" if entity_id else "declassified-vault-packet.zip"
            payload = hub.default_hub().export_packet_zip(entity_id=entity_id, workspace_id=ws_id)
            self.send(payload, "application/zip", attachment=fname)
        elif route == ["api", "hub", "conflicts"] and self.command == "GET":
            principal = self.hub_auth("read:declassified")
            query = parse_qs(urlsplit(self.path).query)
            ws_id = self._effective_workspace_for_query(principal, query.get("workspace", [None])[0])
            self.json({"conflicts": hub.default_hub().foundry.detect_conflicts(workspace_id=ws_id)})
        elif len(route) == 5 and route[:3] == ["api", "hub", "source"] and route[4] == "delete" and self.command == "POST":
            principal = self.hub_auth("ingest")
            sid = int(route[3])
            src_row = hub.default_hub().get_source(sid, include_text=False)
            ws_id = src_row.get("workspaceId", "default")
            hub.default_hub().gateway.authorize_workspace(principal, ws_id)
            self.json(hub.default_hub().delete_source(sid, workspace_id=ws_id, actor=principal["actor"]))
        elif len(route) == 5 and route[:3] == ["api", "hub", "source"] and route[4] == "supersede" and self.command == "POST":
            principal = self.hub_auth("ingest")
            old_sid = int(route[3])
            old_src = hub.default_hub().get_source(old_sid, include_text=False)
            ws_id = old_src.get("workspaceId", "default")
            hub.default_hub().gateway.authorize_workspace(principal, ws_id)
            query = parse_qs(urlsplit(self.path).query)
            raw_name = unquote(self.headers.get("X-Filename", old_src["name"]))
            use_model = query.get("model", ["0"])[0] == "1" and model_available()
            payload = self.body(media.VIDEO_LIMIT)
            self.json(hub.default_hub().ingest_bytes(
                raw_name, payload, use_model=use_model, categories=SCAN_CATEGORIES,
                workspace_id=ws_id, supersedes_id=old_sid,
            ))
        elif len(route) == 5 and route[:3] == ["api", "hub", "objects"] and route[4] == "correct" and self.command == "POST":
            principal = self.hub_auth("verify")
            options = json.loads(self.body(8 * 1024))
            if not isinstance(options, dict):
                raise ValueError("Некорректные данные исправления.")
            ws_id = self._effective_workspace_for_query(principal, options.get("workspaceId"))
            updates = options.get("updates") if isinstance(options.get("updates"), dict) else {
                k: v for k, v in options.items() if k in ("amount", "currency", "dueDate", "status", "title")
            }
            self.json(hub.default_hub().foundry.correct_domain_object(
                route[3], updates, actor=principal["actor"], note=str(options.get("note", "")), workspace_id=ws_id
            ))
        elif route == ["api", "hub", "objects"] and self.command == "GET":
            query = parse_qs(urlsplit(self.path).query)
            otype = query.get("type", [None])[0]
            sanitized = query.get("sanitized", ["1"])[0] != "0"
            ws_id = query.get("workspace", [None])[0]
            if ws_id is not None:
                self.hub_ws_auth("read:declassified", ws_id, wants_classified=not sanitized)
            else:
                principal = self.hub_auth("read:declassified", wants_classified=not sanitized)
                ws_id = self._effective_workspace_for_query(principal, None)
            limit = int(query.get("limit", ["100"])[0])
            self.json({"objects": hub.default_hub().foundry.list_domain_objects(
                object_type=otype, sanitized=sanitized, limit=limit, workspace_id=ws_id)})
        elif len(route) == 5 and route[:3] == ["api", "hub", "objects"] and route[4] == "history" and self.command == "GET":
            self.hub_auth("read:declassified")
            self.json({"links": hub.default_hub().foundry.norway_history(route[3])})
        elif route == ["api", "hub", "actions"] and self.command == "GET":
            query = parse_qs(urlsplit(self.path).query)
            status = query.get("status", ["OPEN"])[0]
            sanitized = query.get("sanitized", ["1"])[0] != "0"
            ws_id = query.get("workspace", [None])[0]
            if ws_id is not None:
                self.hub_ws_auth("read:declassified", ws_id, wants_classified=not sanitized)
            else:
                principal = self.hub_auth("read:declassified", wants_classified=not sanitized)
                ws_id = self._effective_workspace_for_query(principal, None)
            self.json({"actions": hub.default_hub().foundry.list_actions(status=status, sanitized=sanitized, workspace_id=ws_id)})
        elif len(route) == 4 and route[:3] == ["api", "hub", "actions"] and self.command == "POST":
            principal = self.hub_auth("actions:execute")
            options = json.loads(self.body(4 * 1024)) if int(self.headers.get("Content-Length", "0")) else {}
            decision = str(options.get("decision", "EXECUTED")) if isinstance(options, dict) else "EXECUTED"
            self.json(hub.default_hub().foundry.execute_action(int(route[3]), decision=decision, actor=principal["actor"]))
        elif route == ["api", "hub", "lineage"] and self.command == "GET":
            self.hub_auth("lineage:read")
            self.json(hub.default_hub().foundry.lineage())
        elif route == ["api", "hub", "metrics"] and self.command == "GET":
            principal = self.hub_auth("read:declassified")
            query = parse_qs(urlsplit(self.path).query)
            ws_id = self._effective_workspace_for_query(principal, query.get("workspace", [None])[0])
            self.json(hub.default_hub().foundry.metrics(workspace_id=ws_id))
        elif route == ["api", "hub", "verify"] and self.command == "POST":
            principal = self.hub_auth("verify")
            options = json.loads(self.body(8 * 1024))
            if not isinstance(options, dict):
                raise ValueError("Некорректные параметры проверки качества.")
            self.json(hub.default_hub().foundry.set_quality_verification(
                str(options.get("targetKind", "")),
                options.get("targetId"),
                str(options.get("status", "VERIFIED")),
                str(options.get("note", "")),
                actor=principal["actor"],
            ))
        elif route == ["api", "hub", "vtabs"] and self.command == "GET":
            self.hub_auth("lineage:read")
            self.json({"virtualTables": hub.default_hub().foundry.list_virtual_tables()})
        elif route == ["api", "hub", "vtabs"] and self.command == "POST":
            self.hub_auth("pipelines:manage")
            options = json.loads(self.body(8 * 1024))
            if not isinstance(options, dict):
                raise ValueError("Некорректные параметры виртуальной таблицы.")
            self.json(hub.default_hub().foundry.register_virtual_table(
                str(options.get("name", "")),
                str(options.get("path", "")),
                subtable=str(options.get("subtable", "")),
            ))
        elif route == ["api", "hub", "sql"] and self.command == "POST":
            options = json.loads(self.body(32 * 1024))
            if not isinstance(options, dict):
                raise ValueError("Некорректный SQL-запрос.")
            sanitized = options.get("sanitized", True) is not False
            principal = self.hub_auth("sql:declassified" if sanitized else "sql:classified", wants_classified=not sanitized)
            ws_id = self._effective_workspace_for_query(principal, options.get("workspaceId"))
            self.json(hub.default_hub().foundry.execute_readonly_sql(
                str(options.get("sql", "")),
                sanitized=sanitized,
                limit=int(options.get("limit", 200)),
                workspace_id=ws_id,
            ))
        elif len(route) == 4 and route[:3] == ["api", "hub", "dataset"] and self.command == "GET":
            query = parse_qs(urlsplit(self.path).query)
            ds_name = route[3]
            if ds_name == "training":
                self.hub_auth("export:training", wants_classified=True)
                data = hub.default_hub().foundry.export_verified_training_jsonl()
                self.send(data, "application/x-ndjson; charset=utf-8", attachment="verified-training.jsonl")
            else:
                fmt = query.get("fmt", ["csv"])[0]
                sanitized = query.get("sanitized", ["1"])[0] != "0"
                principal = self.hub_auth("export:declassified", wants_classified=not sanitized)
                ws_id = self._effective_workspace_for_query(principal, query.get("workspace", [None])[0])
                data, mime, fname = hub.default_hub().foundry.export_dataset(
                    ds_name, fmt=fmt, sanitized=sanitized, workspace_id=ws_id
                )
                self.send(data, mime, attachment=fname)
        elif len(route) == 4 and route[:3] == ["api", "hub", "webhook"] and self.command == "POST":
            self.hub_auth("ingest")
            payload = self.body(4 * 1024 * 1024)
            self.json(hub.default_hub().foundry.ingest_webhook_event(route[3], payload))
        elif route == ["api", "hub", "webhooks"] and self.command == "POST":
            self.hub_auth("pipelines:manage")
            options = json.loads(self.body(8 * 1024))
            if not isinstance(options, dict):
                raise ValueError("Некорректные параметры вебхука.")
            self.json(hub.default_hub().foundry.register_webhook(
                str(options.get("url", "")),
                str(options.get("label", "Webhook")),
                str(options.get("eventFilter", "*")),
            ))
        elif route == ["api", "hub", "pipelines"] and self.command == "GET":
            self.hub_auth("lineage:read")
            self.json({"pipelines": hub.default_hub().foundry.list_pipelines()})
        elif route == ["api", "hub", "pipelines"] and self.command == "POST":
            self.hub_auth("pipelines:manage")
            options = json.loads(self.body(16 * 1024))
            if not isinstance(options, dict):
                raise ValueError("Некорректное описание пайплайна.")
            self.json(hub.default_hub().foundry.save_pipeline(options))
        elif len(route) == 5 and route[:3] == ["api", "hub", "pipelines"] and route[4] == "run" and self.command == "POST":
            self.hub_auth("pipelines:manage")
            self.json(hub.default_hub().foundry.run_pipeline(route[3]))
        elif route == ["api", "hub", "hyperauto"] and self.command == "POST":
            self.hub_auth("pipelines:manage")
            options = json.loads(self.body(4 * 1024))
            if not isinstance(options, dict):
                raise ValueError("Укажите виртуальную таблицу для HyperAuto.")
            suggestion = hub.default_hub().foundry.hyperauto_suggest_pipeline(str(options.get("vtab", "")))
            if options.get("autoRun") is True:
                hub.default_hub().foundry.save_pipeline(suggestion)
                run_res = hub.default_hub().foundry.run_pipeline(suggestion["name"])
                self.json({"pipeline": suggestion, "run": run_res})
            else:
                self.json({"pipeline": suggestion})
        elif route == ["api", "hub", "rules"] and self.command == "GET":
            self.hub_auth("lineage:read")
            self.json({"rules": hub.default_hub().foundry.list_custom_rules()})
        elif route == ["api", "hub", "rules"] and self.command == "POST":
            self.hub_auth("pipelines:manage")
            options = json.loads(self.body(16 * 1024))
            if not isinstance(options, dict):
                raise ValueError("Некорректное описание бизнес-правила.")
            self.json(hub.default_hub().foundry.save_custom_rule(
                str(options.get("name", "")),
                str(options.get("sql", "")),
                action_type=str(options.get("actionType", "CUSTOM_RULE_ALERT")),
                severity=str(options.get("severity", "HIGH")),
            ))
        elif route == ["api", "hub", "simulate"] and self.command == "POST":
            options = json.loads(self.body(16 * 1024))
            if not isinstance(options, dict):
                raise ValueError("Некорректные параметры симуляции.")
            sanitized = options.get("sanitized", True) is not False
            self.hub_auth("read:declassified", wants_classified=not sanitized)
            self.json(hub.default_hub().foundry.simulate_scenario(
                options,
                sanitized=sanitized,
            ))
        elif len(route)==5 and route[:3]==["api","hub","reviewed-form"] and self.command=="POST":
            ws_id = self.request_workspace()
            self.hub_ws_auth("ingest", ws_id)
            data, info = get_document(route[3], workspace_id=ws_id)
            page = int(route[4])
            if info["kind"] not in ("photo","pdf") or not 0 <= page < len(info["pages"]):
                raise ValueError("Выберите страницу бланка.")
            fields = json.loads(self.body(128*1024))
            source = hub.default_hub().ingest_reviewed_form(data,page,fields)
            self.json({"id":source["id"],"count":source["entityCount"]})
        elif route == ["api", "hub", "ingest"] and self.command == "POST":
            query = parse_qs(urlsplit(self.path).query)
            ws_id = query.get("workspace", ["default"])[0]
            self.hub_ws_auth("ingest", ws_id)
            raw_name = unquote(self.headers.get("X-Filename", "document.txt"))
            use_model = query.get("model", ["1"])[0] == "1" and model_available()
            reprocess = query.get("reprocess", ["0"])[0] == "1"
            payload = self.body(media.VIDEO_LIMIT)
            self.json(hub.default_hub().ingest_bytes(
                raw_name, payload, use_model=use_model, categories=SCAN_CATEGORIES,
                reprocess=reprocess, workspace_id=ws_id,
            ))
        elif route == ["api", "hub", "search"] and self.command == "POST":
            options = json.loads(self.body(16 * 1024))
            if not isinstance(options, dict):
                raise ValueError("Некорректный поисковый запрос.")
            sanitized = options.get("sanitized", True) is not False
            ws_id = options.get("workspaceId")
            if ws_id is not None:
                ws_id = str(ws_id)
                self.hub_ws_auth("read:declassified", ws_id, wants_classified=not sanitized)
            else:
                self.hub_auth("read:declassified", wants_classified=not sanitized)
            results = hub.default_hub().search(
                str(options.get("query", "")),
                sanitized=sanitized,
                limit=int(options.get("limit", 20)),
                workspace_id=ws_id,
            )
            self.json({"results": results})
        # --- NDA Space & AI Privacy Gateway API (/api/gateway/*) ---
        elif route == ["api", "gateway", "workspaces"] and self.command == "GET":
            principal = self.hub_auth("read:declassified")
            self.json({"workspaces": hub.default_hub().gateway.list_workspaces(principal=principal)})
        elif route == ["api", "gateway", "workspaces"] and self.command == "POST":
            principal = self.hub_auth("rbac:manage")
            options = json.loads(self.body(16 * 1024))
            if not isinstance(options, dict) or not str(options.get("id", "")).strip():
                raise ValueError("Укажите id NDA-пространства.")
            ws = hub.default_hub().gateway.create_or_update_workspace(
                str(options["id"]),
                str(options.get("name") or options["id"]),
                description=str(options.get("description", "")),
                policy_mode=str(options.get("policyMode", "STRICT_NDA")),
                mask_orgs=options.get("maskOrgs"),
                mask_contracts=options.get("maskContracts"),
                mask_amounts=bool(options.get("maskAmounts", False)),
                require_model_verified=bool(options.get("requireModelVerified", False)),
                require_approval=bool(options.get("requireApproval", True)),
                allowed_providers=options.get("allowedProviders"),
                enabled_packs=options.get("enabledPacks"),
                actor=principal["actor"],
            )
            self.json(ws)
        elif len(route) == 5 and route[:3] == ["api", "gateway", "workspaces"] and route[4] == "terms" and self.command == "GET":
            principal, ws = self.hub_ws_auth("read:declassified", route[3])
            include_vals = "read:classified" in principal.get("permissions", ()) and not hub.default_hub().vault.is_locked
            self.json({"terms": hub.default_hub().gateway.list_custom_terms(ws["id"], include_values=include_vals)})
        elif len(route) == 5 and route[:3] == ["api", "gateway", "workspaces"] and route[4] == "terms" and self.command == "POST":
            _, ws = self.hub_ws_auth("ingest", route[3])
            options = json.loads(self.body(8 * 1024))
            if not isinstance(options, dict) or not str(options.get("term", "")).strip():
                raise ValueError("Укажите NDA-термин для шифрования и маскирования.")
            self.json(hub.default_hub().gateway.add_custom_term(
                ws["id"],
                str(options["term"]),
                kind=str(options.get("kind", "nda")),
                is_exception=bool(options.get("isException", False)),
            ))
        elif len(route) == 5 and route[:3] == ["api", "gateway", "workspaces"] and route[4] == "different-people" and self.command == "GET":
            _, ws = self.hub_ws_auth("read:declassified", route[3])
            self.json({"decisions": hub.default_hub().gateway.list_different_people(ws["id"])})
        elif len(route) == 5 and route[:3] == ["api", "gateway", "workspaces"] and route[4] == "different-people" and self.command == "POST":
            principal, ws = self.hub_ws_auth("ingest", route[3])
            options = json.loads(self.body(8 * 1024))
            if not isinstance(options, dict):
                raise ValueError("Укажите два имени для фиксации решения.")
            self.json(hub.default_hub().gateway.record_different_people(
                ws["id"],
                str(options.get("nameA", "")),
                str(options.get("nameB", "")),
                actor=principal["actor"],
            ))
        elif len(route) == 6 and route[:3] == ["api", "gateway", "workspaces"] and route[4:] == ["terms", "delete"] and self.command == "POST":
            _, ws = self.hub_ws_auth("ingest", route[3])
            options = json.loads(self.body(4 * 1024))
            if not isinstance(options, dict) or options.get("id") is None:
                raise ValueError("Укажите id NDA-термина.")
            self.json(hub.default_hub().gateway.delete_custom_term(ws["id"], int(options["id"])))
        elif len(route) == 5 and route[:3] == ["api", "gateway", "workspaces"] and route[4] == "grants" and self.command == "GET":
            self.hub_auth("rbac:manage")
            self.json({"grants": [g for g in hub.default_hub().gateway.list_workspace_grants() if g["workspaceId"] == route[3]]})
        elif len(route) == 5 and route[:3] == ["api", "gateway", "workspaces"] and route[4] == "grants" and self.command == "POST":
            principal = self.hub_auth("rbac:manage")
            options = json.loads(self.body(4 * 1024))
            if not isinstance(options, dict) or options.get("tokenId") is None:
                raise ValueError("Укажите tokenId для назначения доступа.")
            if options.get("revoke") is True:
                res = hub.default_hub().gateway.revoke_workspace_access(int(options["tokenId"]), route[3], actor=principal["actor"])
            else:
                res = hub.default_hub().gateway.grant_workspace_access(int(options["tokenId"]), route[3], actor=principal["actor"])
            self.json(res)
        elif route == ["api", "gateway", "providers"] and self.command == "GET":
            self.hub_auth("read:declassified")
            self.json({"providers": hub.default_hub().gateway.list_providers()})
        elif route == ["api", "gateway", "providers"] and self.command == "POST":
            principal = self.hub_auth("rbac:manage")
            options = json.loads(self.body(16 * 1024))
            if not isinstance(options, dict) or not str(options.get("name", "")).strip():
                raise ValueError("Укажите имя провайдера.")
            self.json(hub.default_hub().gateway.configure_provider(
                str(options["name"]),
                base_url=options.get("baseUrl"),
                model_name=options.get("modelName"),
                api_key=options.get("apiKey"),
                allowed_hosts=options.get("allowedHosts"),
                timeout_sec=options.get("timeoutSec"),
                max_payload_bytes=options.get("maxPayloadBytes"),
                enabled=options.get("enabled"),
                actor=principal["actor"],
            ))
        elif route == ["api", "gateway", "prepare"] and self.command == "POST":
            options = self.gateway_options({"workspaceId", "question", "provider", "messages", "includeRag",
                                            "useLocalModel", "referenceDate", "compareProviders"})
            ws_id = self.gateway_workspace(options) or "default"
            principal, _ = self.hub_ws_auth("read:declassified", ws_id)
            self.json(hub.default_hub().gateway.prepare_request(
                principal,
                options.get("question", ""),
                workspace_id=ws_id,
                provider=options.get("provider"),
                messages=options.get("messages"),
                include_rag=options.get("includeRag", True) is not False,
                use_local_model=options.get("useLocalModel", True) is not False,
                reference_date=options.get("referenceDate"),
                compare_providers=options.get("compareProviders"),
            ))
        elif route == ["api", "gateway", "execute"] and self.command == "POST":
            options = self.gateway_options({"workspaceId", "question", "provider", "messages", "includeRag",
                                            "useLocalModel", "requestId", "approvedPayloadHash"})
            if "requestId" in options:
                if not isinstance(options["requestId"], str) or not options["requestId"].strip():
                    raise ValueError("Expected a non-empty string requestId")
                if set(options) - {"requestId", "approvedPayloadHash", "workspaceId"}:
                    raise ValueError("A stored request cannot be combined with new payload fields")
            req_id = options["requestId"].strip() if "requestId" in options else ""
            approved = options.get("approvedPayloadHash")
            if not req_id:
                ws_id = self.gateway_workspace(options) or "default"
                principal, _ = self.hub_ws_auth("read:declassified", ws_id)
                prep = hub.default_hub().gateway.prepare_request(
                    principal,
                    options.get("question", ""),
                    workspace_id=ws_id,
                    provider=options.get("provider"),
                    messages=options.get("messages"),
                    include_rag=options.get("includeRag", True) is not False,
                    use_local_model=options.get("useLocalModel", True) is not False,
                )
                req_id = prep["requestId"]
                if approved is None and prep["decision"] in ("ALLOW", "MASK"):
                    approved = prep["approvalSha256"]
            else:
                principal = self.hub_auth("read:declassified")
            self.json(hub.default_hub().gateway.execute_request(
                principal, req_id, approved_payload_hash=approved, expected_workspace=self.gateway_workspace(options)
            ))
        elif route == ["api", "gateway", "compare"] and self.command == "POST":
            options = self.gateway_options({"workspaceId", "requestId", "providers", "approvedPayloadHash"})
            if not isinstance(options.get("requestId"), str) or not options["requestId"].strip():
                raise ValueError("Укажите requestId подготовленного пакета.")
            principal = self.hub_auth("read:declassified")
            self.json(hub.default_hub().gateway.compare_providers(
                principal,
                options["requestId"].strip(),
                options.get("providers", ["mock", "local"]),
                approved_payload_hash=options.get("approvedPayloadHash"), expected_workspace=self.gateway_workspace(options),
            ))
        elif route == ["api", "gateway", "rehydrate"] and self.command == "POST":
            options = self.gateway_options({"workspaceId", "text", "requestId"})
            if "requestId" in options and options["requestId"] is not None and (
                not isinstance(options["requestId"], str) or not options["requestId"].strip()
            ):
                raise ValueError("Expected a non-empty string requestId")
            ws_id = self.gateway_workspace(options) or "default"
            principal, _ = self.hub_ws_auth("read:classified", ws_id, wants_classified=True)
            self.json(hub.default_hub().gateway.rehydrate_scoped(
                ws_id,
                options.get("text", ""),
                request_id=options.get("requestId"),
                principal=principal,
            ))
        elif route == ["api", "gateway", "audit"] and self.command == "GET":
            query = parse_qs(urlsplit(self.path).query)
            ws_id = self.gateway_workspace({}) or query.get("workspace", [None])[0]
            self.hub_auth("lineage:read")
            self.json(hub.default_hub().gateway.list_audit(workspace_id=ws_id, limit=int(query.get("limit", ["100"])[0])))
        # --- OpenAI-compatible Local NDA Proxy (/v1/models, /v1/chat/completions) ---
        elif route == ["v1", "models"] and self.command == "GET":
            principal = self.hub_auth("read:declassified", require_token=True)
            workspaces = hub.default_hub().gateway.list_workspaces(principal=principal)
            now_ts = int(time.time())
            models = []
            for ws in workspaces:
                models.append({"id": f"salmon-nda/{ws['id']}", "object": "model", "created": now_ts, "owned_by": "salmon-nda-gateway"})
                models.append({"id": f"salmon-rag/{ws['id']}", "object": "model", "created": now_ts, "owned_by": "salmon-nda-gateway"})
            self.json({"object": "list", "data": models})
        elif route == ["v1", "chat", "completions"] and self.command == "POST":
            require_tok = self.headers.get("X-Redactor") != "local"
            principal = self.hub_auth("read:declassified", require_token=require_tok)
            options = json.loads(self.body(256 * 1024))
            ws_hdr = self.gateway_workspace({})
            prov_vals = [v.strip() for v in self.headers.get_all("X-Salmon-Provider", [])]
            if any(not v for v in prov_vals) or len({v.lower() for v in prov_vals}) > 1:
                raise ValueError("Invalid X-Salmon-Provider header")
            prov_hdr = prov_vals[0] if prov_vals else None
            rag_vals = [v.strip() for v in self.headers.get_all("X-Salmon-RAG", [])]
            if any(v not in ("0", "1") for v in rag_vals) or len(set(rag_vals)) > 1:
                raise ValueError("Invalid X-Salmon-RAG header")
            rag_hdr = bool(rag_vals and rag_vals[0] == "1")
            app_vals = [v.strip() for v in self.headers.get_all("X-Salmon-Approve-Hash", [])]
            if any(not v for v in app_vals) or len({v.lower() for v in app_vals}) > 1:
                raise ValueError("Invalid X-Salmon-Approve-Hash header")
            approve_hdr = app_vals[0] if app_vals else None
            completion = hub.default_hub().gateway.handle_openai_chat(
                principal, options, workspace_id=ws_hdr, provider=prov_hdr,
                include_rag=rag_hdr, approve_hash=approve_hdr,
            )
            if isinstance(options, dict) and options.get("stream") is True:
                import nda_gateway as _gw_mod
                content = completion["choices"][0]["message"]["content"]
                # Apply fragment-safe streaming rehydration check on whitespace-grouped chunks.
                reh = _gw_mod.StreamingAliasRehydrator(alias_map={}, allowed_tokens=set())
                parts = []
                buf = ""
                for tok in re.findall(r"\S+\s*|\s+", content or ""):
                    if buf and len(buf) + len(tok) > 64:
                        piece = reh.feed(buf)
                        if piece:
                            parts.append(piece)
                        buf = tok
                    else:
                        buf += tok
                if buf:
                    piece = reh.feed(buf)
                    if piece:
                        parts.append(piece)
                tail = reh.flush()
                if tail:
                    parts.append(tail)
                if not parts:
                    parts = [""]
                events = []
                for idx, piece in enumerate(parts):
                    delta = {"content": piece}
                    if idx == 0:
                        delta["role"] = "assistant"
                    chunk = {
                        "id": completion["id"],
                        "object": "chat.completion.chunk",
                        "created": completion["created"],
                        "model": completion["model"],
                        "choices": [{"index": 0, "delta": delta, "finish_reason": None}],
                    }
                    events.append(f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n")
                end_chunk = {
                    "id": completion["id"],
                    "object": "chat.completion.chunk",
                    "created": completion["created"],
                    "model": completion["model"],
                    "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                }
                events.append(f"data: {json.dumps(end_chunk, ensure_ascii=False)}\n\n")
                events.append("data: [DONE]\n\n")
                self.send("".join(events).encode("utf-8"), "text/event-stream; charset=utf-8")
            else:
                self.json(completion)
        else:
            self.json({"error": HTTPStatus.NOT_FOUND.phrase}, 404)


class LocalServer(ThreadingHTTPServer):
    def service_actions(self):
        with DOCUMENT_LOCK:
            now = time.monotonic()
            for token, entry in list(DOCUMENTS.items()):
                if entry[0] <= now:
                    del DOCUMENTS[token]


if __name__ == "__main__":
    hub.default_hub().start_auto_watch(20.0)
    print(f"http://{HOST}:{PORT}", flush=True)
    LocalServer((HOST, PORT), Handler).serve_forever()
