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
        if kind not in categories:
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
