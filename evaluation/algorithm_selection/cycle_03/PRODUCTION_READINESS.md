# Integration proposals, all off by default

No automatic integration. Run offline using bundled Python, PyMuPDF, NumPy, Pillow and existing OpenCV on Windows. No new weights. Isolate experiments from production imports. Never log originals, text, coordinates tied to identities or prompts. Allow only aggregate counters and timings. Fail closed to unchanged baseline with REVIEW. No component authorizes export. Freeze regression fixtures, run verify, spatial, photo, dictionary, security and export coverage suites before any pilot. Check actual portable build on a separate device. Rollback disables the relevant flag, clears per-document state, restores stock path and requires no database migration.

| Proposed feature | Insertion point and proposed limits | Required review |
|---|---|---|
| SAAP_ADDRESS_SHADOW | After scan_page, separate suggestions only. Cap 2000 lines and 50 ms, 16 MiB extra. | Check address collisions, multi-column adjacency and partial line boxes. Disable to drop suggestions. |
| SAAP_EVIDENCE_SHADOW | After mandatory merge, no deletion. Cap 1000 candidates, 25 ms and 16 MiB. | Verify value and context disagreements always preserve baseline. No automatic PUBLIC_HINT rejection. |
| SAAP_ROI_RETRY | After normal OCR, at most three crops, 240 dpi, longest side <=2998, proposed 1200 ms soft budget and 128 MiB extra. | Reject unsupported transforms, check clipped fields, merge as optional review items only. |
| SAAP_GEOMETRY_AUDIT | Compare only after registration, preserve all original boxes. Proposed single page, 2400 pixels, 1 s, 256 MiB extra. | Research only. Outside-field miss blocks automatic refinement. |

Limits above are proposed integration budgets. The adapter enforces a soft time and geometry limit for retries, not process-level hard limits. Resource watchdog and portable packaging remain unimplemented. Use review_adapter.preview with enabled=False as identity default. Test offline on synthetic data before any opt-in. review_timer.py measures actual elapsed time and explicit correction counts only when a participant uses it. No pilot run in this study.
