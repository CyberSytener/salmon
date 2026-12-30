import unittest
from acquire import *


class Coordinates(unittest.TestCase):
    def test_rotation(self):
        with pdf.open() as d:
            p = d.new_page(width=400, height=300)
            p.insert_text((80, 100), "Probe")
            for angle in (0, 90, 180, 270):
                p.set_rotation(angle)
                lines, failed = server.page_lines(p)
                self.assertFalse(failed)
                a, b, c, z = lines[1][1][0][2]
                r = (
                    pdf.Rect(
                        a * p.rect.width,
                        b * p.rect.height,
                        c * p.rect.width,
                        z * p.rect.height,
                    )
                    * p.derotation_matrix
                )
                self.assertLess(abs(r.x0 - 80), 0.01)
                self.assertLess(r.y0, 100)
                self.assertGreater(r.y1, 100)

    def test_crop(self):
        with pdf.open() as d:
            p = d.new_page(width=400, height=300)
            p.insert_text((100, 120), "12345", fontsize=20)
            for dpi in (240, 300):
                _, _, l = crop_scan(p, (0.18, 0.2, 0.72, 0.6), dpi)
                spans = next(b for s, b in l.values() if "12345" in s)
                x, y, u, v = spans[0][-1]
                self.assertAlmostEqual(x, 0.25, delta=0.015)
                self.assertAlmostEqual(v, 0.4, delta=0.015)

    def test_projection(self):
        for m in (
            np.array([[1.0, 0.0, 10.0], [0.0, 1.0, 20.0]]),
            np.array([[1.0, 0.0, 10.0], [0.0, 1.0, 20.0], [0.0, 0.0, 1.0]]),
        ):
            rect, pts = server.media.project_box(
                (0.1, 0.2, 0.3, 0.4), (100, 100), (200, 200), m
            )
            np.testing.assert_allclose(rect, [0.1, 0.2, 0.2, 0.3])
            self.assertEqual(len(pts), 4)
