"""Offline checks for selective registry requests."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

import hub
from evidence import plan
from registry_sync import CARDS, LEIS


def check(vault):
    mem = vault.registry.mem
    planner = vault.registry.planner
    key = "825244212"
    lei = "6367009B45949CS4JT68"
    mem.save([dict(org=key,source="BRREG",start="2020-01-01",
                   fields={"name":"River AS","address":"Road 5"})])
    fields = dict(name="Lake AS",address="Road 5")
    mem.track(fields)
    mem.track(fields,"2022-01-01")
    mem.track(fields,"2019-01-01")
    mem.track(dict(client="private-123"))
    mem.track(dict(address="Road 5"))
    assert plan(mem,dict(fields=dict(lei=lei[:-1]+"0")))[0]=="invalid-lei"
    assert plan(mem,dict(fields=dict(client="private-123")))[0]=="private"
    fetch = Mock(side_effect=TimeoutError)
    assert planner.run(request=fetch) is None
    fetch.assert_not_called()
    planner.enable(True)
    result = planner.run(request=fetch)
    assert result["failed"]==["BRREG"] and not result["added"]
    fetch.assert_called_once_with(CARDS,dict(organisasjonsnummer=key,size=1))
    assert planner.run(manual=True,request=fetch)["planned"]==0
    with mem.db:
        mem.db.execute("UPDATE org_probes SET due=0")
    fetch.side_effect = None
    row = dict(organisasjonsnummer=key,navn="River AS",
               historiskeNavn=[dict(navn="Lake AS",fraDato="2020-01-01",tilDato="2025-01-01")],
               forretningsadresse=dict(adresse=["Unrequested"]))
    fetch.return_value = {"_embedded":{"enheter":[row]}}
    result = planner.run(manual=True,request=fetch)
    assert result["added"]==1 and result["codes"]["BRREG"]==1
    assert mem.resolve(fields,asof="2022-01-01")["review"] is False
    assert mem.resolve({"address":"Unrequested"})["status"]=="missing"
    assert mem.resolve({"name":"Lake AS"},asof="2019-01-01")["status"]=="missing"
    mem.track(dict(lei=lei))
    fetch.return_value = {"data":[dict(id=lei,attributes=dict(entity=dict(
        jurisdiction="NO",status="ACTIVE",registeredAs=key,registeredAt=dict(id="OTHER"))))]}
    result = planner.run(manual=True,request=fetch)
    assert not result["added"] and fetch.call_args.args[0]==LEIS
    assert fetch.call_args.args[1]=={"filter[lei]":lei,"fields[lei-records]":"entity","page[size]":1}
    assert planner.run(manual=True,request=fetch)["planned"]==0
    mem.track(dict(name="River AS",address="Road 7"))
    row["forretningsadresse"]["adresse"] = ["Road 7"]
    fetch.return_value = {"_embedded":{"enheter":[row]}}
    assert planner.run(manual=True,request=fetch)["added"]==1
    assert mem.resolve({"address":"Road 7"},current=True)["org"]==key


if __name__=="__main__":
    with TemporaryDirectory() as folder:
        vault = hub.KnowledgeHub(Path(folder)/"offline.db")
        try:
            check(vault)
        finally:
            vault.close()
    print("Evidence checks passed")
