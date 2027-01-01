"""Offline real Gateway. No upstream credentials or provider sockets."""

import hashlib, io, json, os, secrets, socket, subprocess, sys, time, tempfile
from pathlib import Path
from contextlib import contextmanager
from unittest.mock import patch
import psutil

here = Path(__file__).resolve().parent
root = here.parents[3]
product = root / "no07-pin"
pin = "14c892f7416e8037239329acafaf82f8134e07eb"
assert (
    subprocess.check_output(["git", "-C", product, "rev-parse", "HEAD"])
    .decode()
    .strip()
    == pin
)
assert not subprocess.check_output(
    ["git", "-C", product, "status", "--porcelain", "--", "outputs/redactor", "packs"]
)
sys.path.insert(0, str(product / "outputs/redactor"))
local = "127.0.0.1"
with socket.socket() as sock:
    sock.bind((local, 0))
    port = sock.getsockname()[1]
os.environ.update(
    REDACTOR_MODEL_PORT=str(port),
    REDACTOR_MODEL_KEY=secrets.token_hex(24),
    REDACTOR_MODEL_TIMEOUT="1" if "faults" in sys.argv else "90",
)
blocked = []


def guard(event, args):
    if event in ("socket.connect", "socket.getaddrinfo"):
        host = args[1][0] if event == "socket.connect" else args[0]
        if host != local:
            blocked.append(event)
            raise RuntimeError("nonloopback")


sys.addaudithook(guard)
import hub, security, server, nda_gateway as ng

assert server.HOST == local and all(
    x["mode"] == "DISABLED" and not x["registered"]
    for x in server.saap_hooks.REGISTRY.status().values()
)
raw = here / "raw"
raw.mkdir(exist_ok=True)


def save(name, x):
    (raw / (name + ".json")).write_text(
        json.dumps(x, indent=1, sort_keys=True) + "\n", encoding="utf8", newline="\n"
    )


providers = ("openai_compatible", "anthropic")
admin = dict(
    actor="fixture", role="ADMIN", permissions=security.ROLE_PERMISSIONS["ADMIN"]
)


class Recorder:
    def __init__(self):
        self.calls = []

    def open(self, req, timeout):
        assert (
            req.method == "POST"
            and not req.has_header("Authorization")
            and not req.has_header("X-api-key")
        )
        self.calls.append(
            (req.full_url, json.loads(req.data), hashlib.sha256(req.data).hexdigest())
        )
        return io.BytesIO(
            b'{"choices":[{"message":{"content":"OK"}}],"content":[{"type":"text","text":"OK"}]}'
        )


def configure(g, p, host="first.invalid", model="fixture-v1"):
    g.configure_provider(
        p,
        base_url="https://" + host + "/v1",
        allowed_hosts=[host],
        enabled=True,
        model_name=model,
    )


def workspace(g, p, amounts, mode="STRICT_NDA"):
    g.create_or_update_workspace(
        "cycle-seven",
        "Synthetic",
        policy_mode=mode,
        mask_amounts=amounts,
        require_approval=True,
        allowed_providers=[p],
    )


@contextmanager
def setup(p, amounts=False, mode="STRICT_NDA"):
    with tempfile.TemporaryDirectory() as tmp:
        rec = Recorder()
        with patch.object(ng, "build_opener", return_value=rec):
            h = hub.KnowledgeHub(Path(tmp) / "test.db")
            try:
                g = h.gateway
                assert g.local_model_fn is None
                configure(g, p)
                workspace(g, p, amounts, mode)
                yield h, g, rec
            finally:
                h.close()
    assert not blocked


def prepare(g, p, case):
    return g.prepare_request(
        admin,
        case.get("question", ""),
        messages=case.get("messages"),
        workspace_id="cycle-seven",
        provider=p,
        include_rag=bool(case.get("docs")),
        use_local_model=True,
        reference_date="2026-12-01",
    )


def execute(g, r, approval=True):
    try:
        g.execute_request(
            admin,
            r["requestId"],
            approved_payload_hash=r["payloadSha256"] if approval else "0" * 64,
        )
    except security.SecurityError as e:
        return getattr(e, "status", 403)
    return 200


@contextmanager
def live():
    model = root / "repo/work/models/Qwen3-4B-Salmon-LoRA-Q4_K_M.gguf"
    with model.open("rb") as f:
        assert (
            hashlib.file_digest(f, "sha256").hexdigest()
            == json.loads((here.parent / "weights.json").read_bytes())["4B"][0]
        )
    exe = root / "research-workspace/work/eval-llama-cuda/llama-server.exe"
    env = dict(os.environ)
    env["PATH"] = (
        str(root / "research-workspace/work/training-cuda/Lib/site-packages/torch/lib")
        + os.pathsep
        + env["PATH"]
    )
    with subprocess.Popen(
        [
            exe,
            "-m",
            model,
            "--host",
            local,
            "--port",
            str(port),
            "--api-key",
            server.MODEL_KEY,
            "-ngl",
            "0",
            "-c",
            "8192",
            "-np",
            "1",
            "--threads",
            "6",
            "--no-webui",
            "--offline",
        ],
        env=env,
        creationflags=subprocess.CREATE_NO_WINDOW,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as proc:
        try:
            for _ in range(120):
                if proc.poll() is not None:
                    raise RuntimeError("local startup")
                if server.model_available():
                    break
                time.sleep(0.5)
            assert server.model_available()
            yield psutil.Process(proc.pid)
        finally:
            proc.terminate()
            proc.wait()
