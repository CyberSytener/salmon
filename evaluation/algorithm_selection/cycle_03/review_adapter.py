"""Offline review boundary. No mutation of findings. No export operation."""

from shadow import shadow


def preview(existing, *, enabled=False, fields=(), page=None, lines=None, raster=False):
    if not enabled:
        return existing, (), (), False
    try:
        from recovery import recover
        from address import proposals

        hints = shadow(fields)
        if raster:
            if page is None or page.rotation:
                return existing, (), hints, True
            combined, events = recover(page, lines, existing, 240, True, "eng", 1200)
            optional = combined[len(existing) :]
            review = any(r["review"] for r in events)
        else:
            optional = proposals(lines or {})
            review = False
        return (
            existing,
            tuple(optional),
            hints,
            review or bool(optional) or "REVIEW" in hints,
        )
    except Exception:
        return existing, (), (), True
