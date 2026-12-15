"""Run the existing redactor against original pages from public meeting packets."""
from auto_module_bench import (Path, sys, os, json, time, secrets, hashlib, psutil,
                               subprocess, pymupdf, server)
from registry_match import save

SAMPLES = {"bill":(4,145,145), "table":(4,143,143), "contract":(2,22,22)}
TEST = [(4,156,156),(4,124,125),(6,42,42),(4,157,157),(4,154,154),(7,26,26),
        (4,158,158),(4,159,159),(4,160,160),(5,152,152),(8,32,32),(9,53,53),(10,14,14)]


HOLDOUT = [(11,85,85)] + [(12,k,k) for k in range(118,123)]


def extract(folder, spec):
    source, first, last = spec
    dest = folder/f"{source}-{first}.pdf"
    if not dest.exists():
        with pymupdf.open(folder/f"{source}.pdf") as doc, pymupdf.open() as part:
            part.insert_pdf(doc,from_page=first-1,to_page=last-1)
            part.save(dest)
    return dest


def train(root):
    import layout_modules
    layouts = []
    selections = {"bill":[4,38],"table":[30,41],"contract":[42,43,44,*range(60,67)]}
    for key,spec in SAMPLES.items():
        with pymupdf.open(extract(root,spec)) as doc:
            lines,failed = server.page_lines(doc[0])
            assert not failed
            page = layout_modules.words(lines)
            masks = [(page[i].box,"identifier" if key!="contract" else "name" if i<60 else "address")
                     for i in selections[key]]
            layout,_ = layout_modules.learn(lines,masks,server.TEXT_CATEGORIES)
            layouts.append(layout)
    save(root/"layouts.json",dict(version=2,layouts=layouts))
    return layouts


def baseline(bundle, root, mode="baseline", *, layers=30, weights=None, digest=None, monitor=False):
    started = time.perf_counter()
    layouts = train(root) if mode.endswith(("fast","combined")) else []
    print("learning seconds",time.perf_counter()-started,flush=True)
    resources = bundle/"resources"
    pin = json.loads((bundle/"app/salmon-4b.json").read_bytes())
    model = weights or resources/"models"/pin["file"]
    with model.open("rb") as f:
        assert hashlib.file_digest(f,"sha256").hexdigest()==(digest or pin["sha256"])
    server.MODEL_KEY = secrets.token_hex(32)
    server.MODEL_URL = "http://127.0.0.1:19897/v1"
    server.MODEL_TIMEOUT = 240
    args = [resources/"llama/llama-server.exe","-m",model,"--host","127.0.0.1","--port","19897",
            "--ctx-size","4096","--parallel","1","--n-gpu-layers",str(layers),"--reasoning","off","--offline","--no-ui"]
    def gpu_used():
        if monitor:
            return int(subprocess.check_output(["nvidia-smi","--query-gpu=memory.used",
                                                "--format=csv,noheader,nounits"],text=True).splitlines()[0])
    before = gpu_used()
    with (root/(mode+".log")).open("w") as log, subprocess.Popen(
            args,env={**os.environ,"LLAMA_API_KEY":server.MODEL_KEY},stdout=log,stderr=log,
            creationflags=subprocess.CREATE_NO_WINDOW) as proc:
        try:
            for _ in range(100):
                if proc.poll() is not None:
                    raise RuntimeError("model exited")
                if server.model_available():
                    break
                time.sleep(.5)
            original = server.ask_model
            original({1:"Hello"})
            if monitor:
                save(root/(mode+"-gpu.json"),dict(beforeMiB=before,warmMiB=gpu_used(),layers=layers))
            worker = psutil.Process(proc.pid)
            def cpu():
                t = worker.cpu_times()
                return t.user+t.system+time.process_time()
            records = []
            for spec in (HOLDOUT if mode.startswith("new") else TEST):
                path=extract(root,spec)
                calls=[]
                def counted(chunk):
                    calls.append(sum(map(len,chunk.values())))
                    return original(chunk)
                server.ask_model=counted
                start=time.perf_counter()
                initial=cpu()
                with pymupdf.open(path) as doc:
                    pages=[]
                    for page in doc:
                        lines,failed,options=server.scan_text_inputs(page,server.TEXT_CATEGORIES)
                        result = server.scan_layout(page.number,lines,True,server.TEXT_CATEGORIES,(),options,
                                                    layouts,mode.endswith("fast"),failed)
                        pages.append(dict(found=result["findings"],status=result["model"],failed=failed,
                                          hits=result["templateHits"]))
                row=dict(file=path.name,seconds=time.perf_counter()-start,cpu=cpu()-initial,
                         calls=len(calls),rss=worker.memory_info().rss,peak=worker.memory_info().peak_wset,pages=pages)
                records.append(row)
                save(root/(mode+".json"),records)
                print(path.name,len(calls),row["seconds"],[page["status"] for page in pages],flush=True)
        finally:
            proc.terminate()
            proc.wait(timeout=20)


if __name__=="__main__":
    baseline(*map(Path,sys.argv[1:3]),*sys.argv[3:])
