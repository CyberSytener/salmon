from paths import *
import psutil, asyncio, subprocess, dataclasses
import onnxruntime as ort
from tokenizers import Tokenizer
from privaite.config.schema import PIIConfig
from privaite.pii.detector_onnx import OnnxPrivacyFilterDetector
from privaite.pii.engine import PIIEngine
from detector.deterministic import detect_deterministic
from detector.entities import Span
from detector.merge import merge

sys.path.insert(0, str(lab / "rizzo-pii/src/app"))
from onnx_ner import OnnxTokenClassifier
import pdf_export


def metrics(i, n, t, p):
    save(
        local / (i + "." + n),
        dict(dt=ms() - t, ram=psutil.Process().memory_info().peak_wset, pred=p),
    )


def echo(packet):
    return json.loads(packet)["messages"][0]["content"]


async def run(split):
    for i, d in inputs(split):
        text = d["text"]
        f = read(local / (i + ".fuzzy"))
        t = ms()
        spans = merge(
            detect_deterministic(text), [Span(k, a, b, s) for a, b, k, s in f["pred"]]
        )
        r = subprocess.run(
            [
                "node",
                "--experimental-strip-types",
                "--import",
                "./resolve.mjs",
                str(base / "mask.mjs"),
            ],
            input=json.dumps(
                dict(text=text, spans=[dataclasses.asdict(x) for x in spans])
            ).encode(),
            capture_output=True,
        )
        if r.returncode:
            raise RuntimeError(r.stderr.decode()[:750])
        packet, ok = json.loads(r.stdout)
        assert echo(packet)
        save(
            local / (i + ".pasteguard"),
            dict(dt=ms() - t + f["dt"], restored=ok, packets=[packet]),
        )
    print("PasteGuard OK", flush=True)
    cfg = PIIConfig(preset=None)
    cfg.detectors.presidio.languages = ["en"]
    cfg.detectors.presidio.nlp_engine = "blank"
    engine = PIIEngine(cfg)
    await engine.initialize()
    tok = Tokenizer.from_file(str(lab / "privacy-filter/tokenizer.json"))

    def tokenize(text, **kw):
        v = tok.encode(text, add_special_tokens=False)
        return dict(
            input_ids=v.ids, attention_mask=v.attention_mask, offset_mapping=v.offsets
        )

    pf = OnnxPrivacyFilterDetector(cfg.detectors.onnx)
    pf._tokenizer = tokenize
    opt = ort.SessionOptions()
    opt.intra_op_num_threads = 4
    pf._session = ort.InferenceSession(
        str(lab / "privacy-filter/onnx/model_q4.onnx"),
        opt,
        providers=["CPUExecutionProvider"],
    )
    engine.detectors.append(pf)
    for i, d in inputs(split):
        text = d["text"]
        t = ms()
        hits = await pf.detect(text)
        metrics(i, "opf", t, [[v.start, v.end, v.entity_type] for v in hits])
        t = ms()
        msgs, mapping = await engine.process_request([dict(role="user", content=text)])
        packet = json.dumps(dict(messages=msgs), ensure_ascii=False)
        restored = await engine.process_response(echo(packet), mapping)
        save(
            local / (i + ".privaite"),
            dict(dt=ms() - t, packets=[packet], restored=restored == text),
        )
    print("PrivAiTe OK", flush=True)
    if split == "free":
        return
    model = OnnxTokenClassifier(str(lab / "rizzo-pii-0.3B"), intra_op_threads=4)
    for i, d in inputs(split):
        text = d["text"]
        t = ms()
        spans = model(text)
        metrics(
            i, "rizzo", t, [[v["start"], v["end"], v["entity_group"]] for v in spans]
        )
        mapping = {
            f"[{x['entity_group']}_{j}]": text[x["start"] : x["end"]]
            for j, x in enumerate(spans)
        }
        if mapping:
            data, report = pdf_export.redact_pdf(
                (local / (i + ".pdf")).read_bytes(), mapping
            )
            (local / (i + ".rizzo.pdf")).write_bytes(data)
            save(
                local / (i + ".rreport"),
                dict(residual=len(report["residual"]), dt=ms() - t),
            )
    print("Rizzo OK")


if __name__ == "__main__":
    asyncio.run(run(sys.argv[1]))
