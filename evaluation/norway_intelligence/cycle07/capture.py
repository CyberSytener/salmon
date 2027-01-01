from boundary import *
from panel import make

lab = root / "no07-lab"
lab.mkdir(exist_ok=True)


def clock(proc):
    c = proc.cpu_times()
    return c.user + c.system


def run(worker):
    rows = []
    me = psutil.Process()
    for amounts in (False, True):
        for p in providers:
            for name, case in make().items():
                with setup(p, amounts) as (h, g, rec):
                    for i, text in enumerate(case.get("docs", [])):
                        h.ingest_bytes(
                            f"invoice-{i}.txt" if name == "fin" else f"note-{i}.txt",
                            text.encode(),
                            workspace_id="cycle-seven",
                        )
                    start = time.perf_counter()
                    cpu = clock(me) + clock(worker)
                    r = prepare(g, p, case)
                    status = execute(g, r)
                    dt = (time.perf_counter() - start) * 1000
                    cpu = 1000 * (clock(me) + clock(worker) - cpu)
                    assert (status == 200) == (len(rec.calls) == 1)
                    insp = r["inspection"]
                    assert insp["localModelRequired"]
                    if insp["localModelFailed"]:
                        assert not rec.calls
                    key = f"{p}-{int(amounts)}-{name}"
                    row = dict(
                        key=key,
                        case=name,
                        amounts=amounts,
                        provider=p,
                        decision=r["decision"],
                        failed=insp["localModelFailed"],
                        inspected="local_model_inspected" in insp["inspectorNotes"],
                        status=status,
                        dispatch=len(rec.calls),
                        sources=len(r["citations"]),
                        summary=bool(r["financialSummary"]["byCurrency"]),
                        wallMs=round(dt, 2),
                        cpuMs=round(cpu, 2),
                        gatewayMiB=round(me.memory_info().peak_wset / 2**20, 1),
                        modelMiB=round(worker.memory_info().peak_wset / 2**20, 1),
                    )
                    print(
                        key,
                        status,
                        row["failed"],
                        row["sources"],
                        row["summary"],
                        round(dt),
                        flush=True,
                    )
                    packet = dict(
                        body=rec.calls[0][1] if rec.calls else None,
                        prepared=r["outboundPayload"],
                        policy=r["policyHash"],
                        version=r["policyVersion"],
                        sha=r["payloadSha256"],
                        same=bool(rec.calls and rec.calls[0][2] == r["payloadSha256"]),
                    )
                    (lab / (key + ".json")).write_text(
                        json.dumps(packet), encoding="utf8"
                    )
                    rows.append(row)
                    (lab / "rows.json").write_text(json.dumps(rows), encoding="utf8")
    assert not blocked
    save("requests", rows)


if __name__ == "__main__":
    with live() as worker:
        run(worker)
