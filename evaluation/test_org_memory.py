"""Round trip, conflict, date and permission-independent memory checks."""
from pathlib import Path
from tempfile import TemporaryDirectory
from itertools import combinations
import json
import sys
import hub, form_learning
from org_memory import Memory
from multifield_bench import extract,invoice


def test():
    with TemporaryDirectory() as folder:
        db = Path(folder)/"sample.db"
        vault = hub.KnowledgeHub(db)
        m = Memory(vault)
        source = "Synthetic invoice supplier"
        org = "local:test"
        old = dict(name="North Test",client="Test-01111",address="Test 5",iban="DE89370400440532013000")
        new = dict(name="South Test",client="Test-02222",address="Test 6",iban="GB82WEST12345698765432")
        rows = [dict(org=org,source=source,start="2023-01-01",fields=old),
                dict(org=org,source=source,start="2024-03-01",fields=new)]
        assert m.save(rows[::-1])==8 and m.save(rows)==0
        assert m.resolve(old,asof="2024-02-29")["org"]==org
        assert m.resolve(old,asof="2024-03-01")["status"]=="missing"
        assert m.resolve(new,asof="2024-03-01")["org"]==org
        assert m.resolve(dict(name="North Test",client="conflict"))["status"]=="ambiguous"
        assert m.resolve(dict(iban=old["iban"]))["org"]==org
        assert m.resolve(dict(iban=old["iban"]),current=True)["status"]=="missing"
        assert "01111" not in json.dumps(m.history(org))
        assert all(item["end"]=="2024-03-01" for item in m.history(org) if item["start"]=="2023-01-01")
        try:
            m.save([dict(rows[0],org="local:rollback"),dict(rows[1],fields={"iban":"bad"})])
        except ValueError:
            pass
        else:
            raise AssertionError("Bad IBAN accepted")
        assert m.history("local:rollback")==[]
        m.save([dict(rows[0],org="local:another",fields={"name":"North Test"})])
        assert m.resolve({"name":"North Test"})["status"]=="ambiguous"
        assert m.resolve(old)["org"]==org
        vault.close()
        assert all(v.encode() not in db.read_bytes() for v in old.values())
        print("OK: dates, account history, conflicts, masking, repeated import, rollback and storage")


def permissions():
    from threading import Thread
    from urllib.request import Request, build_opener, ProxyHandler
    from urllib.error import HTTPError
    import server
    with TemporaryDirectory() as folder:
        vault = hub.KnowledgeHub(Path(folder)/"permissions.db")
        token = vault.rbac.create_token("Restricted", "CONTRACTOR")["token"]
        previous = hub._DEFAULT_HUB,server.HOST,server.PORT
        with server.LocalServer(("127.0.0.1",0),server.Handler) as httpd:
            hub._DEFAULT_HUB = vault
            server.HOST,server.PORT = httpd.server_address
            Thread(target=httpd.serve_forever,daemon=True).start()
            client = build_opener(ProxyHandler({}))
            try:
                for action in ["import","lookup","compare"]:
                    url = f"http://127.0.0.1:{server.PORT}/api/hub/organizations/{action}"
                    try:
                        client.open(Request(url,data=b"{}",headers={"X-Redactor":"local",
                            "X-Redactor-Token":token}),timeout=4)
                    except HTTPError as error:
                        assert error.code==403,error
                    else:
                        raise AssertionError("Restricted access granted")
                vault.vault.lock()
                try:
                    Memory(vault).resolve({"name":"Locked"})
                except server.security.VaultLockedError:
                    pass
                else:
                    raise AssertionError("Locked lookup succeeded")
                print("OK: role restrictions and locked vault")
            finally:
                httpd.shutdown()
                hub._DEFAULT_HUB,server.HOST,server.PORT = previous
                vault.close()


def repeat(invoices,output):
    layouts = json.loads((invoices/"invoice-layouts.json").read_bytes())["layouts"]
    data = {path.name:path.read_bytes() for path in sorted(invoices.glob("C*-*.pdf"))
            if int(path.stem[1:].split("-")[0])>=8}
    pages = [extract(blob) for blob in data.values()]
    names = [invoice(blob)[1]["name"].casefold() for blob in data.values()]
    truth = {(i,j) for i,j in combinations(range(len(data)),2) if names[i]==names[j]}
    observations = []
    for page,source,stamp in [(78,"Rizzetta & Company","2020-09-01"),(79,"Rizzetta Amenity Services","2020-08-21")]:
        _,fields = invoice(data[f"C11-{page}.pdf"])
        observations.append(dict(org="local:long-lake-ranch",source=f"{source} / C11 p. {page}",start=stamp,
                fields=dict(client=fields["client"],address=fields["address"][0],name=fields["name"])))
    (output/"confirmed-invoices.json").write_text(json.dumps(observations,indent=2))
    results = {}
    with TemporaryDirectory() as folder:
        vault = hub.KnowledgeHub(Path(folder)/"invoices.db")
        m = Memory(vault)
        m.save(observations)
        for mode,memory in [("before",None),("after",m)]:
            links = form_learning.relationships(pages,layouts,memory=memory)
            predicted = {(r["left"],r["right"]) for r in links}
            results[mode] = dict(tp=len(truth&predicted),fp=len(predicted-truth),fn=len(truth-predicted),
                                 review=sum(r["review"] for r in links))
            assert all(r["review"] for r in links if "history" in r["evidence"])
        vault.close()
    assert results["after"]["fn"]==results["after"]["fp"]==0
    (output/"invoice-replay.json").write_text(json.dumps(results,indent=2))
    print(results)


if __name__=="__main__":
    test()
    permissions()
    if len(sys.argv)>1:
        repeat(*map(Path,sys.argv[1:]))
