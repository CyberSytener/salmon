"""Focused local regression on the pinned product contract, outside timed evaluation."""
import argparse
import subprocess
import sys
from tempfile import TemporaryDirectory
from pathlib import Path

ALPHA="52203d5d826c459045f7cbdf5fd9f093d06fe81d"
if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("repository",help="Local Git repository containing the alpha commit")
    args=cli.parse_args()
    source=subprocess.check_output(["git","-C",args.repository,"show",ALPHA+":outputs/redactor/evidence_contract.py"])
    with TemporaryDirectory() as tmp:
        (Path(tmp)/"evidence_contract.py").write_bytes(source)
        sys.path.insert(0,tmp)
        sys.dont_write_bytecode=True
        import evidence_contract as ec
        finding=dict(page=0,kind="identifier",box=[.1,.1,.3,.14],source="SNILS")
        rule=ec.adapt_rule_finding(finding,ocr_used=True)
        model=ec.adapt_model_finding(dict(finding,kind="name"),model_id="local_llm",ocr_used=True)
        group,=ec.merge_evidence([rule,model])
        assert group["mandatory"] and group["decision"].action=="MASK"
        assert {"CATEGORY_CONFLICT","SHARED_OCR_DEPENDENCY"}<=set(group["conflictFlags"])
    print("PASS: pinned alpha retained mandatory MASK and shared OCR dependency under conflict")
