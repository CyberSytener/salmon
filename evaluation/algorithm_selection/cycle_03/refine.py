"""Operate exclusively on optional registered boxes."""

import cv2 as cv, numpy as np


def refine(im, ref, boxes, lines, mode):
    if not boxes or im.shape != ref.shape or mode == 0:
        return boxes, int(not boxes or im.shape != ref.shape)
    h, w = im.shape
    ink = ref < 130
    if (
        not ink.any()
        or (cv.erode(im, np.ones((5, 5), np.uint8))[ink] < 160).mean() < 0.9
    ):
        return boxes, 1
    diff = (im < 155) & (cv.erode(ref, np.ones((5, 5), np.uint8)) > 190)
    refined = []
    refused = 0
    for box in boxes:
        a, b, c, d = np.rint(np.array(box) * [w, h, w, h]).astype(int)
        mask = diff[b:d, a:c].astype(np.uint8)
        if mask.size < 12 or mask.sum() < 12:
            refined.append(box)
            refused += 1
            continue
        if mode in (2, 5, 6):
            n, labels, stats, _ = cv.connectedComponentsWithStats(
                mask if mode != 2 else (im[b:d, a:c] < 145).astype(np.uint8)
            )
            selected = np.where(stats[:, 4] >= 4)[0]
            mask = np.isin(labels, selected[selected != 0]).astype(np.uint8)
        if mode == 3:
            mask = cv.morphologyEx(mask, cv.MORPH_CLOSE, np.ones((3, 7), np.uint8))
        if mode == 4:
            mask[:] = 0
            for s, spans in lines.values():
                for _, _, r in spans:
                    x, y, u, v = np.rint(np.array(r) * [w, h, w, h]).astype(int)
                    if a <= (x + u) / 2 < c and b <= (y + v) / 2 < d:
                        mask[max(0, y - b) : v - b, max(0, x - a) : u - a] = 1
        if mode == 6:
            mask |= diff[b:d, a:c].astype(np.uint8)
            if (
                mask[:2].any()
                or mask[-2:].any()
                or mask[:, :2].any()
                or mask[:, -2:].any()
            ):
                refined.append(box)
                refused += 1
                continue
        y, x = np.nonzero(mask)
        if not len(x):
            refined.append(box)
            refused += 1
            continue
        pad = 7 if mode == 6 else 3 if mode == 5 else 1
        refined.append(
            [
                max(box[0], (a + int(x.min()) - pad) / w),
                max(box[1], (b + int(y.min()) - pad) / h),
                min(box[2], (a + int(x.max()) + pad + 1) / w),
                min(box[3], (b + int(y.max()) + pad + 1) / h),
            ]
        )
    return refined, refused
