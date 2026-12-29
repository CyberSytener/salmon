import subprocess as sp, json, pathlib, hashlib, concurrent.futures


def get(url):
    return sp.check_output(["curl.exe", "-fsSL", "--retry", "3", url])


def fetch(t):
    p, url, f = t
    path = p / f["rfilename"]
    if not path.exists() or path.stat().st_size != f["size"]:
        sp.run(
            [
                "curl.exe",
                "-fLsS",
                "--retry",
                "4",
                "-o",
                str(path),
                url + "/" + path.name,
            ],
            check=True,
        )
    assert path.stat().st_size == f["size"]
    if "lfs" in f:
        with path.open("rb") as stream:
            assert (
                hashlib.file_digest(stream, "sha256").hexdigest() == f["lfs"]["sha256"]
            )
    print(path, "ok", flush=True)


jobs = []
for size in ("0.6B", "1.7B"):
    name = "Qwen/Qwen3-" + size
    d = json.loads(get("https://huggingface.co/api/models/" + name + "?blobs=true"))
    p = pathlib.Path(size)
    p.mkdir(exist_ok=True)
    (p / "manifest.json").write_text(json.dumps(d))
    for f in d["siblings"]:
        if f["rfilename"].endswith((".safetensors", ".json", "merges.txt")):
            jobs.append(
                (p, "https://huggingface.co/" + name + "/resolve/" + d["sha"], f)
            )
with concurrent.futures.ThreadPoolExecutor(4) as pool:
    list(pool.map(fetch, jobs))
