"""Blinded retrieval and reranking against the registry. Keep predictions outside the graph."""
import hashlib,json,os,random,re,secrets,subprocess,sys,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request,build_opener,ProxyHandler
from urllib.error import URLError
from rapidfuzz import fuzz,process
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"outputs/redactor"))
from public_links import parties,save

def clean(s):
    return " ".join(re.findall(r"[^\W_]+",re.sub(r"\d(?:[ .-]*\d){8,}"," ",s.casefold())))


def cases(base,root,companies_only=False):
    raw=root/"raw"
    d=json.loads((base/"public/snapshot.json").read_bytes())
    companies={**d["companies"],**json.loads((raw/"extra.json").read_bytes())}
    names={k:clean(r["navn"]) for k,r in companies.items()}
    names.update({k:clean(r["navn"]) for k,r in d["units"].items() if r["overordnetEnhet"] in companies})
    pool={}
    for path in sorted(raw.glob("ted-*.json")):
        for doc in json.loads(path.read_bytes())["notices"]:
            for role in ["buyer","winner"]:
                pair=parties(doc,role)
                if pair and pair[1] in names and clean(pair[0]):
                    name,key=pair
                    record=dict(key=key,name=clean(name),notice=doc["publication-number"],role=role)
                    pool.setdefault(key,[]).append(record)
    rng=random.Random(773)
    equal,changed=[],[]
    for key,records in sorted(pool.items()):
        row=rng.choice(records)
        (equal if names[key]==row["name"] else changed).append(row)
    rng.shuffle(equal)
    rng.shuffle(changed)
    print("available",len(equal),len(changed),flush=True)
    subset=changed[:240]+equal[:120]
    negatives=(changed[240:300]+equal[120:180])
    rng.shuffle(subset)
    full_names=names
    if companies_only:
        names={k:v for k,v in names.items() if k in companies}
    tasks=[]
    for r in subset+negatives:
        absent=r in negatives
        options=process.extract(r["name"],names,scorer=fuzz.ratio,limit=6)
        options=[(s,round(score,3),k) for s,score,k in options if not absent or k!=r["key"]][:5]
        rng.shuffle(options)
        gold=next((i for i,(_,_,k) in enumerate(options,1) if k==r["key"]),0)
        best=max(range(5),key=lambda i:options[i][1])
        score=options[best][1]
        gap=score-sorted(o[1] for o in options)[-2]
        tasks.append(dict(**r,options=options,gold=gold,group="absent" if absent else
                         ("exact" if r["name"]==full_names[r["key"]] else "variant"),
                         exact=best+1 if score==100 and gap>0 else 0,
                         fuzzy=best+1 if score>=85 and gap>=5 else 0))
    rng.shuffle(tasks)
    return tasks


def score(rows,method):
    tp=fp=fn=tn=0
    for r in rows:
        decision=r[method]
        correct=decision and decision==r["gold"]
        tp+=int(bool(correct))
        fp+=int(bool(decision and not correct))
        fn+=int(bool(r["group"]!="absent" and not correct))
        tn+=int(r["group"]=="absent" and not decision)
    return dict(tp=tp,fp=fp,fn=fn,tn=tn,precision=round(tp/max(1,tp+fp),4),
                recall=round(tp/max(1,tp+fn),4),f1=round(2*tp/max(1,2*tp+fp+fn),4))


def run(base,root,scope="all"):
    tasks=cases(base,root,scope=="companies")
    if scope=="companies":
        previous=json.loads((root/"tasks.json").read_bytes())
        assert [(x["key"],x["group"]) for x in tasks]==[(x["key"],x["group"]) for x in previous]
        root=root/"companies"
        root.mkdir(exist_ok=True)
    evaluate_tasks(base,root,tasks)


def infer_tasks(base,root,tasks,export,workers=4):
    """Run blinded tasks with a hash-checked GGUF, without requiring a gold key."""
    resources=base/"Salmon Windows/resources"
    pin=json.loads((base/"Salmon Windows/app/salmon-4b.json").read_bytes())
    gguf=resources/"models"/pin["file"]
    if export:
        pin=json.loads((export/"candidate.json").read_bytes())
        gguf=export/"candidate.gguf"
    with gguf.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=pin["sha256"]:
            raise ValueError("Model digest mismatch")
    token=secrets.token_hex(32)
    server=subprocess.Popen([resources/"llama/llama-server.exe","-m",gguf,"--host","127.0.0.1","--port","19891",
        "--ctx-size","8192","--parallel",str(workers),"--n-gpu-layers","99","--reasoning","off","--offline","--no-ui","--log-disable"],
        env={**os.environ,"LLAMA_API_KEY":token},creationflags=subprocess.CREATE_NO_WINDOW)
    def request(route,data=None):
        req=Request("http://127.0.0.1:19891/"+route,data=json.dumps(data).encode() if data else None,
                    headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
        with build_opener(ProxyHandler({})).open(req,timeout=90) as resp:
            return json.load(resp)
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"training"))
    from link_examples import messages

    def infer(row):
        ans=request("v1/chat/completions",dict(messages=messages(row),temperature=0,seed=117,grammar='root ::= [0-5]',max_tokens=4))
        value=ans["choices"][0]["message"]["content"].strip()
        if not re.fullmatch("[0-5]",value):
            raise ValueError(repr(value))
        return int(value)
    try:
        for _ in range(100):
            if server.poll() is not None:
                raise RuntimeError("llama-server exited")
            try:
                if request("health").get("status")=="ok":
                    break
            except URLError:
                time.sleep(.5)
        else:
            raise RuntimeError("Model not ready")
        start=time.perf_counter()
        with ThreadPoolExecutor(workers) as pool:
            for i,(row,answer) in enumerate(zip(tasks,pool.map(infer,tasks)),1):
                row["llm"]=answer
                if "fuzzy" in row:
                    row["agreement"]=answer if answer==row["fuzzy"] else 0
                if i%40==0:
                    save(root/"predictions.json",tasks[:i])
                    print(i,flush=True)
        save(root/"predictions.json",tasks)
    finally:
        server.terminate()
        server.wait(timeout=15)
    return dict(model=pin["sha256"],seconds=round(time.perf_counter()-start,2))


def evaluate_tasks(base,root,tasks,export=None):
    root.mkdir(parents=True,exist_ok=True)
    save(root/"tasks.json",tasks)
    summary=infer_tasks(base,root,tasks,export)
    for group in ("all","exact","variant","absent"):
        rows=[r for r in tasks if group=="all" or r["group"]==group]
        summary[group]=dict(total=len(rows),retrieved=sum(bool(r["gold"]) for r in rows),
                            **{m:score(rows,m) for m in ("exact","fuzzy","llm","agreement")})
    save(root/"metrics.json",summary)
    print(summary["all"])


if __name__=="__main__":
    run(Path(sys.argv[1]),Path(sys.argv[2]),*sys.argv[3:])
