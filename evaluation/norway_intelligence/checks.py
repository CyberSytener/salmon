from common import *
import re
from choose import overlap, match
import server

assert all(
    x["mode"] == "DISABLED" and not x["registered"]
    for x in server.saap_hooks.REGISTRY.status().values()
)
assert len(server.salmon_packs.load_builtin_packs()) == 3
assert overlap([0, 0, 1, 1], [0, 0, 0.6, 1]) == 0.6
a = ["name", "fixture", [0, 0, 1, 1], False]
assert len(match([a, a], [["contact", a[2], False]])) == 1
assert not match([a], [["name", a[2], True]])
from verify_evidence_contract import (
    test_evidence_contract_and_conservative_merge,
    test_shared_phrase_index_and_indirect_qi_in_gateway,
)
from verify_alpha_workflow import test_gateway_packs_api_and_non_weakening

test_evidence_contract_and_conservative_merge()
test_shared_phrase_index_and_indirect_qi_in_gateway()
test_gateway_packs_api_and_non_weakening()
print("Evidence and Gateway OK")
# Windows lacks resource. Use PDF built-in Helvetica in fixture only.
path = here.parents[1] / "outputs/redactor/verify_pdf_export.py"
code = (
    path.read_text(encoding="utf8")
    .replace("import resource\n", "")
    .replace('page.insert_font(fontname="f0", fontfile=str(font))', "pass")
    .replace('fontname="f0"', 'fontname="helv"')
)
scope = {"__file__": str(path), "__name__": "local_pdf_checks"}
exec(compile(code, str(path), "exec"), scope)
for k in list(scope):
    if k.startswith(("test_v01", "test_v05", "test_streaming")):
        scope[k]()
        print(k, "OK")
