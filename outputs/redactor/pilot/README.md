# Clean-Machine Windows Pilot Guide

This kit contains six synthetic training/evaluation files (two A/B variants across three media formats) designed for paired timing comparisons. All names, street addresses, plate numbers, and contact details are fictional.

[Additional OCR Challenge Fixtures](Challenges/README.md) test small print, skew, and faded low-contrast scans.

## First-Run Verification

1. Copy the entire `Redactor Windows` directory onto a clean 64-bit Windows machine. Disconnect external network access when verifying offline operation. Record the Windows build, installed RAM, CPU vs. GPU mode, and host type (distinguishing Windows Sandbox / VM runs from bare-metal PCs).
2. Run **Diagnostics.cmd** from the bundle root and record any missing-component or import warnings. Launch **Start.cmd** (or **Start.cmd -CpuOnly** for CPU-only hosts) and record cold-start time until the local model reports ready.
3. Verify initial opening of one PDF, PNG, and MP4 file, close the launcher window, and perform a second cold/warm launch check (keeping networking disabled throughout offline validation). Proceed to paired operator timing once the model is ready and all three formats open cleanly.

### Clean Environment via Windows Sandbox

If Windows Sandbox is enabled on the host, run **Sandbox.cmd**. It generates an offline `.wsb` configuration with networking disabled and 12 GB RAM, mounts the bundle folder read-only, copies a working instance onto the Sandbox desktop, and maps **C:\PilotResults** for saving logs and exported files before closing the sandbox. Inside Windows Sandbox, launch Redactor with **-CpuOnly**. Aggregate reports on the host after closing the sandbox. [Windows Sandbox configuration reference](https://learn.microsoft.com/en-us/windows/security/application-security/application-isolation/windows-sandbox/windows-sandbox-configure-using-wsb-file)

## Paired Time-Savings Protocol

In this pilot, the manual baseline uses the exact same Redactor UI and export pipeline with automatic search categories unchecked, isolating the net time contribution of automated detection. To benchmark against an organization's legacy workflow, run a separate timing pass with their existing tools.

1. Let each participant practice opening a file, drawing a mask, and exporting on a separate warm-up sample, reserving the A/B pilot files for timed trials. Assign a participant ID (e.g., **P01**) and rotate schedules 1–4 across participants to counterbalance mode order and A/B variants on the same machine.
2. Open **Pilot.cmd**. Before a **Manual** trial, uncheck all categories in the Search Profile. Before an **Assisted** trial, click **Select All** and **Apply**. Reload the Redactor browser tab whenever switching modes so the prior file is closed cleanly.
3. Click **Start** immediately before opening the source file. Elapsed time covers detection wait, mask review/editing, export, and visual inspection of the downloaded output. Click **Finish** once the participant confirms the exported copy. Save exported files named by participant ID, format, and variant so they link unambiguously to the CSV log.
4. An independent reviewer grades each output as **Accepted** or **Error** against the [Reviewer Answer Key](Review.md). Place each participant's final downloaded CSV log into **Pilot/Results** (one final log per participant).
5. Run **Summary.cmd** to compare median completion times by format, environment, and CPU/GPU mode across pairs where both outputs passed review (errors and incomplete pairs are tallied separately). Target pilot threshold: **≥ 30% time savings** with zero quality regressions.

## Participant Tasks

| Source File | Redaction Objective Prior to External Sharing |
| --- | --- |
| `document.pdf` | Redact full name, street address, and contact details on both pages while keeping the defect description and status line legible. Save PDF. |
| `photo.png` | Blur the person's face and vehicle license plate; cover the email address with a solid fill while keeping the status line legible. Save PNG. |
| `video.mp4` | Cover the face and license plate with opaque masks throughout the clip, keep the status line legible, and export MP4 without audio. |

[Technical Rehearsal](Rehearsal.md) documents end-to-end automated verification of the timer, editor, and export pipeline on a single workstation.
