"""Exercise Salmon's watcher on real feeds, using an isolated local vault."""
import json,sys,time
from tempfile import TemporaryDirectory
from pathlib import Path
import hub
from org_memory import brreg,normalize


def run(root,previous):
    prior = json.loads((root/"prior.json").read_bytes())
    targets = json.loads((root/"announced.json").read_bytes())
    records = json.loads((previous/"records-1.json").read_bytes())
    with TemporaryDirectory() as folder:
        vault = hub.KnowledgeHub(Path(folder)/"live.db")
        m = vault.registry.mem
        try:
            m.save([r for entity in prior.values() for r in brreg(entity,"2026-12-13")])
            m.save([r for r in records if "lei" in r["fields"]][:50])
            probes = {}
            for k,fields in targets.items():
                if "/navn" in fields and normalize("name",fields["/navn"])!=normalize("name",prior[k]["navn"]):
                    probes[k] = fields["/navn"]
                    m.track({"name":probes[k]})
            # Start just before the archived time window, then use normal automatic polling.
            with vault.conn:
                vault.conn.execute("UPDATE registry_sync SET position=25549065 WHERE source='BRREG'")
            vault.registry.enable(True)
            vault.start_auto_watch(2)
            deadline = time.monotonic()+60
            while time.monotonic()<deadline:
                state = vault.registry.status()
                if all(s["last"] for s in state.values()):
                    break
                time.sleep(.5)
            vault.stop_auto_watch()
            print("automatic",state,flush=True)
            assert all(s["last"] and "error" not in s["last"] for s in state.values())
            results = [state]
            for _ in range(10):
                if state["BRREG"]["last"].get("scanned",0)<1000:
                    break
                state = vault.registry.run(manual=True)
                results.append(state)
                print("next",state["BRREG"],flush=True)
            predictions = {k:m.resolve({"name":name}).get("org") for k,name in probes.items()}
            report=dict(polls=results,total=len(probes),correct=sum(k==v for k,v in predictions.items()),
                        wrong=sum(bool(v) and k!=v for k,v in predictions.items()),pending=m.pending()["counts"])
            (root/"live.json").write_text(json.dumps(report,indent=2))
            print({k:v for k,v in report.items() if k!="polls"})
        finally:
            vault.close()


if __name__=="__main__":
    run(*map(Path,sys.argv[1:]))
