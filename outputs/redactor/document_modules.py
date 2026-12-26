"""Bounded, declarative field detectors for PDF text and photo OCR."""
from functools import lru_cache
import re

VALUES = {
    "code": r"[\w]+(?:[./-][\w]+)*",
    "line": r"[^\r\n;|]+",
}


@lru_cache(maxsize=128)
def pattern(label, mode):
    words = r"[ \t]+".join(re.escape(word) for word in label.split())
    if is_shape(mode):
        symbols = {"A": r"[^\W\d_]", "9": r"\d"}
        token = "".join(symbols.get(c,re.escape(c)) for c in mode[6:])
        return re.compile(r"^" + words + r"[ \t]*[:№=][ \t]*(" + token + r")[ \t]*$", re.IGNORECASE)
    return re.compile(r"(?<!\w)" + words + r"(?:[ \t]*[:№=][ \t]*|[ \t]+)("
                      + VALUES[mode] + r")", re.IGNORECASE)


def compile_modules(items, allowed):
    if not isinstance(items, list) or len(items) > 32:
        raise ValueError("Допускается до 32 модулей.")
    result = []
    for item in items:
        if not isinstance(item, dict) or set(item) != {"label","kind","mode","enabled"}:
            raise ValueError("Неверный формат модуля.")
        label, kind, mode = item["label"], item["kind"], item["mode"]
        if (not isinstance(label,str) or not 1 <= len(label.strip()) <= 64
                or not label.isprintable() or not any(c.isalnum() for c in label)
                or not isinstance(kind,str) or kind not in allowed
                or not isinstance(mode,str) or (mode not in VALUES and not is_shape(mode)) or type(item["enabled"]) is not bool):
            raise ValueError("Проверьте подпись, категорию и режим модуля.")
        if item["enabled"]:
            result.append((label,kind,pattern(label,mode),mode))
    return result


def matches(text, modules, categories):
    for start,stop,kind,source,_ in detect(text,modules,categories):
        yield start,stop,kind,source


def detect(text, modules, categories):
    for label, kind, detector, mode in modules:
        if kind not in categories or mode == "dictionary":
            continue
        for match in detector.finditer(text):
            value = match[1].rstrip()
            if value:
                yield match.start(1), match.start(1)+len(value), kind, "Модуль · "+label, mode


SHAPE = re.compile(r"shape:([A9]+(?:[./-][A9]+)*)")
FIELD = re.compile(r"([\w][\w .()-]{1,63}?)\s*[:№=]\s*([^\s]+)\s*")


def is_shape(mode):
    return len(mode) <= 54 and SHAPE.fullmatch(mode) is not None


def learn(lines, box, kind, allowed):
    """Infer a bounded label and token format from a corrected mask."""
    chosen = []
    for text, spans in lines.values():
        inside = [(a,b) for a,b,(x,y,r,t) in spans
                  if box[0] <= (x+r)/2 <= box[2] and box[1] <= (y+t)/2 <= box[3]]
        if inside:
            chosen.append((text, inside))
    if len(chosen) != 1:
        raise ValueError("Выделите только значение одного поля.")
    text, inside = chosen[0]
    match = FIELD.fullmatch(text)
    if not match or len(inside)!=1 or inside[0]!=match.span(2):
        raise ValueError("Нужна строка вида «Номер заявки: AB-123». Выделите код без подписи.")
    label, value = match.groups()
    if any(c.isdigit() for c in label) or len(label.split())>5 or not any(c.isalpha() for c in label):
        raise ValueError("Подпись должна быть короткой и без цифр.")
    if not 3 <= len(value) <= 48 or not any(c.isdecimal() for c in value):
        raise ValueError("Нужен код длиной от 3 до 48 знаков с цифрами.")
    shape = "".join("9" if c.isdecimal() else "A" if c.isalpha() else c for c in value)
    mode = "shape:" + shape
    if not is_shape(mode):
        raise ValueError("Код может содержать буквы, цифры, точки, дефисы и косые черты.")
    item = dict(label=label,kind=kind,mode=mode,enabled=True)
    compiled = compile_modules([item],allowed)
    replacement = shape.replace("A","Z").replace("9","7")
    cases = [(text,value), (label.upper()+" = "+replacement,replacement),
             (label.lower()+": "+replacement,replacement),
             ("X "+text,None), (text+" 0",None), (text+"0",None),
             (label+":",None), ("X"+label+": "+value,None)]
    for sample, expected in cases:
        detected = [sample[i:j] for i,j,_,_ in matches(sample,compiled,allowed)]
        if detected != ([] if expected is None else [expected]):
            raise ValueError("Модуль не прошёл проверку границ.")
    return dict(field=item,tests=len(cases))

# Conservative CPU-only fallback for codes split into separate PDF/OCR lines.
# Coordinates here are fractions of the displayed page, never character offsets.
CLIENT_LABELS = (
    "Client number",
    "Customer number",
    "Kundenummer",
    "Kundenr.",
    "Номер клиента",
    "Код клиента",
    "Номер клієнта",
    "Код клієнта",
)
CLIENT_VALUE = re.compile(r"[0-9]{4,12}")
CLIENT_INLINE = re.compile(
    r"(?:"
    + "|".join(re.escape(s).replace(r"\ ", r"\s+") for s in CLIENT_LABELS)
    + r")(?:\s*[:=#№]\s*|\s+)([0-9]{4,12})",
    re.I,
)


def _key(text):
    return " ".join(text.rstrip(" :=#№").casefold().split())


def _direction(label, value):
    x, y, u, v = label
    a, b, c, d = value
    h = min(v - y, d - b)
    if h <= 0 or max(v - y, d - b) > 2.5 * h:
        return None
    if min(v, d) - max(y, b) >= 0.55 * h:
        if 0 <= a - u <= 0.18:
            return "справа"
        if 0 <= x - c <= 0.18:
            return "слева"
    if min(u, c) - max(x, a) >= 0.45 * min(u - x, c - a):
        if -0.25 * h <= b - v <= min(0.05, 2 * h):
            return "снизу"
        if -0.25 * h <= y - d <= min(0.05, 2 * h):
            return "сверху"
    return None


def spatial_fields(lines, modules, categories):
    """Match only whole labels and one unambiguous, format-checked value."""
    keys = {}
    if "identifier" in categories:
        keys.update({_key(s): [("identifier", CLIENT_VALUE)] for s in CLIENT_LABELS})
    for label, kind, detector, mode in modules:
        if kind in categories and is_shape(mode):
            keys.setdefault(_key(label), []).append((kind, detector))
    if not keys:
        return
    rows = []
    labels = []
    for line in lines.values():
        text, spans = line
        value = text.strip()
        if not value or not spans:
            continue
        start = len(text) - len(text.lstrip())
        if "identifier" in categories and (match := CLIENT_INLINE.fullmatch(value)):
            yield line, start + match.start(1), start + match.end(
                1
            ), "identifier", "Код клиента"
        if len(rows) >= 2048:
            continue
        box = (
            min(s[2][0] for s in spans),
            min(s[2][1] for s in spans),
            max(s[2][2] for s in spans),
            max(s[2][3] for s in spans),
        )
        if not (0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1):
            continue
        key = _key(value)
        if key in keys:
            labels.append((value.rstrip(" :=#№"), box, keys[key]))
        rows.append((line, value, start, box))
    if len(labels) > 128 or len(rows) >= 2048:
        return
    proposals = {}
    for label, anchor, detectors in labels:
        options = []
        for line, value, start, box in rows:
            if len(value) > 48 or not (direction := _direction(anchor, box)):
                continue
            for kind, detector in detectors:
                sample = value if detector is CLIENT_VALUE else label + ": " + value
                if detector.fullmatch(sample):
                    options.append(
                        (
                            box,
                            (
                                line,
                                start,
                                start + len(value),
                                kind,
                                "Поле · " + label + " · " + direction,
                            ),
                        )
                    )
                    break
        if len(options) == 1:
            box, hit = options[0]
            proposals[box] = hit if box not in proposals else None
    yield from (hit for hit in proposals.values() if hit)
