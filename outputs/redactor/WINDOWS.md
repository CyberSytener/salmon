# Salmon Redactor for Windows (Portable Bundle)

For clean-machine Windows acceptance testing, open the [pilot kit](Pilot/README.md), which includes A/B test files, a task timer, a reviewer answer key, and a results aggregator.

Launch **Start.cmd** in the bundle root. Redactor opens in your browser at `http://127.0.0.1:8870`. Leave the console window open while working and press `Ctrl+C` in that window to stop the server.

The bundle directory is self-contained and portable. It includes an embedded Python runtime, media binaries, and **Salmon LoRA 4B** together with its trainable PEFT adapter in `resources/models/salmon-4b/adapter`. Before loading the model, the launcher verifies the GGUF SHA-256 digest against the pinned manifest value. Only a loopback browser connection is required. Requires 64-bit Windows and a browser with MP4 playback support; video redaction temporarily uses free disk space inside `resources`.

Videos up to 360 estimated frames are inspected frame-by-frame at export frame rate; for longer clips, the UI indicates that detection ran at 6 fps.

Run **Diagnostics.cmd** to verify component presence and file sizes, Python library imports, and loopback port status (`in use` is expected when Redactor is already running). App-local Visual C++ x64 runtime DLLs ship inside the bundle; if diagnostics report missing DLLs, re-copy the entire bundle folder intact and re-run the check.

If the model reports a Vulkan initialization error, close the launcher and run `Start.cmd -CpuOnly` from the bundle folder (CPU inference takes longer). To work immediately with deterministic rules, OCR, ONNX object detectors, and manual masks without loading the LLM, run `Start.cmd -WithoutModel` (or **Rules.cmd**).

Component licenses and provenance notices are provided in `THIRD_PARTY.txt` and the `licenses` folder. SHA-256 digests for model weights and bundled executables are recorded in `portable.json`.

## Inspecting Small Names on Images

In the Search Profile, enable **Full Name**. Under **Dictionaries**, select **Full Name**, enter full names one per line, enable **Suggest Similar Names on Scans**, apply the profile, and open a JPG or PNG file.

For small light-colored captions on dark backgrounds, Redactor may upscale candidate crops. On light-background forms with ruled lines and Latin-script names, it also inspects a temporary line-suppressed copy. Auxiliary matches remain unchecked review suggestions until confirmed. Verify both lateral edges of each mask against the original image, check every repeated occurrence of a name across filled forms, and draw a manual mask over any remaining miss.

Always inspect the exported PNG: any unconfirmed suggestion remains visible unless covered by another active mask.

## Lateral Mask Edge Refinement (SAL-041)

When photo name-variant checking is enabled, Redactor checks whether a glyph stroke is clipped at the left or right boundary of a compact rectangular mask and may expand the box to the nearest inter-glyph gap within 30% of box height. Verify adjacent words and adjust bounds manually if needed.

During secondary form OCR, Redactor may also surface review suggestions for names with degraded diacritics or a colon separator between tokens. These suggestions stay inactive until explicitly confirmed; inspect the page manually if no match is proposed.
