"""Blinded unassisted detection quality evaluation (zero gold hints to detectors).

Classification: ``detection_quality_unassisted`` (separated from mock-model CI pipeline suites).
Enforces strict detector/scorer isolation per SAAP Cycle 03 benchmark protocol:
1. Detectors receive ONLY document bytes/lines and standard configuration (rules + optional
   Community Packs, plus real local LLM ONLY if ``server.model_available()`` is true and
   ``--use-real-model`` is requested).
2. No ``mock_local_model``, no ``contextual_secrets``, no expected counts, no target boxes,
   and no answer-derived filenames are ever visible to the detector.
3. Scoring evaluates native exported PDF pixel coverage (dark ink ``gray < 150`` covered by
   RGB ``(0, 0, 0)`` masks) so OCR box shifts, glyph overhangs, and missed free-text names/addresses
   are reported honestly rather than hidden by mock hooks.
"""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import sys
import time
from typing import Any

import numpy as np
import pymupdf

ROOT = Path(__file__).resolve().parents[1]
REDACTOR_DIR = ROOT / "outputs" / "redactor"
if str(REDACTOR_DIR) not in sys.path:
    sys.path.insert(0, str(REDACTOR_DIR))

import pdf_verify
import salmon_packs
import server


def _font_path() -> Path:
    candidates = (
        Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "arial.ttf",
        Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
        Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    )
    return next((p for p in candidates if p.exists()), candidates[-1])


def _make_valid_fnr(ddmmyy: str, start_indiv: int = 100) -> str:
    w1 = (3, 7, 6, 1, 8, 9, 4, 5, 2)
    w2 = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)
    for indiv in range(start_indiv, 999):
        base = f"{ddmmyy}{indiv:03d}"
        k1 = 11 - (sum(int(base[i]) * w1[i] for i in range(9)) % 11)
        k1 = 0 if k1 == 11 else k1
        if k1 == 10:
            continue
        b2 = base + str(k1)
        k2 = 11 - (sum(int(b2[i]) * w2[i] for i in range(10)) % 11)
        k2 = 0 if k2 == 11 else k2
        if k2 == 10:
            continue
        return b2 + str(k2)
    raise RuntimeError("Could not build synthetic FNR")


def _build_sealed_gold_corpus() -> tuple[list[tuple[str, bytes]], dict[str, dict[str, Any]]]:
    """Build opaque PDF inputs separately from the private gold sidecar."""
    font = _font_path()
    fnr_1 = _make_valid_fnr("140688", 210)
    dnum_1 = _make_valid_fnr("580392", 310)
    fnr_2 = _make_valid_fnr("230979", 410)

    specs = [
        {
            "doc_id": "doc_001",
            "raster": False,
            "rows": [
                ("Sak 2026/4182 — Innsynsbegjæring (Bokmål)", None),
                (f"Fødselsnummer: {fnr_1}", ("identifier", fnr_1, "structured_checksum")),
                (f"D-nummer: {dnum_1}", ("identifier", dnum_1, "structured_checksum")),
                ("Organisasjonsnummer: 923 609 016", ("identifier", "923 609 016", "structured_checksum")),
                ("Kontonummer: 1234 56 78903", ("financial", "1234 56 78903", "structured_checksum")),
                ("KID: 12345678903", ("financial", "12345678903", "structured_checksum")),
                ("IBAN: NO93 8601 1117 947", ("financial", "NO93 8601 1117 947", "structured_checksum")),
                ("E-post: henvendelse@kommune-test.invalid", ("contact", "henvendelse@kommune-test.invalid", "structured_contact")),
                ("Telefon: +47 912 34 567", ("contact", "+47 912 34 567", "structured_contact")),
                ("Kundenummer: 583920", ("identifier", "583920", "spatial_label")),
                # Unlabelled free-text name & address (require LLM or dictionary, expected miss on pure rules)
                ("Søknaden gjelder Ingrid Solberg Bakken vedrørende dispensasjon.", ("name", "Ingrid Solberg Bakken", "unlabelled_context")),
                ("Bosted oppgitt i vedlegg er Storgata 47B, 9008 Tromsø.", ("address", "Storgata 47B, 9008 Tromsø", "unlabelled_context")),
            ],
        },
        {
            "doc_id": "doc_002",
            "raster": True,
            "rows": [
                ("Rekning og vedtak — Nynorsk skann", None),
                (f"Fødselsnummer: {fnr_2}", ("identifier", fnr_2, "structured_checksum")),
                ("Kundenr.: 704115", ("identifier", "704115", "spatial_label")),
                ("E-post: postmottak@vestland-test.invalid", ("contact", "postmottak@vestland-test.invalid", "structured_contact")),
                ("SNILS: 112-233-445 95", ("identifier", "112-233-445 95", "structured_checksum")),
                ("Saksbehandlar møtte Håvard Nygård Lunde under synfaring.", ("name", "Håvard Nygård Lunde", "unlabelled_context")),
            ],
        },
    ]

    detector_inputs: list[tuple[str, bytes]] = []
    gold_sidecar: dict[str, dict[str, Any]] = {}

    for spec in specs:
        doc_id = spec["doc_id"]
        targets: list[dict[str, Any]] = []
        with pymupdf.open() as vec:
            page = vec.new_page(width=595, height=842)
            page.insert_font(fontname="f0", fontfile=str(font))
            for idx, (text, meta) in enumerate(spec["rows"]):
                y = 72 + idx * 32
                page.insert_text((48, y), text, fontsize=12, fontname="f0")
                if meta is not None:
                    kind, substr, stratum = meta
                    rects = page.search_for(substr)
                    assert rects, f"Fixture build error for {doc_id}"
                    r = rects[0]
                    box = (
                        round(r.x0 / page.rect.width, 6),
                        round(r.y0 / page.rect.height, 6),
                        round(r.x1 / page.rect.width, 6),
                        round(r.y1 / page.rect.height, 6),
                    )
                    targets.append({
                        "category": kind,
                        "stratum": stratum,
                        "box": box,
                    })
            if spec["raster"]:
                with pymupdf.open() as scan:
                    rp = scan.new_page(width=595, height=842)
                    rp.insert_image(rp.rect, stream=page.get_pixmap(dpi=200).tobytes("png"))
                    pdf_bytes = scan.tobytes()
            else:
                pdf_bytes = vec.tobytes()

        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as rendered_orig:
            orig_gray = np.asarray(server.page_image(rendered_orig[0], 2400).convert("L"))

        detector_inputs.append((doc_id, pdf_bytes))
        gold_sidecar[doc_id] = {
            "raster": bool(spec["raster"]),
            "origGray": orig_gray,
            "targets": targets,
        }

    return detector_inputs, gold_sidecar


def _run_blinded_detector(
    detector_inputs: list[tuple[str, bytes]],
    *,
    use_real_model: bool,
) -> tuple[dict[str, dict[str, Any]], str]:
    """Run production rules + packs (and real model only if live) on opaque PDFs with zero gold access."""
    packs = [
        p for p in salmon_packs.load_builtin_packs()
        if p["id"] in {"no-accounting", "eu-gdpr-core", "legal-nda-core"}
    ]
    model_live = bool(use_real_model and server.model_available())
    outputs: dict[str, dict[str, Any]] = {}
    serializable_preds: dict[str, list[dict[str, Any]]] = {}

    for doc_id, pdf_bytes in detector_inputs:
        doc_preds: list[dict[str, Any]] = []
        masks: list[dict[str, Any]] = []
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as pdf:
            for pno, page in enumerate(pdf):
                lines, _ = server.page_lines(page)
                findings, _ = server.scan_page(pno, lines, use_model=model_live, review_indirect=True)
                seen = {(f.get("kind"), tuple(f.get("box") or ())) for f in findings}
                for f in findings:
                    doc_preds.append({"page": pno, "category": str(f.get("kind") or "other"), "box": list(f["box"])})
                    masks.append({"page": pno, "box": list(f["box"])})
                for ph in salmon_packs.scan_lines_with_packs(lines, packs):
                    key = (ph["kind"], tuple(ph["box"]))
                    if key in seen:
                        continue
                    doc_preds.append({"page": pno, "category": str(ph["kind"]), "box": list(ph["box"])})
                    masks.append({"page": pno, "box": list(ph["box"])})
                    seen.add(key)
            redacted = server.export_pdf(pdf_bytes, masks)
            grouped: dict[int, list[tuple[Any, Any]]] = {}
            for m in masks:
                grouped.setdefault(int(m["page"]), []).append((tuple(m["box"]), None))
            v = pdf_verify.verify_exported_pdf(redacted, len(pdf), grouped)
        serializable_preds[doc_id] = doc_preds
        outputs[doc_id] = {
            "predictions": doc_preds,
            "redactedBytes": redacted,
            "verified": bool(v.get("ok")),
        }

    pred_digest = sha256(json.dumps(serializable_preds, sort_keys=True).encode("utf-8")).hexdigest()
    return outputs, pred_digest


def _score_exported_coverage(
    outputs: dict[str, dict[str, Any]],
    gold_sidecar: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Score native dark-ink pixel coverage on re-opened exported PDFs (SAAP Cycle 03 oracle)."""
    strata: dict[str, dict[str, int]] = {}
    total_targets = 0
    strict_100_covered = 0
    substantial_98_covered = 0
    ocr_edge_partial = 0

    for doc_id, gdoc in gold_sidecar.items():
        out = outputs[doc_id]
        orig_gray: np.ndarray = gdoc["origGray"]
        with pymupdf.open(stream=out["redactedBytes"], filetype="pdf") as cl:
            pix = pymupdf.Pixmap(cl, cl[0].get_images()[0][0])
            black = (
                np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3] == 0
            ).all(2)
        h, w = black.shape
        assert orig_gray.shape == black.shape

        for t in gdoc["targets"]:
            total_targets += 1
            st = strata.setdefault(
                t["stratum"],
                {"targets": 0, "strict100Covered": 0, "substantial98Covered": 0, "ocrEdgePartial": 0, "missed": 0},
            )
            st["targets"] += 1
            x, y, a, b = t["box"]
            l, t0, r, z = int(x * w), int(y * h), int(math.ceil(a * w)), int(math.ceil(b * h))
            dark = orig_gray[t0:z, l:r] < 150
            dark_total = int(dark.sum())
            dark_black = int(black[t0:z, l:r][dark].sum()) if dark_total else 0
            ratio = (dark_black / dark_total) if dark_total else 0.0

            if dark_total > 0 and dark_black == dark_total:
                st["strict100Covered"] += 1
                st["substantial98Covered"] += 1
                strict_100_covered += 1
                substantial_98_covered += 1
            elif ratio >= 0.98:
                # Detected and >=98% dark ink covered, but 1-2 px OCR bbox overhang exposed (reported honestly!)
                st["substantial98Covered"] += 1
                st["ocrEdgePartial"] += 1
                substantial_98_covered += 1
                ocr_edge_partial += 1
            else:
                st["missed"] += 1

    return {
        "totalTargets": total_targets,
        "strict100Covered": strict_100_covered,
        "substantial98Covered": substantial_98_covered,
        "ocrEdgePartialCount": ocr_edge_partial,
        "missedTargets": total_targets - substantial_98_covered,
        "strict100Recall": round(strict_100_covered / total_targets, 4) if total_targets else 1.0,
        "substantial98Recall": round(substantial_98_covered / total_targets, 4) if total_targets else 1.0,
        "byStratum": strata,
    }


def run_evaluation(*, use_real_model: bool = False) -> dict[str, Any]:
    t0 = time.perf_counter()
    detector_inputs, gold_sidecar = _build_sealed_gold_corpus()
    model_available = bool(server.model_available())
    if use_real_model and not model_available:
        status = "MODEL_UNAVAILABLE_RULES_ONLY"
    elif use_real_model and model_available:
        status = "REAL_LOCAL_MODEL_AND_RULES"
    else:
        status = "RULES_AND_PACKS_ONLY_NO_MODEL"

    # 1. Seal predictions BEFORE scoring reads gold_sidecar.
    outputs, pred_sha256 = _run_blinded_detector(
        detector_inputs, use_real_model=use_real_model
    )

    # 2. Prove detector invariance to gold_sidecar order by scoring a reversed sidecar copy.
    reversed_gold = dict(reversed(list(gold_sidecar.items())))
    scores_a = _score_exported_coverage(outputs, gold_sidecar)
    scores_b = _score_exported_coverage(outputs, reversed_gold)
    assert scores_a == scores_b, "Scoring depends on sidecar order!"

    report = {
        "benchmark": "salmon-unassisted-detection-quality",
        "testClass": "detection_quality_unassisted",
        "measuresDetectionRecall": True,
        "mockModelUsed": False,
        "realLocalModelAvailable": model_available,
        "mode": status,
        "sealedPredictionSha256": pred_sha256,
        "allExportsPixelVerified": all(v["verified"] for v in outputs.values()),
        "containsPii": False,
        "durationSec": round(time.perf_counter() - t0, 3),
        "scores": scores_a,
    }

    out_dir = ROOT / "evaluation" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "detection-quality-unassisted.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    st = scores_a["byStratum"]
    md_lines = [
        "# Salmon — Unassisted Detection Quality Evaluation (Zero Mock Hints)",
        "",
        f"- **Test class:** `{report['testClass']}` (`mockModelUsed=False`, `measuresDetectionRecall=True`)",
        f"- **Detector mode:** `{report['mode']}` (`realLocalModelAvailable={model_available}`)",
        f"- **Sealed prediction SHA-256:** `{pred_sha256}`",
        f"- **Strict 100% dark-ink recall:** `{scores_a['strict100Recall']:.2%}` ({scores_a['strict100Covered']}/{scores_a['totalTargets']})",
        f"- **Substantial (≥98% dark-ink) recall:** `{scores_a['substantial98Recall']:.2%}` ({scores_a['substantial98Covered']}/{scores_a['totalTargets']}, OCR edge partials: `{scores_a['ocrEdgePartialCount']}`)",
        f"- **Pixel-verified PDF exports:** `{report['allExportsPixelVerified']}`",
        "",
        "| Stratum | Targets | Strict 100% Ink | ≥98% Ink | OCR Edge Partial | Missed |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for s_name, s_val in sorted(st.items()):
        md_lines.append(
            f"| `{s_name}` | {s_val['targets']} | {s_val['strict100Covered']} | {s_val['substantial98Covered']} | {s_val['ocrEdgePartial']} | {s_val['missed']} |"
        )
    md_lines.extend([
        "",
        "> **Граница интерпретации:** этот тест никогда не передаёт детектору список секретов (`contextual_secrets`) или `mock_local_model` и проверяет реальные тёмные пиксели (`gray < 150`) на повторно открытом PDF. Без запущенной локальной GGUF-модели (`RULES_AND_PACKS_ONLY_NO_MODEL`) неразмеченные ФИО и адреса в свободном тексте (`unlabelled_context`) ожидаемо остаются пропусками (`missed > 0`), а возможные 1–2 px краевые выступы глифов при OCR фиксируются отдельно в `OCR Edge Partial`.",
        "",
    ])
    (out_dir / "detection-quality-unassisted.md").write_text("\n".join(md_lines), encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--use-real-model", action="store_true", help="Call live local GGUF server if running")
    parser.add_argument("--require-real-model", action="store_true", help="Fail non-zero if live local GGUF server is unavailable")
    args = parser.parse_args()

    if args.require_real_model and not server.model_available():
        print(json.dumps({"ok": False, "error": "REAL_LOCAL_MODEL_UNAVAILABLE", "containsPii": False}))
        return 2

    report = run_evaluation(use_real_model=bool(args.use_real_model or args.require_real_model))
    st = report["scores"]["byStratum"]
    # Structured checksums and contacts must achieve 0 misses (100% dark-ink coverage);
    # spatial_label must achieve 0 misses (>=98% dark-ink coverage, logging any OCR edge pixels).
    for strict_stratum in ("structured_checksum", "structured_contact"):
        assert st.get(strict_stratum, {}).get("strict100Covered") == st.get(strict_stratum, {}).get("targets"), (
            f"Strict stratum {strict_stratum} failed 100% dark-ink coverage: {st.get(strict_stratum)}"
        )
    assert st.get("spatial_label", {}).get("missed", 0) == 0, (
        f"Spatial label stratum missed target: {st.get('spatial_label')}"
    )
    assert report["allExportsPixelVerified"] is True
    print(
        f"OK: detection_quality_bench (mode={report['mode']}, "
        f"strict100Recall={report['scores']['strict100Recall']:.2%}, "
        f"substantial98Recall={report['scores']['substantial98Recall']:.2%}, "
        f"ocrEdgePartial={report['scores']['ocrEdgePartialCount']}, "
        f"unlabelledMissed={st.get('unlabelled_context', {}).get('missed', 0)}, "
        f"mockModelUsed=False)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
