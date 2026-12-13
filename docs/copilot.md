# Copilot SDK experiment
Stacked on feat/autonomous-patrol. Native SDK loop, not nested in the direct API loop.
Install requirements-copilot.txt in a separate Python environment. The experimental adapter targets the v2 grouped API documented at https://github.com/microsoft/copilot-sdk/blob/main/python/README.md. Package availability and runtime compatibility must be verified before use.
Authenticate with a personal authorised Copilot account using the SDK's supported local authentication. Set QP_PROVIDER=copilot and optionally QP_COPILOT_MODEL. Set QP_ALLOWED_ORIGIN to a trusted local fixture. Start uvicorn app:app --host 127.0.0.1 --port 8000.
No OpenAI key needed in this mode. Existing OpenAI mode remains default.
Empty mode, custom tool allowlist, deny permission handler and pre-tool hook are defense in depth, not a sandbox. Only trusted synthetic fixtures; existing data-qp-safe controls and same-origin GET restrictions remain. Tool count and timeout are not hard billing caps. Usage events are raw diagnostics, not normalized billing. No live SDK execution or compatibility test yet.
