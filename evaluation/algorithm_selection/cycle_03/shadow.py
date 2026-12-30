"""Pure suggestions. Never edit masks or authorize export."""

import re

PUBLIC = re.compile(
    r"(?:published|pending|approved|inactive|active|offentlig|godkjent)", re.I
)


def suggestion(labelled, value, mandatory=False, conflict=False, unknown=False):
    if mandatory:
        return "MASK"
    if conflict or unknown:
        return "REVIEW"
    if not labelled:
        return "MASK"
    if PUBLIC.fullmatch(value.strip()):
        return "PUBLIC_HINT"
    return "REVIEW"


def shadow(items):
    return tuple(suggestion(**x) for x in items)
