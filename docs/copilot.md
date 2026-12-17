# Copilot SDK experiment
Stacked on feat/autonomous-patrol. Native SDK loop, not nested in the direct API loop.
Install requirements-copilot.txt in a dedicated Python environment and run
`python -m copilot download-runtime --in-process`. Tested with microsoft-copilot-sdk
2.0.12 and runtime 1.0.125. The adapter creates a temporary storage directory
for each empty-mode client and removes it after shutdown.

Provision the pilot identity using [the launcher](../README.md).
Use a personal fine-grained GitHub token with Copilot Requests permission.
Start the server from the same PowerShell session that holds the token.
Replace the example origin with your running synthetic fixture.

```powershell
$token = Read-Host "Copilot token" -AsSecureString
$env:QP_COPILOT_TOKEN = [System.Net.NetworkCredential]::new("", $token).Password
$env:QP_PROVIDER = "copilot"
$env:QP_TARGET_TENANT = "local"
$env:QP_ALLOWED_ORIGIN = "http://127.0.0.1:8080"
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8017
```

Open http://127.0.0.1:8017 to use the dashboard. QP_COPILOT_MODEL defaults
to auto. A standalone inference with auto succeeded even when list_models()
returned an empty list. Live validation on 14 December 2026 used the local CLI session with auto.
See [the benchmark report](../evals/2026-12-14.md).

For local experiments only, set `$env:QP_COPILOT_AUTH = "cli"` to explicitly use
the signed-in SDK coding-agent mode instead. This may persist SDK session data
in the user profile. The per-run working directory is temporary. Repository
discovery, memory, skills, extensions and non-patrol tools are disabled.
The CLI option is a development credential path, unsuitable for tenant isolation.
Remove the environment variable to return to the empty-mode token path.

No OpenAI key needed in this mode. Existing OpenAI mode remains default.
Empty mode, custom tool allowlist, deny permission handler and pre-tool hook are defense in depth, not a sandbox. Only trusted synthetic fixtures; external patrol data-qp-safe controls and same-origin GET restrictions remain. Tool count and timeout are not hard billing caps. Token totals use SDK usage events and may omit cached tokens.
