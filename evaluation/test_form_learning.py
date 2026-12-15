"""Exercise synthetic person and account fields independently of public invoices."""
import json, sys, zipfile
from pathlib import Path
import pymupdf
import discovery, layout_modules as lm, server
from multifield_bench import extract


def sample(n,broken=False):
    bban = f"{n:018d}"
    digits = 98-int(bban+"131400")%97
    iban = "DE"+str(digits).zfill(2)+bban
    if broken:
        iban = "DE00"+bban
    name = f"Demo Person {chr(65+n)}"
    with pymupdf.open() as doc:
        p = doc.new_page()
        for y,text in [(80,"Example transfer request statement for internal training only"),
                       (120,"Beneficiary"),(145,name),(190,"Bank account"),(210,iban),
                       (280,"Reference number "+str(n))]:
            p.insert_text((60,y),text)
        return doc.tobytes(),dict(name=name,iban=iban)


def test(root):
    index = []
    with zipfile.ZipFile(root/"synthetic.zip","w",zipfile.ZIP_DEFLATED) as archive:
        for n in range(8):
            data,fields = sample(n)
            if n>=6:
                with pymupdf.open() as doc:
                    page = doc.new_page()
                    page.insert_text((30,40),"Unrelated sample "+str(n))
                    data = doc.tobytes()
                fields = {}
            filename = f"example-{n}.pdf"
            archive.writestr(filename,data)
            index.append(dict(file=filename,split="train" if n<3 else "check",fields=fields))
        archive.writestr("index.json",json.dumps(index))
    samples = discovery.read_pack((root/"synthetic.zip").read_bytes(),extract)
    out = discovery.discover(samples,server.TEXT_CATEGORIES)
    layouts = out["layouts"]
    assert len(layouts)==2,out
    for n in range(8,18):
        data,fields = sample(n)
        hits,_,fast = lm.route(extract(data),layouts,server.TEXT_CATEGORIES,0,server.LABELS)
        assert not fast and {h["text"] for h in hits}==set(fields.values())
        assert not any(v in json.dumps(layouts) for v in fields.values())
        bad,_ = sample(n,broken=True)
        hits,_,_ = lm.route(extract(bad),layouts,server.TEXT_CATEGORIES,0,server.LABELS)
        assert [h["kind"] for h in hits]==["name"]
    samples[3][1]["name"] = "missing person"
    out = discovery.discover(samples,server.TEXT_CATEGORIES)
    assert [item["rules"][0]["field"] for item in out["layouts"]]==["iban"]
    try:
        discovery.discover(samples+[samples[0]],server.TEXT_CATEGORIES)
    except ValueError:
        pass
    else:
        raise AssertionError("Duplicate accepted")
    print("OK: 10 names and IBANs, 10 invalid checksums rejected, wrong reference and duplicate blocked")


if __name__=="__main__":
    test(Path(sys.argv[1]))
