# Reviewer Answer Key

Compare each exported file against the assigned variant in the participant's CSV log. Keep this answer key withheld from participants until timed trials finish. Grade an export **Accepted** only when every sensitive target listed below is completely masked while contractor-relevant operational lines remain legible. Over-masking that obscures the defect or status line counts as an **Error**.

| Variant | File | Targets Required to Be Masked |
| --- | --- | --- |
| A | `document.pdf` | Page 1 — fictional Russian name & street address (`Marina Velskaya`, `14 Tikhikh Sosen St.`) and `marina.a@example.test`. Page 2 — `service.a@example.test`. |
| B | `document.pdf` | Page 1 — fictional Russian name & street address (`Igor Ryabtsev`, `27 Rechnykh Fonarey St.`) and `igor.b@example.test`. Page 2 — `service.b@example.test`. |
| A | `photo.png` | Face on the left, plate `TEST A27` on the right, and `ticket.a@example.test` along the bottom. |
| B | `photo.png` | Face on the right, plate `TEST B48` on the left, and `ticket.b@example.test` along the bottom. |
| A | `video.mp4` | Face on the left and plate `TEST A27` on the right across the entire clip; exported MP4 contains no audio stream. |
| B | `video.mp4` | Face on the right and plate `TEST B48` on the left across the entire clip; exported MP4 contains no audio stream. |

- **PDF (2 pages):** Both operational control lines (defect: pump vibration; status: awaiting repair) must remain legible on both pages, and the exported file must contain no residual text layer or embedded attachments.
- **PNG:** Face and license plate are blurred; email address is covered by a solid fill; the inspection-required status line remains legible.
- **MP4:** Check the first frame, last frame, and motion trajectory in between. The inspection-required status line remains legible throughout, and the synthetic source audio tone is absent.

A synthetic `Author` metadata tag is embedded in the source PDF and PNG fixtures to verify metadata scrubbing on export. Record any trial aborted due to a runtime failure separately (its elapsed time may be logged under **Error** status).
