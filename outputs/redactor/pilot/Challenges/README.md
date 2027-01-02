# OCR Challenge Fixtures

This suite comprises four rasterized PDF scans and four synthetic JPEG inspection-card photos. Each fixture embeds a single fictional email address that must be completely covered by an opaque mask on export while both operational control lines (defect: pump vibration; status: inspection required) remain legible.

| Challenge Condition | PDF | Photo |
| --- | --- | --- |
| Small text, 19 px height on a 1440 × 900 raster | [PDF](small/document.pdf) | [JPEG](small/photo.jpg) |
| Counter-clockwise 8° raster skew | [PDF](skew/document.pdf) | [JPEG](skew/photo.jpg) |
| Low contrast, text luminance 154 on 207 background (0–255 scale) | [PDF](faded/document.pdf) | [JPEG](faded/photo.jpg) |
| Combined small text, low contrast, and clockwise 7° skew | [PDF](mixed/document.pdf) | [JPEG](mixed/photo.jpg) |

For an unattended technical check, enable detection, wait for completion, export the redacted copy, and verify complete email coverage alongside legibility of both control lines.
