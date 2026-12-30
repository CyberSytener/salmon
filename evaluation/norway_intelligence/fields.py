from common import *
import re


def rect(spans, start, end):
    b = [r for x, y, r in spans if x < end and y > start]
    if b:
        return [
            min(c[0] for c in b),
            min(c[1] for c in b),
            max(c[2] for c in b),
            max(c[3] for c in b),
        ]


def fields(lines):
    for text, spans in lines.values():
        for m in re.finditer(r"[^|]+", text):
            part = m[0].strip()
            value = part.split(":", 1)[-1].strip()
            if not value:
                continue
            box = rect(spans, m.end() - len(m[0]) + m[0].rfind(value), m.end())
            if box:
                yield part, box


if __name__ == "__main__":
    import spacy, ctypes

    nlp = spacy.load("nb_core_news_sm", enable=["tok2vec", "ner"])
    for i in read(here / "plan.json")["order"]:
        lines = read(lab / (i + ".lines"))
        t = ms()
        boxes = []
        for doc, (_, spans) in zip(
            nlp.pipe(x[0] for x in lines.values()), lines.values()
        ):
            for e in doc.ents:
                b = rect(spans, e.start_char, e.end_char)
                if b and e.label_ == "PER":
                    boxes.append(["name", b, False])
        dt = ms() - t
        import ctypes.wintypes as w

        data = (ctypes.c_size_t * 12)()
        ctypes.windll.psapi.GetProcessMemoryInfo(
            ctypes.c_void_p(-1), ctypes.byref(data), ctypes.sizeof(data)
        )
        save(lab / (i + ".N5"), dict(boxes=boxes, dt=dt, ram=data[1]))
