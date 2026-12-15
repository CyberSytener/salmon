"""Windows live benchmark. Run from repository root with the previous portable release."""
import sys,os,secrets,json,time,subprocess,socket,sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
root,org,out = map(Path,sys.argv[1:4])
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
 import hub,tempfile
 with tempfile.TemporaryDirectory() as temp:
  vault = hub.KnowledgeHub(Path(temp)/"test.db")
  try:
   sample=json.loads((org/"brreg-selected.json").read_bytes())
   key="810393572"
   card=sample[key]
   row=dict(name=card["navn"],city=card["forretningsadresse"]["poststed"])
   rec=vault.ingest_records(dict(version=1,connector="brreg",records=[dict(key=key,data=row)]))
   vault.ingest_bytes("note.txt",b"Another record from a separate source.")
   result=vault.ask("Which city is "+row["name"]+" registered in? Answer with the city and source only.")
   output=dict(mode=result["mode"],answer=result["answer"],expected=row["city"],cited=[r["sourceId"] for r in result["citations"]])
   print(output)
   (out/"model.json").write_text(json.dumps(output,indent=2))
   assert result["mode"]=="aip-llm" and row["city"].casefold() in result["answer"].casefold()
  finally:
   vault.close()
finally:
 model.terminate()
 model.wait(timeout=10)
