"""Independent PyMuPDF development print, derived solely from a published Cycle 11 loan."""
from pathlib import Path
import shutil
from structural import ROOT,ELEVEN,pdf

def build():
    source=ELEVEN/"panel/dev/native/packs/DEMO-82"
    folder=ROOT/"dev/packs"/source.name
    if folder.exists():
        return
    folder.mkdir(parents=True)
    for f in source.iterdir():
        if f.name!="source.pdf":
            shutil.copyfile(f,folder/f.name)
    with pdf.open(source/"source.pdf") as doc:
        pg=doc[0]
        words=pg.get_text("words")
        header=sorted((w for w in words if w[4] in ("Avdrag","Rente","Forfall","Konto","Valuta","Referanse")),key=lambda w:w[0])
        xs=[w[0]-3 for w in header]+[807]
        top=175+8
        bottom=top+4*38
        for x in xs:
            pg.draw_line((x,top-23),(x,bottom))
        for i in range(5):
            pg.draw_line((xs[0],top+i*38),(xs[-1],top+i*38))
        doc.save(folder/"source.pdf",no_new_id=True,deflate=True)

if __name__=="__main__":
    build()
