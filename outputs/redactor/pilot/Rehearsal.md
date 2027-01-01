# Technical Rehearsal

On the reference GPU-equipped Windows workstation, Redactor processed all six A/B fixtures under Schedule 1. For Variant A, an automated browser script placed manual masks at pre-known coordinates; for Variant B, it waited for automatic detection, added any missing masks, and unchecked false positives. An independent post-export check verified mask coverage, control-text legibility, metadata stripping, and audio-track removal. All six exports passed verification.

| Format | Manual (Variant A) | Assisted (Variant B) | Adjustments in Variant B |
| --- | ---: | ---: | ---: |
| PDF | 3.10 s | 16.20 s | 2 |
| Photo | 3.00 s | 9.46 s | 0 |
| Video | 4.42 s | 6.86 s | 0 |

Manual durations above reflect scripted coordinate placement rather than human visual scanning and decision-making, which are measured during live operator trials. Clean-machine cold-start behavior is verified separately under the pilot protocol. [Rehearsal Log](Rehearsal.csv)
