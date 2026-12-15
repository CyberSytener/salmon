"""Selective second source, learning, identity checks and disclosure controls."""
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
import hub
import evidence as e
from registry_sync import CARDS,LEIS


def check(vault):
    mem = vault.registry.mem
    planner = vault.registry.planner
    org = "825244212"
    lei = "6367009B45949CS4JT68"
    mem.save([dict(org=org,source="BRREG",start="2020-01-01",fields=dict(name="River AS",address="Old 1")),
              dict(org=org,source="GLEIF",start="2020-01-01",fields=dict(lei=lei))])
    calls = []
    entity = dict(registeredAs=org,registeredAt=dict(id="RA000472"),jurisdiction="NO",
                  status="ACTIVE",legalName=dict(name="Secret AS"),legalAddress=dict(addressLines=["New 2"]))

    def fetch(url,params):
        calls.append(url)
        if url==LEIS:
            assert params=={"filter[lei]":lei,"fields[lei-records]":"entity","page[size]":1}
            return dict(data=[dict(id=lei,attributes=dict(entity=entity))])
        assert url==CARDS and params==dict(organisasjonsnummer=org,size=1)
        return {"_embedded":{"enheter":[dict(organisasjonsnummer=org,navn="River AS",
                                             forretningsadresse={"adresse":["Other 3"]})]}}

    def lookup(**fields):
        calls.clear()
        mem.track(fields)
        return planner.run(manual=True,request=fetch)

    assert lookup(name="River AS",address="New 2")["utility"]["satisfied"]==1
    assert calls==[LEIS] and mem.resolve(dict(name="Secret AS"))["status"]=="missing"
    assert lookup(name="River AS",address="Other 3")["utility"]["fallback"]==1
    assert calls==[LEIS,CARDS]
    assert lookup(name="Missing AS",address="Old 1")["utility"]["low"]==1
    assert calls==[CARDS]
    entity["registeredAs"]="923609016"
    entity["legalAddress"]["addressLines"]=["Wrong 4"]
    assert lookup(name="River AS",address="Wrong 4")["added"]==0
    assert calls==[LEIS,CARDS]
    assert planner.stats()["GLEIF","address",0]==(3,1)
    with patch.object(e,"MAX_CODES",1):
        assert lookup(name="River AS",address="Unknown 5")["utility"]["budget"]==1
        assert calls==[LEIS]
    with mem.db:
        mem.db.execute("UPDATE org_yield SET attempts=80,hits=0 WHERE source='GLEIF' AND field='address'")
    lookup(name="River AS",address="Unknown 6")
    assert calls[0]==CARDS
    calls.clear()
    assert planner.run(manual=True,request=fetch)["planned"]==0 and not calls


if __name__=="__main__":
    with TemporaryDirectory() as folder:
        vault = hub.KnowledgeHub(Path(folder)/"test.db")
        try:
            check(vault)
        finally:
            vault.close()
    print("Utility checks passed")
