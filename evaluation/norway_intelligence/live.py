from common import *
import subprocess, secrets, tempfile, psutil

extend = "--extend" in sys.argv
cpu = "--cpu" in sys.argv
os.environ.update(
    REDACTOR_MODEL_KEY=(
        os.environ["REDACTOR_MODEL_KEY"]
        if "--worker" in sys.argv
        else secrets.token_hex(24)
    ),
    REDACTOR_MODEL_PORT="18936" if cpu else "18937",
    REDACTOR_MODEL_TIMEOUT="180" if "--retry" in sys.argv else "75",
)
import server as s, hub


def gateway():
    with tempfile.TemporaryDirectory() as t:
        h = hub.KnowledgeHub(Path(t) / "bench.db")
        try:
            g = h.gateway

            def inspect(lines):
                return [
                    m
                    for c in s.model_chunks(
                        {n: (text, []) for n, text in lines.items()}
                    )
                    for m in s._ask_model(c)
                ]

            if not cpu:
                g.local_model_fn = inspect
            principal = h.rbac.resolve_principal("")
            for i in read(here / "plan.json")["paired"][:4]:
                lines = read(lab / (i + ".lines"))
                q = "\n".join(a[0] for a in lines.values())[:5400]
                v = g.prepare_request(
                    principal,
                    q,
                    provider="mock",
                    include_rag=False,
                    use_local_model=True,
                )
                assert v["provider"] == "mock"
                done = False
                if v["decision"] not in ("DENY", "LOCAL_ONLY"):
                    g.execute_request(
                        principal,
                        v["requestId"],
                        approved_payload_hash=v["payloadSha256"],
                    )
                    done = True
                save(
                    lab / (i + (".gateway" if cpu else ".gwlive")),
                    [
                        q,
                        v["outboundPayload"],
                        v["decision"],
                        v["inspection"]["inspectorNotes"],
                        done,
                    ],
                )
                print("gateway", v["decision"], done, flush=True)
        finally:
            h.close()


def main(proc):
    for a in range(100):
        if proc.poll() != None:
            raise RuntimeError(proc.returncode)
        if s.model_available():
            break
        time.sleep(0.5)
    assert s.model_available()
    try:
        if "--extend" not in sys.argv and "--retry" not in sys.argv:
            gateway()
    except Exception as ex:
        print(type(ex).__name__, flush=True)
        raise
    paired = read(here / "plan.json")["paired"]
    if not extend:
        measure(proc.pid, paired)
    else:
        pending = [i for i in read(here / "test.json") if i not in paired]
        children = [
            subprocess.Popen(
                [
                    sys.executable,
                    "-B",
                    __file__,
                    "--worker",
                    str(proc.pid),
                    *pending[j::4],
                ],
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            for j in range(4)
        ]
        codes = [c.wait() for c in children]
        assert not any(codes)


def measure(pid, ids):
    for i in ids:
        if (lab / (i + (".N3" if cpu else ".N3gpu"))).exists():
            continue
        lines = {int(k): v for k, v in read(lab / (i + ".lines")).items()}
        base = read(lab / (i + ".N0"))
        t = ms()
        findings, status = s.scan_page(
            0, lines, True, raster_text=base["raster"], review_indirect=True
        )
        boxes = base["boxes"][:]
        for a in findings:
            if [a["kind"], list(a["box"])] not in [b[:2] for b in boxes]:
                boxes.append([a["kind"], a["box"], bool(a.get("reviewOnly"))])
        dt = ms() - t
        peak = psutil.Process(pid).memory_info().peak_wset
        gpu = int(
            subprocess.check_output(
                [
                    "nvidia-smi",
                    "--query-gpu=memory.used",
                    "--format=csv,noheader,nounits",
                ]
            )
        )
        print(i, status, round(dt), len(boxes), gpu, flush=True)
        if status == "unavailable":
            save(raw / "timeout.json", dict(id=i, cpu=cpu, elapsed=dt, status=status))
            raise RuntimeError("Model failed")
        save(
            lab / (i + (".N3" if cpu else ".N3gpu")),
            dict(boxes=boxes, status=status, dt=dt, ram=peak, deviceMiB=gpu),
        )


if __name__ == "__main__":
    if "--worker" in sys.argv:
        measure(int(sys.argv[2]), sys.argv[3:])
        sys.exit()
    path = root / "research-workspace/work/eval-llama-cuda/llama-server.exe"
    model = root / "repo/work/models/Qwen3-4B-Salmon-LoRA-Q4_K_M.gguf"
    assert digest(model) == read(here / "weights.json")["4B"][0]
    if not cpu:
        os.environ["PATH"] = (
            str(
                root
                / "research-workspace/work/training-cuda/Lib/site-packages/torch/lib"
            )
            + os.pathsep
            + os.environ["PATH"]
        )
    with (lab / ("cpu.log" if cpu else "gpu.log")).open("wb") as log:
        p = subprocess.Popen(
            [
                path,
                "-m",
                model,
                "--host",
                "127.0.0.1",
                "--port",
                str(s.MODEL_PORT),
                "--api-key",
                s.MODEL_KEY,
                "-ngl",
                "0" if cpu else "99",
                "-c",
                "16384" if extend else "8192",
                "-np",
                "4" if extend else "1",
                "--no-webui",
                "--offline",
            ],
            stdout=log,
            stderr=log,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        try:
            main(p)
        finally:
            p.terminate()
            p.wait()
