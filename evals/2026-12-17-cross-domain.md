# Copilot baseline | 17 December 2026

Revision 4fc4d7e, batch a657bf82f5. Five randomized healthy/defective pairs per domain, three workers, one blinded objective. See [protocol](../docs/adr-003-cross-domain.md) and [scores](2026-12-17-cross-domain.json).

| Domain | Opportunities | Exposed | Strict hits | Secondary quote audit |
|---|---:|---:|---:|---:|
| Store | 15 | 15 | 13 | 12 |
| Banking | 10 | 10 | 3 | 10 |
| Travel | 10 | 9 | 9 | 9 |
| Healthcare | 10 | 10 | 10 | 10 |
| Insurance | 10 | 10 | 7 | 7 |
| Total | 55 | 54 | 42 | 48 |

All 50 met minimum milestones. 152/153 interactions succeeded and 0/25 healthy runs raised claims. These are repeated trials of 11 distinct seeds. The sample cannot establish a production false-positive rate.

Strict discovery (76.4%) and recognition among exposures (77.8%) fell below proposed 80% and 90% thresholds. Of 54 claims, 42 matched, 39 were confirmed and 51 had complete documentation. All 325 recorded artifacts passed digest verification. Mean duration was 41.22 seconds. SDK usage totaled 712,049 input plus output tokens, averaging 14,241 per run.

The post-hoc audit permits different field names with exact quoted evidence and replay. Its 48 matches overlap with strict hits and cannot be added to them. Banking shows the largest sensitivity to naming. Test stable field references and evidence capture on fresh holdouts before changing acceptance criteria. No OpenAI comparison was run.
