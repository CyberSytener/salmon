"""Offline recovery checks for the registry watcher."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import hub


def test(folder):
    path = Path(folder)/"offline.db"
    vault = hub.KnowledgeHub(path)
    sync = vault.registry
    m = sync.mem
    key = "825244212"
    current = dict(org=key,source="BRREG",start="2025-01-01",fields={"name":"River Old AS","address":"Road 1"})
    m.save([current])
    assert m.track({"name":"River New AS"})["status"]=="missing"
    m.track({"name":"RIVER NEW AS"})
    m.track({"name":"River New AS"},"2024-01-01")
    m.track({"name":"Other"})
    assert m.pending()["counts"]=={"missing":3}
    with patch("registry_sync.request") as fetch:
        sync.run()
        fetch.assert_not_called()
        sync.enable(True)
        fetch.side_effect = TimeoutError
        result = sync.run()["BRREG"]
        assert result["cursor"]==0 and result["last"]["error"]=="TimeoutError"
        fetch.side_effect = None
        event = dict(oppdateringsid=23,organisasjonsnummer=key,endringstype="Endring",dato="2026-01-01")
        fetch.return_value = {"_embedded":{"oppdaterteEnheter":[event]}}
        with patch("registry_sync.fetch_cards",return_value={key:dict(organisasjonsnummer=key,navn="River New AS")}):
            result = sync.run(manual=True)["BRREG"]
        assert result["cursor"]==23 and result["last"]["rechecked"]==2
        assert m.pending()["counts"]=={"candidate":1,"missing":2}
        assert m.resolve({"address":"Road 1"},current=True)["status"]=="missing"
        assert m.resolve({"address":"Road 1"},asof="2025-06-01")["org"]==key
    vault.close()
    vault = hub.KnowledgeHub(path)
    sync = vault.registry
    m = sync.mem
    assert sync.status()["BRREG"]["cursor"]==23 and sync.status()["BRREG"]["enabled"]
    invalid = dict(current,start="2099-01-01",fields=dict(name="bad",address="  "))
    try:
        sync.apply("BRREG",[invalid],{},24,1)
    except ValueError:
        pass
    else:
        raise AssertionError("Expected rollback")
    assert sync.status()["BRREG"]["cursor"]==23
    assert m.resolve({"name":"River New AS"},asof="2100-01-01")["org"]==key
    m.save([dict(current,org="910000000",fields={"name":"River New AS"})])
    assert m.pending()["counts"]["ambiguous"]==1
    sync.apply("BRREG",[],{key:dict(endringstype="Fjernet")},25,1)
    assert not m.history(key)
    assert m.pending()["counts"]["candidate"]==1
    sync.enable(False)
    vault.close()
    print("OK: offline default, retry, dates, rollback, cursor, ambiguity, removal")


def invoices(folder,source,confirmed):
    import json
    import form_learning
    from multifield_bench import extract
    layouts = json.loads((source/"invoice-layouts.json").read_bytes())["layouts"]
    files = [f for f in sorted(source.glob("C*-*.pdf")) if int(f.stem[1:].split("-")[0])>=8]
    pages = [extract(f.read_bytes()) for f in files]
    labels = [f.name for f in files]
    db = Path(folder)/"pairs.db"
    vault = hub.KnowledgeHub(db)
    m = vault.registry.mem
    links = form_learning.relationships(pages,layouts,memory=m,track=True,labels=labels)
    assert len(links)==16 and m.pending()["counts"]=={"missing":39}
    vault.close()
    vault = hub.KnowledgeHub(db)
    m = vault.registry.mem
    m.save(json.loads(confirmed.read_bytes()))
    pending = m.pending(False)
    recovered = {row["label"] for row in pending["entries"] if row["status"]=="candidate"}
    assert recovered=={f"C11-78.pdf ↔ C11-{n}.pdf" for n in range(79,83)}
    assert "C11-" not in json.dumps(m.pending())
    assert m.save(json.loads(confirmed.read_bytes()))==0
    assert m.pending(False)==pending
    vault.close()
    assert b"C11-78.pdf" not in db.read_bytes()
    print("PDF:",len(links),"initial, 39 pending,",len(recovered),"recovered after restart")


if __name__=="__main__":
    import sys
    with TemporaryDirectory() as folder:
        test(folder)
        if len(sys.argv)>1:
            invoices(folder,*map(Path,sys.argv[1:]))
