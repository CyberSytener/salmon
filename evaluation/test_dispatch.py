"""Exercise admission, priority, failures and short-lived shared work."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
import time
from unittest.mock import patch
import resource_dispatch as rd


def until(check):
    end = time.monotonic()+3
    while not check():
        assert time.monotonic()<end
        time.sleep(.005)


def run():
    pool = rd.Dispatcher()
    order = []
    def job(kind):
        with pool.slot(kind):
            order.append(kind)
    with ThreadPoolExecutor(4) as workers:
        with patch.object(rd,"available_mb",return_value=400):
            with pool.slot("video"):
                bg = workers.submit(job,"registry")
                until(lambda:pool.status()["waiting"]==1)
                doc = workers.submit(job,"document")
                until(lambda:pool.status()["waiting"]==2)
                assert not order
            doc.result(3)
            bg.result(3)
            assert order==["document","registry"]
        with patch.object(rd.LOAD,"snapshot",return_value=dict(cpu=98)):
            with pool.slot("ocr"):
                delayed = workers.submit(job,"model")
                until(lambda:pool.status()["waiting"]==1)
                assert not delayed.done()
            delayed.result(3)
        for fail in (False,True):
            event = Event()
            calls = []
            def compute():
                calls.append(1)
                assert event.wait(3)
                if fail:
                    raise ValueError("expected")
                return [[42]]
            futures = [workers.submit(pool.once,"video",b"same",compute) for _ in range(3)]
            until(lambda:pool.joined["video"]==(4 if fail else 2))
            event.set()
            if fail:
                assert all(isinstance(f.exception(3),ValueError) for f in futures)
            else:
                answers = [f.result(3) for f in futures]
                answers[0][0].clear()
                assert answers[1:]==[[[42]],[[42]]]
            assert len(calls)==1 and not pool.flights
            assert pool.once("video",b"same",lambda:10)==10
    assert not pool.status()["waiting"] and not pool.status()["active"]
    print("Dispatcher checks passed")


if __name__=="__main__":
    run()
