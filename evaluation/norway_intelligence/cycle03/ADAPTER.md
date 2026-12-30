# Proposal only · optional model findings

Follow the existing [Detector contract](https://github.com/CyberSytener/salmon/blob/322be4a70244acd9e1036df7b788641b29064188/docs/architecture/DETECTOR_CONTRACT.md) and [Evidence adapters](https://github.com/CyberSytener/salmon/blob/322be4a70244acd9e1036df7b788641b29064188/outputs/redactor/evidence_contract.py). No new registry, hook or default selection. This branch contains evaluation scripts only.

1. A local CPU worker receives just the existing source string or page lines with word offsets. Preserve original Unicode and retain a reversible offset map for any normalization. Validate half-open code point spans against the original text, reject reversed or truncated bounds and split at page and line boundaries. Map covered words to normalized page rectangles through the existing PDF coordinates. Never fabricate geometry for prompts.
2. Use adapt_model_finding for document suggestions. Rizzo FULLNAME maps to name, EMAIL and TELEPHONENUM to contact, IBAN to financial, ID_DOC to identifier. STREET and BUILDINGNUM are address hints. Route DATE, AMOUNT, ambiguous organization or ID types and conflicting evidence to REVIEW_REQUIRED until policy establishes private context. The experimental all-span benchmark measures the cost of masking them indiscriminately. No automatic public exemption.
3. Use adapt_gateway_span with mandatory explicitly false and review_only true for MiniLM suggestions. PERSON maps to name, EMAIL_ADDRESS and PHONE_NUMBER to contact, GOV_ID to identifier, financial to financial. Ambiguous CONTACT, DATE_TIME and unknown labels require review. Keep existing deterministic findings and pack decisions, especially mandatory masks. Route public versus confidential numbers through policy and human review. No model inference may authorize dispatch.
4. Supply detector_id, detector_version, source_id, document_id, workspace_id, page, text_span, bounding_box, processing_cost_ms and provenance including revision, weight SHA, tokenizer and runtime. Use pdf_text_layer, the actual shared ocr:tesseract language group, or gateway_text. Keep uncalibrated confidence separate. Never treat a second model reading the same text as independent OCR. Never log source content, filenames or alias maps.
5. Enforce existing budget and cancellation controls, bounded CPU threads, batch size, token window and per-job memory. Verify hashes before loading read-only assets. Disable downloads, remote code, telemetry and outbound connectivity. Timeout, corrupt weights, unsupported characters, missing geometry, overlong input or provider failure produce PROCESSING_FAILURE with review or local-only disposition. Preserve mandatory evidence. Require fresh approval of exact serialized bytes after edits. A missing candidate cannot clear a review. Retain submitted-mask verification and independent coverage tests.

## CPU inventory

Full SHA-256, tokenizer and dependency file sizes are in [Cycle 02 versions](../cycle02/versions.json) and [Salmon pins](../weights.json). Sizes below are decimal MB of tracked local artifacts, excluding the runtime. No right to redistribute is inferred from a model card.

| Component | Revision | MB | License and packaging checks |
|---|---|---:|---|
| [Rizzo](https://huggingface.co/rizzoaiacademy/rizzo-pii-0.3B/tree/8cc0815c52357cb9ff58cb08f139115a9d2e43c5) | 8cc0815c52357cb9ff58cb08f139115a9d2e43c5 |1265.2| MIT card and source at 2f3fc39d7cf24b7c704265813e8d733626363fc9. Preserve copyright and permission. Exclude released AGPL desktop binaries. Check PDF dependencies separately |
| [MiniLM int8](https://huggingface.co/crp4222/privaite-pii-minilm/tree/e5f6a01d465c9a2489a74a95ff1151359b759213) | e5f6a01d465c9a2489a74a95ff1151359b759213 |135.2| BSD-3-Clause card and PrivAiTe 105dac77f0a07758de878851758c1f8659eb85ac. Retain notices, disclaimer and non-endorsement terms |
| Privacy Filter Q4 | 7ffa9a043d54d1be65afb281eddf0ffbe629385b |945.2| Apache-2.0 |
| GLiNER multi PII | 1fcf13e85f4eef5394e1fcd406cf2ca9ea82351d |1155.9| Apache-2.0. Check auxiliary mDeBERTa tokenizer terms |
| Existing N6 base plus adapter | f47f71177f32 and db5c501ab96f SHA prefixes |1507.9| Existing local permissions only |
| Existing Salmon 4B Q4_K_M | weights.json key 4B |2497.3| Local GPU comparison only |

Keep license copies, attribution, applicable NOTICE and modification records for Apache dependencies. Audit transitive terms, training provenance, tokenizer and runtime before distribution. Stage each candidate separately with pinned CPU ONNX Runtime 1.32.0 and tokenizer, no CUDA or training stack. Budget for the actual unpacked bundle and concurrent working sets. MiniLM measurements include Presidio and PrivAiTe, so a stripped standalone package needs its own parity evaluation.
