from paths import *
import asyncio
from tokenizers import Tokenizer
from privaite.config.schema import PIIConfig
from privaite.pii.detector_minilm import MiniLMDetector
from privaite.pii.engine import PIIEngine

folder = lab / "privaite-pii-minilm"
assert (
    digest(folder / "onnx/model_int8.onnx")
    == "35cb6a950f5b278e7e1b351a7a8b2c5abd568748b85cfdf86765bff4b5a81fe8"
)
tok = Tokenizer.from_file(str(folder / "tokenizer.json"))
tok.no_truncation()


def tokenize(text, **kw):
    e = tok.encode(text, add_special_tokens=False)
    return dict(input_ids=e.ids, offset_mapping=e.offsets)


tokenize.cls_token_id = tok.token_to_id("<s>")
tokenize.sep_token_id = tok.token_to_id("</s>")
assert None not in [tokenize.cls_token_id, tokenize.sep_token_id]


async def run():
    cfg = PIIConfig(preset=None)
    cfg.detectors.presidio.languages = ["en"]
    cfg.detectors.presidio.nlp_engine = "blank"
    engine = PIIEngine(cfg)
    await engine.initialize()
    mini = MiniLMDetector(cfg.detectors.minilm)
    mini._tokenizer = tokenize
    mini._id2label = {
        int(k): v for k, v in read(folder / "config.json")["id2label"].items()
    }
    mini._load_onnx(folder / "onnx/model_int8.onnx")
    engine.detectors.append(mini)
    for split in sys.argv[1:]:
        for i, d in inputs(split):
            t = ms()
            msgs, mapping = await engine.process_request(
                [dict(role="user", content=d["text"])]
            )
            packet = json.dumps(dict(messages=msgs), ensure_ascii=False)
            echo = json.loads(packet)["messages"][0]["content"]
            restored = await engine.process_response(echo, mapping)
            save(
                local / (i + ".mini"),
                dict(dt=ms() - t, packets=[packet], restored=restored == d["text"]),
            )
        print(split, "OK")


asyncio.run(run())
