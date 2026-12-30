# Local message audit · MiniLM decision ADAPT

Use MiniLM only as an optional source of additional identifier candidates for review. Keep mandatory policy and approval controls. The model cannot certify a message safe. This is a component experiment at the pinned Cycle 02 base. No Gemini P0 fix was found locally or on the published integration and Gateway refs during this check.

[Request counts](raw/wire.csv) · [By language and surface](raw/wire-summary.csv) · [By category](raw/wire-categories.csv)

| Method | Requests with direct identifier /60 | Any private residue /60 | Whole + partial fields /420 | Exact private amount left /60 | Public fees lost /72 | Deadlines lost /72 | p50 / p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| MiniLM int8 |20|60|73 + 8|59|0|72|9.1 / 10.5|
| Privacy Filter Q4 |50|60|141 + 9|60|1|72|103.6 / 139.1|
| 4B callback |50|58|188 + 0|42|11|1|1198 / 2118|

Of 120 private names, MiniLM left two whole, OPF left 43 whole and three fragments, 4B left 89 whole. MiniLM also left 12 complete account numbers and five detected account fragments. The remaining private amount leaked in part. Both PrivAiTe paths changed all 12 public controls, yet restored every single-message echo. The 4B callback left all controls intact. All 72 Salmon packets required REVIEW. The harness supplied explicit matching approval hashes for the local mock only.

Direct includes names, emails, accounts and ID strings. Any adds confidential amounts and birth dates. Search decoded serialized user content for whole case-folded alphanumerics, then isolated name components, email local part, year, amount integer, or first six or last five identifier digits. This screen can miss other fragments or match unrelated digits. Public amount and deadline checks require literal preservation. Missing sparse event counts mean zero. One document or free-text prompt per source. These tracks are paired, never pooled as independent observations.

MiniLM and OPF ran on CPU with the same PrivAiTe engine and blank English Presidio, including restoration. Peak process working sets were 595 and 989 MiB. The 4B path uses the Cycle 02 format callback and separate loopback GPU server. Its 89 MiB client peak excludes the server. Timings include request handling, with overlapping work during some runs. The two Python engines serialize one message for local echo. Salmon captures the actual mock dispatch body. No claim about nested tool fields, retrieval, streaming or patched transport safety.
