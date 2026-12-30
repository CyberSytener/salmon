from paths import *
import tesserocr, pymupdf as pdf, psutil, numpy as np
from PIL import Image

os.environ.update(
    PADDLE_PDX_CACHE_HOME=str(lab / "pdx"),
    PADDLE_HOME=str(lab / "paddlecache"),
    USERPROFILE=str(lab),
    HOME=str(lab),
)
from paddleocr import TextRecognition

rec = TextRecognition(
    model_name="latin_PP-OCRv5_mobile_rec",
    model_dir=str(lab / "latin_PP-OCRv5_mobile_rec"),
    device="cpu",
    cpu_threads=4,
    enable_mkldnn=False,
)
with tesserocr.PyTessBaseAPI(
    path=str(repo / "work/tessdata"), lang="rus+eng+nor"
) as api:
    for i, d in inputs(sys.argv[1]):
        o = read(local / (i + ".O0"))
        lines = o["lines"]
        t = ms()
        with pdf.open(
            stream=(local / (i + ".scan")).read_bytes(), filetype="pdf"
        ) as doc:
            pix = doc[0].get_pixmap(dpi=180)
            w, h = pix.width, pix.height
            image = Image.frombytes("RGB", (w, h), pix.samples)
        api.SetImage(image)
        api.SetSourceResolution(180)
        api.Recognize()
        it = api.GetIterator()
        conf = []
        if it:
            for v in tesserocr.iterate_level(it, tesserocr.RIL.WORD):
                conf.append(
                    (
                        v.BoundingBox(tesserocr.RIL.WORD),
                        v.Confidence(tesserocr.RIL.WORD),
                    )
                )
        from choose import overlap

        tries = changes = 0
        for key, (text, spans) in lines.items():
            out = ""
            updated = []
            prev = 0
            for l, r, b in spans:
                a = [round(v * dim) for v, dim in zip(b, [w, h, w, h])]
                c = max(
                    (score for box, score in conf if overlap(a, box) > 0.5), default=0
                )
                s = text[l:r]
                if c < 70:
                    tries += 1
                    x, y, u, v = a
                    crop = np.array(
                        image.crop(
                            (max(0, x - 4), max(0, y - 5), min(w, u + 4), min(h, v + 5))
                        )
                    )[:, :, ::-1].copy()
                    rr = rec.predict(crop)[0]
                    if rr["rec_score"] >= 0.8 and rr["rec_text"].strip():
                        changes += s != rr["rec_text"].strip()
                        s = rr["rec_text"].strip()
                out += text[prev:l]
                updated.append([len(out), len(out) + len(s), b])
                out += s
                prev = r
            lines[key] = [out + text[prev:], updated]
        save(
            local / (i + ".O3"),
            dict(
                lines=lines,
                dt=o["dt"] + ms() - t,
                ram=psutil.Process().memory_info().peak_wset,
                tries=tries,
                changes=changes,
            ),
        )
        print(i, tries, changes, flush=True)
