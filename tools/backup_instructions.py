"""Snapshot Salmon instructions locally. Never follow links below project roots."""

import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED, BadZipFile
from zlib import error as CompressionError

PROJECTS = ("repo", "original-repo", "salmon-platform", "small-qwen")
PATTERNS = (
    "*.md",
    "docs/**/*.md",
    "tools/*.md",
    "training/*.md",
    "evaluation/*.md",
    "evaluation/small-qwen/*.md",
    "outputs/redactor/*.md",
    "outputs/redactor/pilot/*.md",
    "vision/*.md",
    ".github/*.md",
    ".agents/skills/**/SKILL.md",
    ".codex/skills/**/SKILL.md",
)


def snapshot(workspace, destination):
    files = {}
    for project in PROJECTS:
        base = (workspace / project).resolve(strict=True)
        for pattern in PATTERNS:
            for path in base.glob(pattern):
                if path.is_file() and path.resolve().is_relative_to(base):
                    files[project + "/" + path.relative_to(base).as_posix()] = (
                        path.read_bytes()
                    )
    required = (
        "repo/README.md",
        "repo/docs/SALMON_VISION_ROADMAP.md",
        "salmon-platform/AGENTS.md",
        "salmon-platform/docs/backlog.md",
    )
    if any(not files.get(k) for k in required):
        raise RuntimeError("Missing critical instruction files")
    manifest = {k: hashlib.sha256(v).hexdigest() for k, v in sorted(files.items())}
    destination.mkdir(parents=True, exist_ok=True)
    previous = sorted(destination.glob("salmon-*.zip"))
    if previous:
        try:
            with ZipFile(previous[-1]) as archive:
                if json.loads(archive.read("manifest.json")) == manifest and all(
                    archive.read(k) == v for k, v in files.items()
                ):
                    return previous[-1]
        except (BadZipFile, KeyError, ValueError, CompressionError, EOFError):
            # Preserve the damaged archive and write a new snapshot.
            pass
    tmp = destination / datetime.now().strftime("salmon-%Y%m%d-%H%M%S-%f.part")
    with ZipFile(tmp, "x", ZIP_DEFLATED) as archive:
        for k, v in files.items():
            archive.writestr(k, v)
        archive.writestr("manifest.json", json.dumps(manifest, indent=2))
    with ZipFile(tmp) as archive:
        if any(archive.read(k) != v for k, v in files.items()):
            raise IOError("Archive verification failed")
    result = tmp.with_suffix(".zip")
    tmp.rename(result)
    return result


if __name__ == "__main__":
    print(snapshot(Path(sys.argv[1]), Path(sys.argv[2])))
