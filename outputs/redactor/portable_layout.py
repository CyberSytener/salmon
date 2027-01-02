"""Shared application inventory and paths for the Windows offline alpha."""

from pathlib import Path

APP_FILES = ("portable_layout.py", "app.js", "diagnose.py", "foundry.py", "hub.py", "index.html", "media.py", "nda_gateway.py", "financial_evidence.py", "norway_open_data.py", "norway_graph.py", "registry_snapshot.py", "registry_index.py", "public_links.py", "gleif_snapshot.py", "security.py", "server.py", "document_modules.py", "phrase_index.py", "indirect.py", "layout_modules.py", "discovery.py", "form_learning.py", "org_memory.py", "registry_sync.py", "evidence.py", "evidence_contract.py", "pdf_verify.py", "salmon_cli.py", "salmon_packs.py", "einvoice.py", "saap_hooks.py", "perf_metrics.py", "resource_dispatch.py", "model_contract.py",
             "setup_runtime.py", "salmon-4b.json", "start.ps1", "requirements.txt", "verify.py", "verify_foundry.py", "verify_gateway.py",
             "verify_dictionary.py", "verify_indirect.py", "verify_photo_names.py", "verify_spatial.py", "verify_variants.py",
             "verify_alpha_workflow.py", "verify_pdf_export.py", "verify_evidence_contract.py", "verify_financial_evidence.py", "verify_saap_and_packs.py",
             "handwriting.py", "locate.onnx", "reading.onnx", "form_fields.py", "lines.onnx", "norwegian.onnx", "word_hints.py",
             "russian_words.json", "verify_reading.py", "verify_gpu_stack.py", "verify_hub.py", "verify_media.py", "verify_norway.py", "verify_security.py")

APP = Path(__file__).resolve().parent
PORTABLE = (APP.name == "app" and (APP.parent / "runtime" / "python").is_dir()) or (APP.parent / "portable.json").is_file()
PILOT = APP.parent / "Pilot" if PORTABLE else APP / "pilot"
