from common import *
import server as s, psutil, pymupdf as pdf


def run(i, n):
    f = lab / (i + "." + n)
    dest = lab / (i + "." + n + ".pdf")
    if not f.exists() or dest.exists():
        return
    items = [
        dict(page=0, kind=k, box=b) for k, b, review in read(f)["boxes"] if not review
    ]
    b = (lab / "inputs" / (i + ".pdf")).read_bytes()
    t = ms()
    result = s.export_pdf(b, items)
    dt = ms() - t
    verify = s.pdf_verify.verify_exported_pdf(result, 1, s.masks_by_page(items, 1))
    save(
        lab / (i + "." + n + ".verify"),
        dict(dt=dt, ram=psutil.Process().memory_info().peak_wset, **verify),
    )
    dest.write_bytes(result)


if __name__ == "__main__":
    for n in sys.argv[1:]:
        for i in read(here / "plan.json")["paired"]:
            run(i, n)
        print(n, flush=True)
