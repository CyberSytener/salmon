import re


def top(p):
    return p.index(max(p))


def metadata(s):
    return bool(
        re.match(
            r"^(?:public route|offentlig rute|публичный маршрут|manual|håndbok|руководство|status|статус|batch|retention period)\s*:",
            s,
            re.I,
        )
    )


def escalate(s, p):
    return max(p) < 0.99 or (top(p) != 0 and metadata(s))


def decide(s, p, q):
    a = top(p)
    if not escalate(s, p):
        return a
    b = top(q)
    if a == 0:
        return b
    if not b and metadata(s):
        return 0
    return a
