# Cross-domain patrol benchmarks

Use Python 3.11+, requirements-copilot.txt and Playwright Chromium.
See [Copilot setup](../docs/copilot.md) for the native runtime and token.
The scripted check and OpenAI runs only need requirements.txt and Chromium.
Choose shopping, banking, travel, appointments or insurance. Each dispatch
runs a healthy and defective variant using the same prompt.

## Operator campaign

See [protocol and metric definitions](../docs/adr-003-cross-domain.md).
Running the following live example consumes provider credits. Use one worker
for a smaller host. Choose the signed-in CLI or supply an authorised token.

    $env:QP_COPILOT_AUTH = "cli"
    .\.venv\Scripts\python.exe evaluate.py copilot --domain all --pairs 5 --workers 3

For an offline fixture check use python evaluate.py replay --domain all.
A live campaign writes its plan and results to evidence/batch-*. Substitute the
printed folder name in these commands. Resume only an interrupted campaign.
The optional --install-for switch publishes aggregate numbers to one local
pilot tenant. Omit it to generate only the specified report.

    python evaluate.py copilot --resume evidence/batch-ID
    python campaign_report.py evidence/batch-ID --output results.json --install-for local

The CLI and dashboard have separate histories. Refresh the dashboard after
installing a report. The summary lives under QP_DATA_DIR/reports/TENANT and
is independent of the managed job retention policy and backup.


First use [the launcher](../README.md) to provision an identity. From the repository root in the PowerShell window holding QP_COPILOT_TOKEN run

```powershell
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8017
```

Open http://127.0.0.1:8017 and choose **Run benchmark**. Compare both needs
OPENAI_API_KEY and either QP_COPILOT_TOKEN or QP_COPILOT_AUTH=cli in the server environment. No external site
or QP_ALLOWED_ORIGIN is needed. Live calls can incur charges. Dashboard jobs persist in SQLite. The UI shows the latest 100 runs.

- Scripted check exercises the browser without credentials. It knows the expected
  prices and basket. Its results are excluded from agent scores.
- Each runtime gets two fresh Chromium contexts in randomized order. Both use
  prompts/benchmark.md with runtime-specific tool or JSON formatting.
  The agents see only rendered observations from https://app.test/ with no
  fixture labels, scoring key or script. Playwright fulfills requests locally.
- QP_COPILOT_MODEL defaults to auto. QP_MODEL defaults to gpt-4.1-mini.
  Common limits are 12 actions, 40 tool calls including finish, 300 seconds of agent execution and a soft 100,000 reported token
  threshold.
  Usage reporting varies by provider. These limits cannot guarantee a billing cap.

Select a row for goals, findings and evidence. Unique hits require the seeded
summary label, expected and actual dollar amounts and a cited observation with
that actual line. Seeds vary by domain.
Duplicate hits are counted separately. Other structured claims count as false
positives. Precision is hits divided by hits plus false positives. Recall is hits
divided by seeded defects. Undefined ratios show a dash. Healthy runs measure
false-positive counts. Free-text claims and incomplete runs require manual review.
Repeat batches before comparing agent quality.

Run python -m pytest -q for offline verification. Browser and SDK tests skip
when the corresponding optional dependencies are missing.

## Repeated experiments

[14 December live results](2026-12-14.md) and [architecture decisions](../docs/adr-001-patrol-engine.md).

Run each command independently. The first two consume Copilot credits.

    $env:QP_COPILOT_AUTH = "cli"
    .\.venv\Scripts\python.exe evaluate.py copilot --pairs 2
    .\.venv\Scripts\python.exe evaluate.py copilot --viewer
    .\.venv\Scripts\python.exe evaluate.py replay

Live runs write numbered JSON under evidence/batch-*. To verify a saved local store
run, use python verify_export.py with its JSON path. This reads the local observation
files, replays observed clicks and edits, and checks state digests without an LLM.
Viewer support requires a recent Playwright distribution with bundled viewer assets.

Estimate USD only with provider-specific per-million rates, for example
QP_OPENAI_INPUT_USD_PER_M, QP_OPENAI_OUTPUT_USD_PER_M and optionally
QP_OPENAI_CACHED_USD_PER_M. Substitute COPILOT for OPENAI only if a matching
rate is available. Estimates assume cached tokens are included in input and
charged at the input rate if a separate cache rate is absent. Missing prices
leave estimated_usd null. These estimates are unsuitable for subscription
billing. SDK usage events are a proxy for reasoning calls.

Scores count structured suspected defects. Friction and inconclusive claims
are separate. Partial journeys can have partial_evidence with recognition
and replay outcomes. Never pool these with completed-journey scores.
