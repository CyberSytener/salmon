# Local Salmon Instruction Backups

`backup_instructions.py` accepts the workspace root directory (containing `repo`, `original-repo`, `salmon-platform`, and `small-qwen`) together with a destination archive folder:

    python -I backup_instructions.py WORKSPACE BACKUPS

The script snapshots Markdown files from each project root, `docs/`, and selected training, evaluation, and Redactor directories as governed by `PATTERNS` (covering `AGENTS.md`, roadmaps, backlogs, build guides, and experiment reports). It is a selective documentation archive—model weights, databases, and raw registry dumps are excluded.

Whenever tracked content changes, the script writes a new timestamped ZIP archive preserving relative paths plus a `manifest.json` of SHA-256 digests, re-reading archived entries prior to atomic rename. Earlier archives are retained; if the latest archive is corrupt, the next run creates a fresh snapshot, and missing mandatory instruction files abort the run with a non-zero exit code.

To restore, extract the desired ZIP archive into a separate staging folder, verify SHA-256 digests against `manifest.json`, and copy back only the required files. Archives are unencrypted and should reside in an access-restricted local directory.

On the primary Windows workstation, a scheduled task named `Salmon Instruction Backup` runs daily at 19:00 in the user session (with run-after-missed-start enabled) against a standalone installed copy of the script that does not auto-pull from Git.
