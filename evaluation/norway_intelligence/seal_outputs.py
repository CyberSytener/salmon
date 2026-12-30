"""Close the run before the independent scorer opens any held-out annotation."""

from choose import seal
from common import *

test = read(here / "test.json")
paired = read(here / "plan.json")["paired"]
modes = ["N0", "N1", "N2", "N4", "N5", "N6", "N3gpu"]
for i in test:
    for n in modes + (["N3"] if i in paired else []):
        x = read(lab / (i + "." + n))
        assert x.get("status", "ok") in ("ok", "partial")
        assert (lab / (i + "." + n + ".pdf")).is_file()
        assert read(lab / (i + "." + n + ".verify"))["ok"]
seal(test, modes[:-1], raw / "lock.json")
seal(test, ["N3gpu"], raw / "4b-lock.json")
seal(paired, ["N3"], raw / "cpu-lock.json")
seal(test, ["lines"] + [n + ".pdf" for n in modes], raw / "exports-lock.json")
seal(paired, ["N3.pdf"], raw / "cpu-pdf-lock.json")
seal(paired[:4], ["gwlive", "gateway"], raw / "gateway-lock.json")
print("Sealed", len(test) * len(modes) + len(paired), "exports")
