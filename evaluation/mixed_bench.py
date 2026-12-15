"""Run in a fresh Python process against a supplied Salmon app folder and local llama-server."""
import sys, time, json, hashlib, sqlite3, threading, os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import psutil

app,root,org,docs,pairs,out = map(Path,sys.argv[1:7])
sys.path.insert(0,str(app))
import server, media, hub, evidence, registry_sync

assert server.model_available()
active = getattr(server,"POOL",None)
def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,default=str).encode()).hexdigest()

invoice = (org/"C11-78.pdf").read_bytes()
contract = (docs/"11-85.pdf").read_bytes()
with server.pymupdf.open(org/"C11-79.pdf") as pdf:
    image = media.as_png(server.page_image(pdf[0],1200))
with server.pymupdf.open(docs/"11.pdf") as pdf,server.pymupdf.open() as contact:
    contact.insert_pdf(pdf,from_page=6,to_page=6)
    public = contact.tobytes()
    prompt = {1:next(t for t in pdf[6].get_text().splitlines() if "@" in t).strip()}
clip = (root/"Pilot/Cases/A/video.mp4").read_bytes()
info = media.video_info(clip)
keys = sorted({b["key"] for a,b in json.loads(pairs.read_bytes())})[:150]
db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE org_latency(source TEXT PRIMARY KEY,ms REAL,samples INTEGER)")
db.execute("INSERT INTO org_latency VALUES('BRREG',400,5)")
process = psutil.Process()
model = psutil.Process(int(os.environ["BENCH_MODEL_PID"]))

def cpu(p):
    t = p.cpu_times()
    return t.user+t.system

def run(repeat):
    start_signal = threading.Event()
    done = threading.Event()
    memory = []
    base = active.status() if active else {}
    schedule = evidence.Schedule(db)
    def sample():
        while not done.wait(.04):
            memory.append(process.memory_info().rss)
    def task(kind):
        start_signal.wait()
        t = time.perf_counter()
        if kind in ("invoice","contract","contact"):
            r = hub.KnowledgeHub._extract_single(None,"public.pdf",{"invoice":invoice,"contract":contract,"contact":public}[kind],False,server.TEXT_CATEGORIES)
            assert not r["ocr_failed"] and r["sections"]
            n = len(r["findings"])
            if kind=="contact":
                assert any(prompt[1] in item[2] for item in r["findings"])
        elif kind=="photo":
            text = []
            result = server.scan_photo(image,False,{"contact"},extracted=text)
            assert not result["ocrFailed"] and text
            r,n = (result,text),len(text)
        elif kind=="video":
            r = media.video_findings(clip,info)
            n = len(r)
        elif kind=="registry":
            r = schedule.fetch("BRREG",keys,registry_sync.request,lambda:True)
            n = len(r)
        else:
            r = server.ask_model(prompt)
            n = len(r)
        return dict(kind=kind,hash=digest(r),count=n,seconds=round(time.perf_counter()-t,4))
    kinds = ["invoice","contract","contact","photo","video","model","registry"]
    if repeat:
        kinds += ["photo","video","model"]
    sampler = threading.Thread(target=sample,daemon=True)
    with ThreadPoolExecutor(max_workers=len(kinds)) as pool:
        futures = [pool.submit(task,k) for k in kinds]
        sampler.start()
        c,m = cpu(process),cpu(model)
        start = time.perf_counter()
        start_signal.set()
        results = [f.result(timeout=160) for f in futures]
        elapsed = time.perf_counter()-start
        done.set()
        sampler.join()
    current = active.status() if active else {}
    joined = {k:v-base.get("joined",{}).get(k,0) for k,v in current.get("joined",{}).items()}
    row = dict(repeat=repeat,seconds=round(elapsed,4),cpu=round(cpu(process)-c,4),modelCpu=round(cpu(model)-m,4),
               peakMiB=round(max(memory)/1048576,1),joined=joined,results=results,waves=schedule.waves)
    print(out.name,repeat,{k:v for k,v in row.items() if k not in ("results","waves")},flush=True)
    return row

rows = []
for flag in sys.argv[7:]:
    rows.append(run(int(flag)))
    out.write_text(json.dumps(rows,indent=2))
