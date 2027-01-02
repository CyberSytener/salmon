"""Independent pixel-level verification for exported redacted PDFs (CX-01 / V01-V07).

Re-opens serialized PDF bytes, checks structural integrity and empty metadata,
verifies each page holds exactly one upright full-page raster image with no text,
annotations, widgets, links, drawings, or attachments, and verifies at native
embedded raster resolution (page-by-page, sequentially) that every requested
mask's mandatory core pixels are strictly RGB (0, 0, 0).

Error messages intentionally contain only a stable reason code and optional
1-based page number so OCR text, names, tokens, or raw bytes never leak.
"""

from __future__ import annotations

import io
import math
import time
from typing import Any

import numpy as np
from PIL import Image
import pymupdf

_RECT_TOL_PT = 1.5
_POLY_INSET_PX = 0.75


class PDFVerificationError(ValueError):
    """Privacy-safe failure raised when an exported PDF fails verification."""

    def __init__(self, code: str, page: int | None = None):
        self.code = str(code)
        self.page = int(page) if page is not None else None
        msg = f"PDF_VERIFY_FAILED:{self.code}"
        if self.page is not None:
            msg += f":PAGE_{self.page}"
        super().__init__(msg)


def _polygon_interior_mask(
    vertices: list[tuple[float, float]],
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    inset_px: float = _POLY_INSET_PX,
) -> np.ndarray:
    """Boolean mask of pixel centers (cx+0.5, cy+0.5) strictly inside convex polygon by >= inset_px."""
    n = len(vertices)
    if n < 3 or x1 <= x0 or y1 <= y0:
        return np.zeros((0, 0), dtype=bool)
    # Compute signed area to orient half-planes consistently.
    area2 = 0.0
    for i in range(n):
        ax, ay = vertices[i]
        bx, by = vertices[(i + 1) % n]
        area2 += ax * by - bx * ay
    if abs(area2) <= 1e-6:
        return np.zeros((0, 0), dtype=bool)
    sign = 1.0 if area2 > 0 else -1.0

    xs = np.arange(x0, x1, dtype=np.float64) + 0.5
    ys = np.arange(y0, y1, dtype=np.float64) + 0.5
    grid_x, grid_y = np.meshgrid(xs, ys)
    inside = np.ones(grid_x.shape, dtype=bool)
    for i in range(n):
        ax, ay = vertices[i]
        bx, by = vertices[(i + 1) % n]
        ex, ey = bx - ax, by - ay
        elen = math.hypot(ex, ey)
        if elen <= 1e-9:
            return np.zeros((0, 0), dtype=bool)
        # Signed perpendicular distance inward from directed edge (a -> b).
        dist = sign * (ex * (grid_y - ay) - ey * (grid_x - ax)) / elen
        inside &= dist >= inset_px
        if not np.any(inside):
            break
    return inside


def _verify_page_masks(
    arr: np.ndarray,
    masks: list[tuple[Any, Any]],
    page_1based: int,
) -> int:
    height, width = arr.shape[:2]
    if height <= 0 or width <= 0:
        raise PDFVerificationError("EMPTY_IMAGE", page_1based)
    verified = 0
    for box, polygon in masks:
        if polygon is not None:
            verts = [(round(float(x) * width), round(float(y) * height)) for x, y in polygon]
            if len(verts) < 3:
                raise PDFVerificationError("INVALID_POLYGON", page_1based)
            min_x = max(0, int(math.floor(min(vx for vx, _ in verts))))
            min_y = max(0, int(math.floor(min(vy for _, vy in verts))))
            max_x = min(width, int(math.ceil(max(vx for vx, _ in verts))))
            max_y = min(height, int(math.ceil(max(vy for _, vy in verts))))
            if max_x <= min_x or max_y <= min_y:
                raise PDFVerificationError("EMPTY_POLYGON_INTERIOR", page_1based)
            interior = _polygon_interior_mask(verts, min_x, min_y, max_x, max_y, _POLY_INSET_PX)
            if interior.size == 0 or not np.any(interior):
                raise PDFVerificationError("EMPTY_POLYGON_INTERIOR", page_1based)
            region = arr[min_y:max_y, min_x:max_x]
            if np.any(region[interior] != 0):
                raise PDFVerificationError("UNCOVERED_POLYGON_PIXEL", page_1based)
            verified += 1
        else:
            bx0, by0, bx1, by1 = box
            # Mandatory core bounds without any slack (+/- 0 px).
            x0 = max(0, math.floor(float(bx0) * width))
            y0 = max(0, math.floor(float(by0) * height))
            x1 = min(width, math.ceil(float(bx1) * width))
            y1 = min(height, math.ceil(float(by1) * height))
            if x1 <= x0 or y1 <= y0:
                raise PDFVerificationError("EMPTY_RECT_MASK", page_1based)
            if np.any(arr[y0:y1, x0:x1] != 0):
                raise PDFVerificationError("UNCOVERED_RECT_PIXEL", page_1based)
            verified += 1
    return verified


def _image_covers_page_upright(img_info: dict[str, Any], page_rect: pymupdf.Rect) -> bool:
    bbox = img_info.get("bbox")
    if not bbox or len(bbox) != 4:
        return False
    ix0, iy0, ix1, iy1 = (float(v) for v in bbox)
    if (
        abs(ix0 - page_rect.x0) > _RECT_TOL_PT
        or abs(iy0 - page_rect.y0) > _RECT_TOL_PT
        or abs(ix1 - page_rect.x1) > _RECT_TOL_PT
        or abs(iy1 - page_rect.y1) > _RECT_TOL_PT
    ):
        return False
    transform = img_info.get("transform")
    if transform and len(transform) == 6:
        a, b, c, d = (float(transform[0]), float(transform[1]), float(transform[2]), float(transform[3]))
        # Upright full-page image has positive diagonal scaling and zero rotation/skew.
        if abs(b) > 1e-3 or abs(c) > 1e-3 or a <= 0 or d <= 0:
            return False
    return True


def _has_dict_payload(doc: pymupdf.Document, xref: int, key: str) -> bool:
    kind, raw = doc.xref_get_key(xref, key)
    if kind == "null":
        return False
    if kind == "xref":
        return bool(doc.xref_get_keys(int(raw.split()[0])))
    if kind == "dict":
        return raw.replace(" ", "") != "<<>>"
    return True


def verify_exported_pdf(
    output_bytes: bytes,
    expected_pages: int,
    masks_by_page: dict[int, list[tuple[Any, Any]]],
) -> dict[str, Any]:
    """Independently verify structural hygiene and pixel-level black coverage of an exported PDF."""
    if not isinstance(output_bytes, (bytes, bytearray)) or not output_bytes.startswith(b"%PDF-"):
        raise PDFVerificationError("INVALID_PDF_BYTES")
    t0 = time.perf_counter()
    total_masks = 0
    try:
        doc = pymupdf.open(stream=bytes(output_bytes), filetype="pdf")
    except Exception:
        raise PDFVerificationError("PDF_OPEN_FAILED")
    try:
        if len(doc) != expected_pages:
            raise PDFVerificationError("PAGE_COUNT_MISMATCH")
        if doc.embfile_count():
            raise PDFVerificationError("EMBEDDED_FILES_PRESENT")
        if doc.get_xml_metadata():
            raise PDFVerificationError("XML_METADATA_PRESENT")
        cat = doc.pdf_catalog()
        # Inspect both the trailer (-1) and Catalog (PDF 2.0 / MuPDF 1.28 attaches /Info to Catalog).
        for holder in (-1, cat):
            if holder and (_has_dict_payload(doc, holder, "Info") or _has_dict_payload(doc, holder, "PieceInfo")):
                raise PDFVerificationError("INFO_METADATA_PRESENT")
        if cat:
            if doc.xref_get_key(cat, "Metadata")[0] != "null":
                raise PDFVerificationError("XML_METADATA_PRESENT")
            if doc.get_toc() or _has_dict_payload(doc, cat, "Outlines"):
                raise PDFVerificationError("OUTLINES_PRESENT")
            for active_key in ("OpenAction", "AA", "AcroForm", "Names"):
                if _has_dict_payload(doc, cat, active_key):
                    raise PDFVerificationError("ACTIVE_CONTENT_PRESENT")

        for idx, page in enumerate(doc):
            p1 = idx + 1
            if doc.xref_get_key(page.xref, "Metadata")[0] != "null":
                raise PDFVerificationError("XML_METADATA_PRESENT", p1)
            if _has_dict_payload(doc, page.xref, "PieceInfo"):
                raise PDFVerificationError("INFO_METADATA_PRESENT", p1)
            if _has_dict_payload(doc, page.xref, "AA"):
                raise PDFVerificationError("ACTIVE_CONTENT_PRESENT", p1)
            if page.get_text():
                raise PDFVerificationError("TEXT_LAYER_PRESENT", p1)
            if page.get_links():
                raise PDFVerificationError("LINKS_PRESENT", p1)
            if page.first_annot is not None:
                raise PDFVerificationError("ANNOTATIONS_PRESENT", p1)
            if page.first_widget is not None:
                raise PDFVerificationError("WIDGETS_PRESENT", p1)
            if page.get_drawings():
                raise PDFVerificationError("DRAWINGS_PRESENT", p1)
            imgs = page.get_image_info(xrefs=True)
            if len(imgs) != 1:
                raise PDFVerificationError("UNEXPECTED_IMAGE_COUNT", p1)
            img_info = imgs[0]
            xref = int(img_info.get("xref") or 0)
            if xref <= 0:
                raise PDFVerificationError("MISSING_IMAGE_XREF", p1)
            if not _image_covers_page_upright(img_info, page.rect):
                raise PDFVerificationError("IMAGE_GEOMETRY_MISMATCH", p1)

            page_masks = masks_by_page.get(idx, [])
            if not page_masks:
                continue
            raw_img = doc.extract_image(xref)
            raw_bytes = raw_img.get("image") if isinstance(raw_img, dict) else None
            if not raw_bytes:
                raise PDFVerificationError("IMAGE_EXTRACT_FAILED", p1)
            with Image.open(io.BytesIO(raw_bytes)) as pil_img:
                rgb_img = pil_img.convert("RGB")
                arr = np.asarray(rgb_img, dtype=np.uint8)
            total_masks += _verify_page_masks(arr, page_masks, p1)
            del arr, rgb_img, raw_img, raw_bytes
    finally:
        doc.close()

    return {
        "ok": True,
        "pages": expected_pages,
        "masksVerified": total_masks,
        "verifyMs": round((time.perf_counter() - t0) * 1000.0, 2),
    }
