"""Live GPU/CPU smoke test for Qwen3-4B extraction, Qwen3-Embedding-0.6B vector search, and AIP analyst."""

import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time
from urllib.request import urlopen

import hub
import media
import server


def wait_ready(port, name, proc):
    for _ in range(60):
        if proc.poll() is not None:
            raise RuntimeError(f"{name} exited early with code {proc.returncode}")
        try:
            with urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as resp:
                if json.load(resp).get("status") == "ok":
                    print(f"[READY] {name} on port {port}", flush=True)
                    return
        except Exception:
            time.sleep(1)
    raise TimeoutError(f"{name} did not become ready in 60s")


def detect_gpu_layers():
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
            text=True, timeout=3,
        ).splitlines()
        free_mib = int(out[0].strip()) if out else 0
        if 0 < free_mib < 3200:
            print(f"[VRAM GUARD] Free VRAM is {free_mib} MiB (< 3200 MiB) -> using fast CPU offload (0 layers)", flush=True)
            return "0"
    except Exception:
        pass
    return "99"


def main():
    runtime = media.WORK / "llama/llama-server.exe"
    lora_weights = media.WORK / "models/Qwen3-4B-Salmon-LoRA-Q4_K_M.gguf"
    llm_weights = lora_weights if lora_weights.is_file() else (media.WORK / "models/Qwen3-4B-Q4_K_M.gguf")
    emb_weights = media.WORK / "models/Qwen3-Embedding-0.6B-Q8_0.gguf"
    if not (runtime.is_file() and llm_weights.is_file() and emb_weights.is_file()):
        raise SystemExit("Run setup_runtime.py first to unpack llama-server and Qwen3 GGUF models.")

    layers = detect_gpu_layers()
    llm_port, emb_port = 18971, 18972
    llm_proc = subprocess.Popen(
        [
            str(runtime), "--model", str(llm_weights), "--host", "127.0.0.1", "--port", str(llm_port),
            "--n-gpu-layers", layers, "--ctx-size", "4096", "--parallel", "2", "--reasoning", "off",
            "--no-warmup", "--no-ui", "--offline", "--log-disable",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=media.WINDOW_FLAGS,
    )
    emb_proc = subprocess.Popen(
        [
            str(runtime), "--model", str(emb_weights), "--host", "127.0.0.1", "--port", str(emb_port),
            "--embedding", "--pooling", "last", "--n-gpu-layers", layers, "--ctx-size", "2048", "--ubatch-size", "1024",
            "--no-warmup", "--no-ui", "--offline", "--log-disable",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=media.WINDOW_FLAGS,
    )

    try:
        wait_ready(llm_port, "Qwen3-4B", llm_proc)
        wait_ready(emb_port, "Qwen3-Embedding-0.6B", emb_proc)

        server.MODEL_URL = f"http://127.0.0.1:{llm_port}/v1"
        server.MODEL_KEY = "local-gpu-test"
        os.environ["REDACTOR_EMBED_URL"] = f"http://127.0.0.1:{emb_port}/v1"

        # 1. Verify multi-line and trailing-status address/ID extraction with Qwen3-4B + upgraded SYSTEM_PROMPT.
        sample_lines = hub.lines_for_scan([
            "Vedlikeholdskvittering / Manual: CH-204",
            "Kunde: Astrid Stormvik",
            "Leveringssted",
            "    Fjellglimtveien 16",
            "Место доставки    ул. Акварельная, д. 15   /   Статус",
            "Документ клиента    XY0051923   /   Статус",
        ])
        t0 = time.perf_counter()
        findings, status = server.scan_page(0, sample_lines, True, server.TEXT_CATEGORIES)
        dt = time.perf_counter() - t0
        print(f"[LLM SCAN] status={status} in {dt:.2f}s ->", [(f["kind"], f["text"]) for f in findings], flush=True)
        assert status == "ok", status
        found_texts = {f["text"] for f in findings}
        assert "Astrid Stormvik" in found_texts, found_texts
        assert "Fjellglimtveien 16" in found_texts, found_texts
        assert "ул. Акварельная, д. 15" in found_texts, found_texts
        assert "XY0051923" in found_texts, found_texts
        assert "CH-204" not in found_texts, "Public equipment code CH-204 must remain operational!"

        # 2. Verify cross-lingual Semantic Vector Search (zero lexical overlap!) + Live AIP LLM Grounded Synthesis.
        with TemporaryDirectory() as tmp:
            vault = hub.KnowledgeHub(Path(tmp) / "gpu_vault.db")
            try:
                vault.ingest_bytes(
                    "incident-1.md",
                    (
                        "# Акт осмотра агрегата CH-204\n"
                        "Дата: 2026-12-11\n"
                        "Заказчик: Astrid Stormvik\n"
                        "Контакт: astrid.stormvik@example.test\n"
                        "Описание: зафиксирована критическая вибрация и разрушение обоймы подшипника ротора.\n"
                        "Статус: аварийная остановка\n"
                    ).encode("utf-8"),
                    use_model=True,
                )
                vault.ingest_bytes(
                    "unrelated.md",
                    (
                        "# График отпусков бухгалтерии\n"
                        "Дата: 2026-11-01\n"
                        "Сотрудник: Иван Петров\n"
                        "Описание: согласование квартального бюджета на канцелярию.\n"
                    ).encode("utf-8"),
                    use_model=True,
                )

                sem_hits = vault.search("mechanical bearing failure on pump shaft", sanitized=True, limit=5)
                print("[SEMANTIC VECTOR RRF]", [(h["sourceName"], h["score"]) for h in sem_hits], flush=True)
                assert sem_hits and sem_hits[0]["sourceName"] == "incident-1.md", sem_hits

                aip = vault.ask("В чём причина остановки CH-204 и кто заявил об инциденте?", sanitized=True, use_model=True)
                print(f"[LIVE AIP · {aip['mode']} · {aip['clearance']}]\n{aip['answer']}", flush=True)
                assert aip["mode"] == "aip-llm", aip
                assert "Astrid Stormvik" not in aip["answer"] and "astrid.stormvik@example.test" not in aip["answer"]
                assert "CH-204" in aip["answer"]
            finally:
                vault.close()
        print("OK: Qwen3-4B extraction, Qwen3-Embedding cross-lingual vector search, and live AIP LLM passed!")
    finally:
        for proc in (llm_proc, emb_proc):
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=10)


if __name__ == "__main__":
    main()
