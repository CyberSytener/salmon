"""Exercise the actual local endpoints and verify rollback and compact FTS updates."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from urllib.request import Request,build_opener,ProxyHandler
from urllib.error import HTTPError
import server,hub


def check(vault):
    with server.LocalServer(("127.0.0.1",0),server.Handler) as httpd,patch.object(
            hub,"_DEFAULT_HUB",vault),patch.object(server,"PORT",httpd.server_port):
        thread = Thread(target=httpd.serve_forever,daemon=True)
        thread.start()
        def post(path,body):
            req = Request(f"http://127.0.0.1:{httpd.server_port}/api/hub/v1/{path}",
                          data=json.dumps(body).encode(),headers={"X-Redactor":"local","Content-Type":"application/json"})
            with build_opener(ProxyHandler({})).open(req,timeout=10) as response:
                return json.load(response)
        try:
            key = "customer/private-903"
            address = "unit79@example.org"
            row = dict(key=key,data=dict(note="Alpine office",contact=address,nested=dict(x=23)))
            packet = dict(version=1,connector="demo",records=[row])
            first = post("records",packet)["records"][0]
            row["data"] = dict(reversed(list(row["data"].items())))
            retry = post("records",packet)["records"][0]
            assert retry==dict(first,deduplicated=True)
            context = post("context",dict(query="Alpine"))
            assert context["clearance"]=="DECLASSIFIED" and len(context["items"])==1
            item = context["items"][0]
            assert first["recordId"]==item["recordId"] and item["revision"]==first["revision"]
            assert key not in json.dumps(context) and address not in json.dumps(context) and "[CONTACT_" in item["text"]
            assert vault.get_source(first["id"],sanitized=False)["uri"].endswith("customer%2Fprivate-903")
            row["data"]["note"]="Alpine north"
            second = post("records",packet)["records"][0]
            assert second["id"]!=first["id"] and first["recordId"]==second["recordId"]
            other = post("records",dict(packet,connector="other"))["records"][0]
            assert other["recordId"]!=first["recordId"]
            for bad in [dict(packet,version=2),dict(packet,records=[dict(key="k",data=dict(a=[1]*501))])]:
                try:
                    post("records",bad)
                    assert False
                except HTTPError as exc:
                    assert exc.code==400
            try:
                post("context",dict(query="Alpine",sanitized=False))
                assert False
            except HTTPError as exc:
                assert exc.code==400
            data = b"Alpine log file"
            for flag in (False,True):
                vault.ingest_bytes("input.txt",data,reprocess=flag)
            items = post("context",dict(query="Alpine"))["items"]
            assert {i["kind"] for i in items}=={"text","json"} and len(items)==4
            assert len(post("context",dict(query="Alpine",budget=4))["items"][0]["text"])==4
            assert vault.ask("Alpine",use_model=False)["citations"]
            before = vault.stats()
            original = vault.foundry.materialize_source
            def failing(source_id,**kw):
                original(source_id,**kw)
                if source_id>5:
                    raise RuntimeError("rollback")
            with patch.object(vault.foundry,"materialize_source",failing):
                try:
                    vault.ingest_records(dict(packet,records=[dict(key=str(i),data=dict(field="rollbacktoken")) for i in range(2)]))
                    assert False
                except RuntimeError as exc:
                    assert str(exc)=="rollback"
            assert not vault.search("rollbacktoken") and before["sources"]==vault.stats()["sources"]
            assert vault.conn.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        finally:
            httpd.shutdown()
            thread.join()


if __name__=="__main__":
    with TemporaryDirectory() as temp:
        path = Path(temp)/"test.db"
        vault = hub.KnowledgeHub(path)
        try:
            check(vault)
        finally:
            vault.close()
        assert b"unit79@example.org" not in path.read_bytes()
        vault = hub.KnowledgeHub(path)
        assert len(vault.search("Alpine"))==4
        vault.close()
    print("OK: v1 endpoints, identity, replay, projection, masking, rollback, reindex and reopen")
