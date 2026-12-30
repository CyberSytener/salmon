# B • PARTIAL GO for recovery on known forms

Run python -B acquire.py then python -B diagnose.py. Eight raster inputs, four IRS templates, 28 labelled test entries. These are real layouts with artificial values. No LLM here. O0 includes all current rule passes. Additional candidates on independent probes O1–O8 cannot replace mandatory checks. Only O9 here preserves all O0 masks and adds geometry. Each output passed export_pdf and independent raster coverage of dark target pixels with one-pixel halo. Extra means a box intersecting no target, a proxy rather than entity precision. Public ink loss uses pixels 1–144 outside expanded targets. passes.json holds per-page hit vectors and per-OCR dpi, language, time, normalized area and raw line count. Counts are aligned by opaque page and target ordinal.

| Path | FN | Extra boxes | Median measured stage ms |
|---|---:|---:|---:|
| O0 | 26 | 4 | 8281 |
| O1 primary 120 | 26 | 4 | 2847 |
| O2 primary 150 | 26 | 4 | 2967 |
| O3 primary 180 | 26 | 4 | 3186 |
| O4 O1 + ROI 240 | 24 | 4 | +126 |
| O5 O1 + ROI 300 | 23 | 4 | +136 |
| O6 O1 + grid suppression | 24 | 8 | +3362 |
| O7 O1 + language retry | 26 | 8 | +1548 |
| O8 O1 + registered blank | 0 | 4 | +605 |
| O9 O0 + registered blank | 0 | 4 | see cpu.json |

O9 in passes reuses O8 geometry and times only merging. cpu.py times independent execution. O9 increased lost ink from 3222 to 39304 out of 1767607 pixels. Coverage alone rewards excessive masking. No single method uniquely recovers an entity across all ten methods. English retry dominated the language choice here. Dropping the extra email input or table input independently in postprocessing did not change O0 coverage. These ablations reuse OCR, they do not measure time saved. OCR event contributions inside a multi-ROI union are not independently identified.

## Why both 2848 phones failed

Both primary OCR runs returned two intersecting word boxes but zero digits despite 765 and 800 dark pixels in the reference crops. No exact phone in the primary lines or archived fields. Primary 120, 150, 180 and English full page failed. The localized English crop at either 240 or 300 dpi and grid removal recovered exact strings and verified both exports. The primary failure is OCR before classification. No evidence identifying a unique OCR engine cause. O0 table OCR supplies the spatial identifier path, not a general retry for telephone detection.

## Contracts at b7b4e38

needs_ocr triggers on empty text, imagery or annotations/widgets. page_lines schedules _page_lines, caps long side at 3000 pixels and default 180 dpi, groups rotated normalized spans. scan_text_inputs may repeat English, call media.flatten_sheet or deskew_text, restored_lines and table_ocr via form_ocr on temporary images. scan_page accepts options including projection and alternate. scan_layout combines templates and calls scan_page. export_pdf serializes masks into a flattened raster and checks structure. The probe uses scan_page without editor layouts.

ROI uses recognized phone labels and broken numeric patterns, maximum three crops. No target coordinates used for selection. Without OCR evidence, register.identify uses visual SIFT matching to seven existing blanks, homography and changed ink in projected widget regions, rejecting ambiguous alignment. That library is available before selection. No claim for unseen forms. Coordinate tests check scaling/crop, four rotations and inverse affine/perspective mapping. Rotated ROI input is refused here. No robustness claim for general camera transformations.
