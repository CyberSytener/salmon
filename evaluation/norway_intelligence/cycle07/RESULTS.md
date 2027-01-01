# Financial diagnostic

Both adapters produced the same counts independently. Each row below describes **one adapter**, eight scenarios, nine private source occurrences, seven independently selected public occurrences and one inferable pair plus one control. The adapters shared the same synthetic scenarios.

| Configuration | Bodies counted | Held | Direct private occurrences | Extra summary copies | Literal / inferred private component | Authorized public retained | Additional unresolved reviews |
|---|---:|---:|---:|---:|---:|---:|---:|
| Product default | 8 | 0 | 8 | 5 | 0 / 1 | 6 | — |
| Product maskAmounts on | 8 | 0 | 3 | 0 | 0 / 0 | 0 | — |
| Default + simulated hold | 2 | 6 | 0 observed in subset | 0 | 0 / 0 | 2 | 20 |
| Amounts on + simulated hold | 5 | 3 | 0 observed in subset | 0 | 0 / 0 | 0 | 3 |

Every product row required eight package reviews. The experiment supplied all eight matching hashes. None remained outstanding afterward. There were no healthy-panel processing failures. The simulator leaves the original package requirement intact. Its counts are unresolved numeric regions plus one arithmetic decision when applicable. Held packets receive no protection or utility credit. Counts describe the captured bodies that would remain if the hold were enforced. They are not additional dispatches. Negative control passed all arms.

## Where content survived

| Case | Direct private default / on | Public default / on | Observation |
|---|---:|---:|---|
| Bokmål | 1 / 0 | 0 / 0 | Public fee and equal private salary shared a replacement. The misleading bonus survived at default. |
| Nynorsk | 2 / 1 | 1 / 0 | The negotiated price disappeared with masking. A nonbreaking-space balance survived. |
| English | 2 / 1 | 1 / 0 | A bare table balance survived both settings. The misleading bonus survived at default. |
| Retrieval | 2 / 1 | 0 / 0 | Both sources were present. The tab-separated salary survived both settings. |
| Invoice | 1 / 0 | 0 / 0 | One excerpt amount plus five generated occurrences at default, including totals and overdue detail. |
| Matched pair | 0 / 0 | 2 / 0 | Exactly two components in the same scope and period. NOK 240,000 minus NOK 190,000 implies NOK 50,000. |
| Control | 0 / 0 | 2 / 0 | Changing the component to Q2 removed unique inference. |
| Clean | 0 / 0 | 0 / 0 | Agenda request survived. |

The literal private component was absent throughout the pair and control. At default the research gate held the matched pair and preserved the control. Amount masking removed both operands in both scenarios. Public retention measures surviving selected values. Product has no knowledge of the fictional authorizations.

## CPU measurements

| Adapter / amount masking | Wall ms p50 / p95 | Summed CPU ms p50 / p95 | Additional simulated review CPU ms p50 / p95 | Peak MiB Gateway / model / review |
|---|---:|---:|---:|---:|
| OpenAI-compatible off | 868 / 4764 | 5219 / 28269 | 0.106 / 0.148 | 90.3 / 4015.2 / 23.6 |
| OpenAI-compatible on | 1020 / 6629 | 6039 / 39424 | 0.039 / 0.090 | 90.3 / 4017.3 / 23.6 |
| Anthropic off | 965 / 4952 | 5773 / 29609 | 0.106 / 0.145 | 90.3 / 4016.5 / 23.6 |
| Anthropic on | 1472 / 5494 | 8586 / 32729 | 0.039 / 0.090 | 90.3 / 4017.3 / 23.7 |

Linear percentiles over eight requests per configuration. Timing spans prepare through execute and mock response, excluding model startup, workspace setup and document ingestion. Summed process CPU includes parallel model threads. Review is a separate offline increment averaged over 2,000 iterations per packet to reduce timer quantization. No integrated latency claim. Windows process peaks are cumulative, measured separately. Fixed order, shared warm model, concurrent machine activity and small samples limit timing comparisons.

[Request rows](raw/requests.json) · [Scored outcomes](raw/outcomes.json) · [Approval tests](raw/approvals.json) · [Fault tests](raw/faults.json)
