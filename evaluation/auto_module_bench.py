"""Compare repeated PDF scans with identical local inference and learned fields."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time

import psutil
import pymupdf

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"outputs/redactor"))
import document_modules
import server


def pdf_bytes(code, extra=False):
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((48,50),"Saksnummer: "+code)
        if extra:
            page.insert_text((48,82),"Contact: pilot@example.org")
        return pdf.tobytes()


def run(bundle, output):
    resources = bundle/"resources"
    pin = json.loads((bundle/"app/salmon-4b.json").read_bytes())
    model = resources/"models"/pin["file"]
    with model.open("rb") as f:
        assert hashlib.file_digest(f,"sha256").hexdigest()==pin["sha256"]
    server.MODEL_KEY = secrets.token_hex(32)
    server.MODEL_URL = "http://127.0.0.1:19897/v1"
    started = time.perf_counter()
    with pymupdf.open(stream=pdf_bytes("AB-1234"),filetype="pdf") as pdf:
        lines,_ = server.page_lines(pdf[0])
        learned = document_modules.learn(lines,lines[1][1][-1][-1],"identifier",server.TEXT_CATEGORIES)
    modules = document_modules.compile_modules([learned["field"]],server.TEXT_CATEGORIES)
    stats = dict(module=learned,learning_ms=round((time.perf_counter()-started)*1000,2),model=pin["sha256"])
    codes = [f"NO-{i+3010}" for i in range(20)]
    documents = [pdf_bytes(code,i%5==0) for i,code in enumerate(codes)]
    args = [resources/"llama/llama-server.exe","-m",model,"--host","127.0.0.1","--port","19897",
            "--ctx-size","4096","--parallel","1","--n-gpu-layers","0","--reasoning","off","--offline","--no-ui"]
    with (output/"llama.log").open("w") as log, subprocess.Popen(
            args,env={**os.environ,"LLAMA_API_KEY":server.MODEL_KEY},stdout=log,stderr=log,
            creationflags=subprocess.CREATE_NO_WINDOW) as proc:
        try:
            for _ in range(100):
                if proc.poll() is not None:
                    raise RuntimeError("local model exited")
                if server.model_available():
                    break
                time.sleep(.5)
            original = server.ask_model
            original({1:"Saksnummer: ZZ-4321"})
            worker = psutil.Process(proc.pid)
            def cpu():
                t = worker.cpu_times()
                return t.user+t.system+time.process_time()
            for label, detectors in (("baseline",()),("learned",modules)):
                calls = []
                def counted(chunk):
                    calls.append(sum(map(len,chunk.values())))
                    return original(chunk)
                server.ask_model = counted
                start = time.perf_counter()
                initial = cpu()
                hits = errors = skipped = 0
                for i,document in enumerate(documents):
                    with pymupdf.open(stream=document,filetype="pdf") as pdf:
                        lines,failed,options = server.scan_text_inputs(pdf[0],server.TEXT_CATEGORIES)
                        found,status = server.scan_page(0,lines,True,modules=detectors,**options)
                    assert not failed and status in ("ok","modules"),status
                    skipped += status=="modules"
                    expected = {codes[i]}
                    if i%5==0:
                        expected.add("pilot@example.org")
                    actual = {item["text"] for item in found}
                    hits += len(expected & actual)
                    errors += len(actual - expected)
                stats[label] = dict(seconds=round(time.perf_counter()-start,3),cpu_s=round(cpu()-initial,3),
                                    model_calls=len(calls),chars=sum(calls),pages_skipped=skipped,
                                    model_rss_mib=round(worker.memory_info().rss/1048576),hits=hits,
                                    extra=errors,expected=24)
                print(label,stats[label],flush=True)
            (output/"resources.json").write_text(json.dumps(stats,indent=2),encoding="utf8")
        finally:
            proc.terminate()
            proc.wait(timeout=20)


if __name__=="__main__":
    run(*map(Path,sys.argv[1:]))
