"""Windows live benchmark. Run from repository root with the previous portable release."""
import sys,os,secrets,json,time,subprocess,socket,sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
root,org,docs,pairs,out = map(Path,sys.argv[1:6])
out.mkdir(exist_ok=True,parents=True)
os.environ["REDACTOR_DB"]=str(out/"check.db")
app=root/"Salmon Windows"
resources=app/"resources"
sys.path.insert(0,str(app/"app"))
with socket.socket() as s:
 s.bind(("127.0.0.1",0))
 port=str(s.getsockname()[1])
os.environ["REDACTOR_MODEL_PORT"]=port
os.environ["REDACTOR_MODEL_KEY"]=key=secrets.token_hex(24)
os.environ["REDACTOR_RESOURCES"]=str(resources)
import server
model=subprocess.Popen([str(resources/"llama/llama-server.exe"),"--model",str(resources/"models/Qwen3-4B-Salmon-LoRA-Q4_K_M.gguf"),"--host","127.0.0.1","--port",port,"--ctx-size","4096","--n-gpu-layers","99","--parallel","1","--no-ui","--reasoning","off","--no-warmup","--offline","--log-disable"],env=dict(os.environ,LLAMA_API_KEY=key),creationflags=subprocess.CREATE_NO_WINDOW,stderr=subprocess.DEVNULL,stdout=subprocess.DEVNULL)
try:
 for _ in range(100):
  if server.model_available():break
  time.sleep(.25)
 else: raise RuntimeError("model startup")
 os.environ["BENCH_MODEL_PID"]=str(model.pid)
 with server.pymupdf.open(docs/"11.pdf") as pdf:
  server.ask_model({1:next(t for t in pdf[6].get_text().splitlines() if "@" in t).strip()})
 for i,kind in enumerate(['old','new','new','old','old','new']):
  directory=app/'app' if kind=='old' else Path('outputs/redactor').resolve()
  subprocess.run([sys.executable,'-B','evaluation/mixed_bench.py',str(directory),str(app),str(org),str(docs),str(pairs),str(out/f'run-{kind}{i}.json'),*('01' if i//2!=1 else '10')],check=True,timeout=220)
finally:
 model.terminate()
 model.wait(timeout=10)
