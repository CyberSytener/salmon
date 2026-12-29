import cv2 as cv
import numpy as np


def features(image):
    image = cv.resize(image, None, fx=0.5, fy=0.5, interpolation=cv.INTER_AREA)
    points, descriptors = cv.SIFT_create(nfeatures=3200).detectAndCompute(image, None)
    if descriptors is None or len(points) < 40:
        raise ValueError("Insufficient page detail")
    return 2 * np.float32([k.pt for k in points]), descriptors


def identify(image, templates):
    points, desc = features(image)
    matcher = cv.FlannBasedMatcher(dict(algorithm=1, trees=4), dict(checks=48))
    matcher.add([desc])
    matcher.train()
    candidates = []
    for name, (blank, fields, (xy, descriptors)) in templates.items():
        pairs = [
            (a.queryIdx, a.trainIdx)
            for a, b in matcher.knnMatch(descriptors, k=2)
            if a.distance < 0.72 * b.distance
        ]
        if len(pairs) < 40:
            continue
        i, j = np.array(pairs).T
        matrix, keep = cv.findHomography(xy[i], points[j], cv.RANSAC, 5)
        if matrix is None or keep.sum() < 40 or keep.mean() < 0.4:
            continue
        hull = cv.convexHull(xy[i][keep.ravel() > 0])
        if cv.contourArea(hull) < 0.23 * blank.size:
            continue
        h, w = blank.shape
        corners = np.float32([[[0, 0], [w, 0], [w, h], [0, h]]])
        quad = cv.perspectiveTransform(corners, matrix)[0]
        if (
            not cv.isContourConvex(quad)
            or not 0.7 * image.size
            < cv.contourArea(quad, oriented=True)
            < 1.3 * image.size
        ):
            continue
        candidates.append((int(keep.sum()), name, matrix))
    candidates.sort(key=lambda x: x[0], reverse=True)
    if not candidates or (
        len(candidates) > 1 and candidates[1][0] >= 0.8 * candidates[0][0]
    ):
        raise ValueError("Unknown or ambiguous template")
    _, name, matrix = candidates[0]
    blank, fields, _ = templates[name]
    height, width = image.shape
    aligned = cv.warpPerspective(blank, matrix, (width, height), borderValue=255)
    ink = aligned < 130
    if (cv.erode(image, np.ones((5, 5), np.uint8))[ink] < 160).mean() < 0.85:
        raise ValueError("Page mismatch")
    delta = (image < 150) & (cv.erode(aligned, np.ones((5, 5), np.uint8)) > 190)
    boxes = []
    for x, y, u, v in fields:
        corners = np.float32([[[x, y], [u, y], [u, v], [x, v]]])
        poly = cv.perspectiveTransform(corners, matrix)[0]
        if (poly < 0).any() or (poly >= [width, height]).any():
            raise ValueError("Clipped field")
        a, b, w, h = cv.boundingRect(poly)
        region = np.zeros((h, w), np.uint8)
        cv.fillConvexPoly(region, np.rint(poly - [a, b]).astype(np.int32), 1)
        if np.count_nonzero(delta[b : b + h, a : a + w] & region) >= 12:
            boxes.append([a / width, b / height, (a + w) / width, (b + h) / height])
    return name, boxes
