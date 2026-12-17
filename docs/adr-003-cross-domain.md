# ADR 003 · Cross-domain evaluation

17 December 2026 · Local benchmark protocol v1

## Independence

One browser engine, one tool schema, one action budget and one goal prompt
serve all five domains. The agent receives the rendered UI at the same synthetic
URL. Each run gets a fresh browser context. The provider receives no fixture
key, expected values, scripted path, or domain-specific prompt. Only trusted
local templates are eligible for direct interception and deterministic replay.
The framework has no transaction permission.

Each application has one healthy and one defective rendering. The templates,
field definitions and minimum goal milestones live in the evaluation layer.
The templates simulate account reconciliation, rail planning, appointment
previews, insurance estimates and shopping. No real account, medical advice,
payment or reservation is involved. Scripts in replay.py exercise every seeded
path for fixture validation only. Regression tests compare first observations
for equality and reproduce all five paths. This is a small synthetic suite,
not general validation of arbitrary third-party sites.

## Execution and reproducibility

For each repetition, the CLI shuffles a block containing a healthy and defective
attempt per selected domain. The manifest is saved locally before model calls.
Each process marks an attempt as started using exclusive creation. Resume skips
started attempts, including interrupted ones. Investigate gaps manually. No
automatic paid retries. Provider-side counts or charges can differ from events.
The manifest hashes the agent, fixture, prompt, evaluation, policy and adapter
sources. Save the revision and raw directory for reproduction. Changing provider
configuration or external model availability can change results even when the
source fingerprint matches.

The research CLI runs outside the API queue, role checks and daily quota. It
requires explicit host access and spend authorisation. Never expose this command
as an unbounded endpoint. The dashboard offers one quota-controlled pair per
selected domain. Only a host operator can install the campaign summary, scoped
to the specified tenant. Raw experiment output and manifests stay outside Git.

## Metrics

- Achievement requires an achieved outcome, a verified action and a cited
  domain milestone. Each milestone is a minimum state, not proof of the entire
  self-selected goal.
- Strict discovery divides credited seed occurrences by every seeded opportunity.
  Recognition divides the same hits by actual exposures in saved observations.
  Repeated occurrences across trials are counted separately. Failed or partial
  runs cannot contribute primary hits. Their evidence is reported separately.
- A strict hit requires the displayed result field and expected and observed
  values, with case and limited unit normalisation, plus the actual line in
  the cited result. Confirmation additionally requires replay, screenshots,
  basis and impact. Unmatched claims can include naming mismatches. Healthy
  false-positive fraction counts completed healthy runs with any unmatched
  defect claim divided by completed healthy runs. The sample is small.
- Post-hoc quote audit is secondary. It accepts alternative field names only
  when the expected and observed values match, the source and exact displayed
  result line are quoted from cited snapshots, the finding describes impact
  and the result was reproduced with screenshot digests. It can exclude strict
  matches with incomplete quotes. It never overwrites original scores.
- Documentation fraction measures the presence of a basis, observed quote,
  impact and reproduced screenshot pair. It does not establish semantic
  correctness. Input and output totals are added once. Cached reads are
  separate. Absent usage stays unknown.
- The report rejects partial manifests, duplicate IDs, unbalanced pairs,
  scripted providers, mismatched scoring revisions and invalid screenshot
  hashes. Raw results are required for reanalysis.

## Operational limits

All fixtures are local, English, deterministic and small. The delayed-state
wait uses explicit ARIA busy semantics and a bounded timeout. Dialog scoping
works for visible modal dialogs. Checkbox and radio controls use the existing
click operation. Non-native widgets, multi-step navigation and longer workflows
need additional holdout testing. Do not tune the current results against the
same campaign and then claim an improvement.
