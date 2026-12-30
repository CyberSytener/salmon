from paths import *
import psutil, pymupdf as pdf, numpy as np

os.environ.update(
    PADDLE_PDX_CACHE_HOME=str(lab / "pdx"),
    PADDLE_HOME=str(lab / "paddlecache"),
    USERPROFILE=str(lab),
    HOME=str(lab),
    OMP_NUM_THREADS="4",
)
mode, split = sys.argv[1:3]
if mode in ("O0", "native"):
    import server
if mode == "O1":
    from paddleocr import PaddleOCR

    paddle = PaddleOCR(
        text_detection_model_name="PP-OCRv5_mobile_det",
        text_detection_model_dir=str(lab / "PP-OCRv5_mobile_det"),
        text_recognition_model_name="latin_PP-OCRv5_mobile_rec",
        text_recognition_model_dir=str(lab / "latin_PP-OCRv5_mobile_rec"),
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        enable_mkldnn=False,
        cpu_threads=4,
        device="cpu",
        return_word_box=True,
    )
if mode == "O2":
    from rapidocr import RapidOCR, LangRec, ModelType, OCRVersion

    params = {
        "Global.use_cls": False,
        "Global.return_word_box": True,
        "Rec.lang_type": LangRec.LATIN,
        "EngineConfig.onnxruntime.intra_op_num_threads": 4,
        "EngineConfig.onnxruntime.inter_op_num_threads": 1,
    }
    for part, file in [
        ("Det", "ch_PP-OCRv5_det_mobile"),
        ("Rec", "latin_PP-OCRv5_rec_mobile"),
    ]:
        params.update(
            {
                part + ".model_type": ModelType.MOBILE,
                part + ".ocr_version": OCRVersion.PPOCRV5,
                part + ".model_path": str(lab / (file + ".onnx")),
            }
        )
    rapid = RapidOCR(params=params)
for i, d in inputs(split):
    t = ms()
    with pdf.open(
        stream=(local / (i + (".pdf" if mode == "native" else ".scan"))).read_bytes(),
        filetype="pdf",
    ) as doc:
        page = doc[0]
        if mode in ("native", "O0"):
            lines, failed = server.page_lines(page)
            assert not failed
            if mode == "native":
                assert "\n".join(x[0] for x in lines.values()) == d["text"]
        else:
            pix = page.get_pixmap(dpi=180)
            h, w = pix.height, pix.width
            img = (
                np.frombuffer(pix.samples, np.uint8).reshape(h, w, 3)[:, :, ::-1].copy()
            )
            if mode == "O2":
                r = rapid(img)
                if not (local / "rapid.debug").exists():
                    save(local / "rapid.debug", str(r.word_results)[:600])
                records = list(zip(r.txts, r.boxes, r.word_results))
            else:
                r = paddle.predict(img)[0]
                if not (local / "paddle.debug").exists():
                    save(
                        local / "paddle.debug",
                        {
                            k: str(v)[:350]
                            for k, v in r.items()
                            if "word" in k or "text" in k
                        },
                    )
                records = list(
                    zip(
                        r["rec_texts"],
                        r["rec_polys"],
                        [
                            [(s, 1, b) for s, b in zip(ss, bb)]
                            for ss, bb in zip(r["text_word"], r["text_word_boxes"])
                        ],
                    )
                )
            lines = {}
            for k, (text, box, words) in enumerate(records, 1):

                def norm(b):
                    a = np.array(b).reshape(-1, 2)
                    return [
                        float(a[:, 0].min() / w),
                        float(a[:, 1].min() / h),
                        float(a[:, 0].max() / w),
                        float(a[:, 1].max() / h),
                    ]

                spans = []
                pos = 0
                for word, conf, poly in words:
                    start = text.find(word, pos)
                    if start >= 0 and poly is not None:
                        pos = start + len(word)
                        spans.append((start, pos, norm(poly)))
                lines[k] = (text, spans or [(0, len(text), norm(box))])
    save(
        local / (i + "." + mode),
        dict(lines=lines, dt=ms() - t, ram=psutil.Process().memory_info().peak_wset),
    )
    print(i, len(lines), flush=True)
