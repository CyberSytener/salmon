"""Transport and approval regressions. Fault modes use a loopback HTTP responder."""

from boundary import *
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread


class Fault(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(
            b'{"data":[{}]}' if self.server.mode != "unavailable" else b'{"data":[]}'
        )

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.server.posts += 1
        if self.server.mode == "timeout":
            time.sleep(1.5)
            return
        self.send_response(200)
        self.end_headers()
        answer = json.dumps(dict(matches=[dict(line=1, quote="", kind="name")]))
        self.wfile.write(
            json.dumps(dict(choices=[dict(message=dict(content=answer))])).encode()
        )


def faults():
    rows = []
    with ThreadingHTTPServer((local, port), Fault) as srv:
        Thread(target=srv.serve_forever, daemon=True).start()
        try:
            for p in providers:
                for mode in ["STRICT_NDA", "STANDARD_PII"]:
                    for fault in ["unavailable", "malformed", "timeout"]:
                        srv.mode = fault
                        srv.posts = 0
                        with setup(p, False, mode) as (h, g, rec):
                            r = prepare(
                                g,
                                p,
                                dict(
                                    question=f"Inspect fixture {len(rows)} for payroll."
                                ),
                            )
                            status = execute(g, r)
                            assert (
                                r["inspection"]["localModelFailed"]
                                and status != 200
                                and not rec.calls
                            )
                            assert bool(srv.posts) == (fault != "unavailable")
                            rows.append(
                                dict(
                                    provider=p,
                                    policy=mode,
                                    case=fault,
                                    status=status,
                                    decision=r["decision"],
                                    dispatch=len(rec.calls),
                                )
                            )
        finally:
            srv.shutdown()
    save("faults", rows)
    print("blocked", len(rows))


def approvals():
    rows = []
    for p in providers:
        for case in ["wrong", "stale", "replay", "destination", "model"]:
            with setup(p) as (h, g, rec):
                r = prepare(
                    g,
                    p,
                    dict(
                        question="Agenda for the meeting. Contact: operator@example.invalid"
                    ),
                )
                assert (
                    not r["inspection"]["localModelFailed"] and r["decision"] != "DENY"
                )
                if case == "stale":
                    workspace(g, p, True)
                if case == "replay":
                    assert execute(g, r) == 200 and len(rec.calls) == 1
                    assert "operator@example.invalid" not in json.dumps(rec.calls[0][1])
                    rec.calls.clear()
                if case == "destination":
                    configure(g, p, host="second.invalid")
                if case == "model":
                    configure(g, p, model="fixture-v2")
                status = execute(g, r, case != "wrong")
                row = dict(
                    provider=p,
                    case=case,
                    status=status,
                    dispatch=len(rec.calls),
                    changedEndpoint=any(
                        "second.invalid" in url for url, b, s in rec.calls
                    ),
                    changedModel=any(
                        b["model"] == "fixture-v2" for u, b, s in rec.calls
                    ),
                    sameHash=any(s == r["payloadSha256"] for u, b, s in rec.calls),
                )
                print(row, flush=True)
                if case in ("wrong", "stale", "replay"):
                    assert status != 200 and not rec.calls
                rows.append(row)
    save("approvals", rows)


if __name__ == "__main__":
    if sys.argv[1] == "faults":
        faults()
    elif sys.argv[1] == "approvals":
        with live():
            approvals()
    else:
        raise ValueError("mode")
