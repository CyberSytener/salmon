"""Construction QA only. No prediction files or model imports."""

from common import *
import pymupdf as pdf, numpy as np


def main():
    n = 0
    for k in ["dev", "test"]:
        roster = read(here / (k + ".json"))
        for i, g in read(lab / (k + ".gold")).items():
            f = lab / "inputs" / (i + ".pdf")
            assert digest(f) == roster[i]["content"]
            with pdf.open(f) as d:
                p = d[0]
                z = min(2.5, 2400 / max(p.rect.width, p.rect.height))
                pix = p.get_pixmap(matrix=pdf.Matrix(z, z), colorspace=pdf.csGRAY)
                h, w = pix.height, pix.width
                image = np.frombuffer(pix.samples, np.uint8).reshape(h, w)
                for _, v, (x, y, u, l), _ in g:
                    assert (l - y) * p.rect.height > 6
                    assert (
                        image[
                            int(y * h) : int(np.ceil(l * h)),
                            int(x * w) : int(np.ceil(u * w)),
                        ]
                        < 150
                    ).any()
                    n += 1
    print(n, "nonempty targets")


if __name__ == "__main__":
    main()
