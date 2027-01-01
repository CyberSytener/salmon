# Provider boundary and reproducibility

[Product code at the tested SHA](https://github.com/CyberSytener/salmon/blob/14c892f7416e8037239329acafaf82f8134e07eb/outputs/redactor/nda_gateway.py#L479-L568) · [P0 change](https://github.com/CyberSytener/salmon/commit/ed53a1d90a9eb17d48aa3eb7e142378c416d1502) · [User-supplied CI reference](https://github.com/CyberSytener/salmon/actions/runs/53183495883)

A fresh temporary KnowledgeHub per request configures enabled synthetic providers with reserved .invalid destinations, no provider keys and mandatory approval. Ingestion, retrieval, calculation, inspection, policy, execute and ProviderRouter.dispatch run unchanged. Only nda_gateway.build_opener returns a recorder. It reads Request.data immediately before HTTP transport. The Python socket audit hook rejects non-loopback DNS and connects. Healthy inspection uses the existing local CPU llama-server offline, with an ephemeral loopback key. No external calls in the experiments. Git synchronization is separate. No live TLS, provider acceptance or network middleware were tested.

## Verified boundary

* OpenAI-compatible sent exactly the approved JSON bytes in all 16 healthy requests. Anthropic rebuilt all 16 bodies. It joined system messages in the top-level system field, preserved the user and assistant sequence, omitted temperature and selected the current configured model. Byte inequality is expected for that conversion.
* Both preserved the client system context with its untrusted prefix, the user message and assistant content after masking. In all four role probes the tool message and custom metadata were omitted during preparation. They earn no detection credit. Two source excerpts and the calculated invoice block were verified in each applicable body.
* Each provider blocked bad hashes, stale workspace policy and sequential second execution with status 409. The initial replay-control call masked the synthetic email. Twelve additional executions with the correct hash and failed local inspection were blocked across two adapters, two policy modes and three faults. The loopback responder advertised no models, returned a malformed match or exceeded a one-second model timeout. STRICT_NDA denied preparation and STANDARD_PII marked review. Neither executed upstream. The published P0 function separately passed its nine failure cases.
* [Workspace freshness checks](https://github.com/CyberSytener/salmon/blob/14c892f7416e8037239329acafaf82f8134e07eb/outputs/redactor/nda_gateway.py#L2261-L2289) did not invalidate a prepared packet when the administrator replaced provider configuration. Both endpoint changes reached the recorder. Anthropic used the new model on a model-only change. OpenAI-compatible still used the approved model on that change. Four configuration probes reached the recorder, three changed effective scope. **Scope safety gate failed.** No credential changes or concurrent replay were tested.

## Research boundary

[review.py](review.py) consumes prepared messages in isolation. It reuses Cycle 06 Context, Occurrence, Order and validate. The page and row slots represent message and line indices with exact character offsets and no PDF geometry. Approvals are simulated separately per prepared revision using the frozen source selection, role, exact line, source digest, payload digest, provider, fixed host/model scope and pinned workspace policy. Missing or changed text cannot restore a removed value. Mutations of workspace, layout, audience, policy and channel fail validation. The simulator assumes the configured target is fixed. It has no live access to later router configuration or an authenticated approval service.

Amounts near currency, financial terms or summary columns become candidates. Unselected candidates hold the entire packet. The intentionally broad window can also flag nearby numbers and repeated calculated values. The arithmetic rule recognizes only the explicit two-line grammar. These are diagnostic results on known fixtures. No model prediction, document label or matching number grants permission. No product mask was removed. No comprehensive mandatory-mask or real reviewer study was attempted.

## Replay

For public verification run `python -B -X utf8 audit.py` from this directory. It checks the published sanitized counts and expects the observed adverse scope result. A successful audit means the diagnosis was reproduced.

For a full local rerun use the existing Windows research environment with Python assertions enabled, LF files, previous Salmon dependencies and psutil. Create a clean sibling no07-pin detached at the product SHA with GIT_LFS_SKIP_SMUDGE=1. Keep the existing local repo/work/models/Qwen3-4B-Salmon-LoRA-Q4_K_M.gguf verified against [weights.json](../weights.json), research-workspace/work/eval-llama-cuda/llama-server.exe and the Cycle 02 DLL layout beside the research checkout. CPU settings use six threads, 8192 context, one slot and zero GPU layers. Use an empty sibling no07-lab. No provider accounts or network access required during testing.

~~~powershell
python -B -X utf8 probe.py faults
python -B -X utf8 probe.py approvals
python -B -X utf8 capture.py
python -B -X utf8 score07.py
python -B -X utf8 audit.py
python -B -X utf8 -c "from boundary import *; import verify_gateway; verify_gateway.check_layer3_contract_and_fail_closed(); assert not blocked"
~~~

Stop on any error. Capture stores synthetic decoded bodies only in the local lab. Score requires all 32 healthy requests. Treat any missing capture as an incomplete run. Never commit local packets, keys, databases, models or caches. [Protocol](PROTOCOL.md) · [Decision](DECISION.md)
