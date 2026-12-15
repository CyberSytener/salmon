"""Offline scheduler checks. No model or registry access."""
import sqlite3
import time
from unittest.mock import patch

import evidence as e


def check():
    load = dict(cpu=15,active=0,recent=False,modelMs=0)
    assert e.capacity("BRREG",500,load)==3
    assert e.capacity("GLEIF",500,load)==2
    assert e.capacity("BRREG",40,load)==1
    assert e.capacity("BRREG",500,dict(load,cpu=90))==1
    assert e.capacity("BRREG",500,dict(load,cpu=60))==2
    assert e.capacity("BRREG",500,dict(load,active=1,modelMs=500))==1
    assert e.capacity("BRREG",500,dict(load,active=1,modelMs=50))==2
    assert e.capacity("BRREG",500,dict(load,recent=True,modelMs=1200))==2
    try:
        with e.LOAD.inference():
            assert e.LOAD.snapshot()["active"]==1
            raise TimeoutError()
    except TimeoutError:
        assert e.LOAD.snapshot()["active"]==0
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE org_latency(source TEXT PRIMARY KEY,ms REAL,samples INTEGER)")
    db.execute("INSERT INTO org_latency VALUES('BRREG',500,5)")
    keys = list(range(201))
    def receive(source,batch,get):
        time.sleep(.01)
        return dict.fromkeys(batch,source)
    with patch.object(e.LOAD,"snapshot",return_value=load),patch.object(e,"retrieve",receive):
        schedule = e.Schedule(db)
        assert schedule.fetch("BRREG",keys,None,lambda:True)==dict.fromkeys(keys,"BRREG")
        assert [w["workers"] for w in schedule.waves]==[3,2]
        schedule.save(db)
        assert e.Schedule(db).history["BRREG"][1]==10
        assert schedule.fetch("BRREG",keys,None,lambda:False) is None
    db.close()


if __name__=="__main__":
    check()
    print("Scheduler checks passed")
