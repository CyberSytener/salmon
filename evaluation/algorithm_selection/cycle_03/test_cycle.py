import unittest
from recovery import *
from refine import refine
from address import proposals, address
from shadow import shadow
from development import controls
from acquire import verify


class Checks(unittest.TestCase):
    def test_additive(self):
        self.assertEqual(controls()["false"], 0)
        self.assertEqual(controls()["found"], 7)
        self.assertFalse(address("2026-10-18"))
        lines = {
            1: ("Billing Address", [(0, 15, (0.2, 0.3, 0.5, 0.32))]),
            2: ("0123 Oslo", [(0, 9, (0.2, 0.33, 0.4, 0.35))]),
        }
        self.assertEqual(len(proposals(lines)), 1)
        self.assertFalse(proposals(lines, False))

    def test_shadow(self):
        item = dict(labelled=True, value="Manual Person", mandatory=True, conflict=True)
        old = item.copy()
        self.assertEqual(shadow([item]), ("MASK",))
        self.assertEqual(old, item)
        self.assertEqual(shadow([dict(item, mandatory=False)]), ("REVIEW",))

    def test_projection(self):
        import cv2 as cv

        for matrix in [
            cv.getRotationMatrix2D((100, 100), 3, 1),
            np.array([[1.0, 0.01, 4.0], [0.01, 1.0, 5.0], [0.001, 0.0001, 1.0]]),
        ]:
            h = np.vstack([matrix, [0.0, 0.0, 1.0]]) if len(matrix) == 2 else matrix
            box, poly = server.media.project_box(
                [0.2, 0.3, 0.4, 0.5], (200, 200), (200, 200), matrix
            )
            restored = (
                cv.perspectiveTransform(np.array([poly]) * 200, np.linalg.inv(h))[0]
                / 200
            )
            np.testing.assert_allclose(
                restored, [[0.2, 0.3], [0.4, 0.3], [0.4, 0.5], [0.2, 0.5]], atol=1e-5
            )
            with pdf.open() as d:
                p = d.new_page(width=200, height=200)
                data = d.tobytes()
                out = server.export_pdf(
                    data, [dict(page=0, box=list(box), polygon=poly)]
                )
                with pdf.open(stream=out, filetype="pdf") as cleaned:
                    im = forms.gray(cleaned[0])
                    x, y = np.rint(np.mean(poly, 0) * 500).astype(int)
                    self.assertEqual(im[y, x], 0)

    def test_rotations_and_crop(self):
        for angle in (0, 90, 180, 270):
            with pdf.open() as doc:
                p = doc.new_page(width=460, height=340)
                p.set_cropbox(pdf.Rect(30, 20, 430, 320))
                p.insert_text((70, 110), "Phone: 202-555-0101", fontsize=17)
                target = p.search_for("202-555-0101")[0]
                p.set_rotation(angle)
                r = target * p.rotation_matrix
                w, h = p.rect.width, p.rect.height
                b = [
                    max(0, (r.x0 - 70) / w),
                    max(0, (r.y0 - 55) / h),
                    min(1, (r.x1 + 70) / w),
                    min(1, (r.y1 + 55) / h),
                ]
                found, _ = crop(p, b, 300, "eng")
                self.assertTrue(found)
                data = doc.tobytes()
                out = server.export_pdf(
                    data, __import__("json").loads(__import__("json").dumps(found))
                )
                with pdf.open(stream=out, filetype="pdf") as d:
                    im = forms.gray(d[0])
                    orig = forms.gray(p)
                    x, y, u, v = np.rint(np.array(list(r)) * 2.5).astype(int)
                    marks = orig[y:v, x:u] < 145
                    self.assertGreater(marks.sum(), 40)
                    self.assertTrue((im[y:v, x:u][marks] == 0).all())

    def test_alignment(self):
        im = np.full((120, 120), 255, np.uint8)
        im[10:15, 10:90] = 0
        ref = im.copy()
        ref[40:50, 15:90] = 0
        b = [[0.1, 0.1, 0.9, 0.8]]
        for other in (ref, im[:90], np.roll(im, 12, axis=0)):
            self.assertEqual(refine(im, other, b, {}, 6), (b, 1))

    def test_clipped(self):
        with self.assertRaises(ValueError):
            checked([-0.1, 0.3, 0.8, 0.9])
        with pdf.open() as doc:
            p = doc.new_page()
            old = [dict(page=0, box=[0, 0, 0.1, 0.1])]
            result, events = recover(
                p, {1: ("Phone", [(0, 5, (0, 0, 0.04, 0.02))])}, old, budget_ms=0
            )
            self.assertEqual(result, old)
            self.assertTrue(events[0]["review"])


if __name__ == "__main__":
    unittest.main()
