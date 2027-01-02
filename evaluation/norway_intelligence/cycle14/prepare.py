"""Optional network setup. All third-party files stay in the ignored research cache."""
import argparse
import hashlib
import json
import sys
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parent
CACHE=ROOT/".cache"
def prepare(download=False):
    CACHE.mkdir(exist_ok=True)
    assets=json.loads((ROOT/"assets.json").read_bytes()) | json.loads((ROOT/"group-assets.json").read_bytes())
    for name,(url,digest) in assets.items():
        p=CACHE/name
        if not p.exists() and download:
            with urlopen(url,timeout=60) as src:
                data=src.read()
            if hashlib.sha256(data).hexdigest()!=digest:
                raise ValueError("download hash "+name)
            p.write_bytes(data)
        if hashlib.sha256(p.read_bytes()).hexdigest()!=digest:
            raise ValueError("source hash "+name)
    for archive,sub,suffix in [("ubl.zip","ubl",".xsd"),("compiler.zip","compiler",".xsl")]:
        with ZipFile(CACHE/archive) as z:
            for n in z.namelist():
                if n.startswith("xsd/" if sub=="ubl" else "xslt/") and n.endswith(suffix):
                    z.extract(n,CACHE/sub)
    sys.path.insert(0,str(CACHE/"lib"))
    from saxonche import PySaxonProcessor
    p=PySaxonProcessor(license=False)
    compiler=p.new_xslt30_processor()
    compiler.set_parameter("schxslt.compile.metadata",p.make_boolean_value(False))
    for name in ("cen","peppol"):
        compiler.transform_to_file(source_file=str(CACHE/(name+".sch")),
            stylesheet_file=str(CACHE/"compiler/xslt/2.0/pipeline-for-svrl.xsl"),output_file=str(CACHE/(name+".xsl")))

if __name__=="__main__":
    a=argparse.ArgumentParser()
    a.add_argument("--download",action="store_true")
    prepare(a.parse_args().download)
