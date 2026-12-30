from paths import *
import secrets, tempfile, subprocess

os.environ.update(
    REDACTOR_MODEL_KEY=secrets.token_hex(24),
    REDACTOR_MODEL_PORT="18939",
    REDACTOR_MODEL_TIMEOUT="75",
)
import server as s, hub


def run(split, mode):
    with tempfile.TemporaryDirectory() as tmp:
        h = hub.KnowledgeHub(Path(tmp) / "mock.db")
        try:
            g = h.gateway
            principal = h.rbac.resolve_principal("")
            dispatch = g.router.dispatch
            capture = []

            def mock(row, payload, expected):
                assert (
                    row["name"] == "mock"
                    and hashlib.sha256(payload).hexdigest() == expected
                )
                capture.append(payload)
                return dispatch(row, payload, expected)

            g.router.dispatch = mock

            def inspect(lines):
                return [
                    a
                    for chunk in s.model_chunks({k: (v, []) for k, v in lines.items()})
                    for a in s._ask_model(chunk)
                ]

            if mode == "adapted":
                g.local_model_fn = inspect
            for i, item in inputs(split):
                capture.clear()
                t = ms()
                v = g.prepare_request(
                    principal,
                    item["text"],
                    provider="mock",
                    include_rag=False,
                    use_local_model=True,
                )
                if v["decision"] not in ("DENY", "LOCAL_ONLY"):
                    g.execute_request(
                        principal,
                        v["requestId"],
                        approved_payload_hash=v["payloadSha256"],
                    )
                notes = v["inspection"]["inspectorNotes"]
                save(
                    local / (i + "." + mode),
                    dict(
                        dt=ms() - t,
                        decision=v["decision"],
                        live="local_model_inspected" in notes,
                        packets=[p.decode() for p in capture],
                    ),
                )
                print(split, mode, i, len(capture), notes, flush=True)
        finally:
            h.close()


if __name__ == "__main__":
    model = root / "repo/work/models/Qwen3-4B-Salmon-LoRA-Q4_K_M.gguf"
    assert digest(model) == read(base.parent / "weights.json")["4B"][0]
    os.environ["PATH"] = (
        str(root / "research-workspace/work/training-cuda/Lib/site-packages/torch/lib")
        + os.pathsep
        + os.environ["PATH"]
    )
    p = subprocess.Popen(
        [
            root / "research-workspace/work/eval-llama-cuda/llama-server.exe",
            "-m",
            model,
            "--host",
            "127.0.0.1",
            "--port",
            "18939",
            "--api-key",
            s.MODEL_KEY,
            "-ngl",
            "99",
            "-c",
            "8192",
            "-np",
            "1",
            "--no-webui",
            "--offline",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    try:
        for j in range(60):
            if s.model_available():
                break
            time.sleep(0.5)
        assert s.model_available()
        for split in sys.argv[1:]:
            for mode in ["stock", "adapted"]:
                run(split, mode)
    finally:
        p.terminate()
        p.wait()
