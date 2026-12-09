# QuestPilot
Autonomous digital quality patrol — development preview.

Run locally with Python 3.11+: pip install -r requirements.txt; playwright install chromium; set OPENAI_API_KEY and QP_ALLOWED_ORIGIN (an authorised sandbox origin); uvicorn app:app --host 127.0.0.1. Open http://127.0.0.1:8000. Run pytest for offline checks. Docker build -t questpilot . then docker run --env-file .env -p 127.0.0.1:8000:8000 questpilot.

Single-user local prototype only. Read-only browser navigation, no form submissions, no production use. Network isolation requires an external deny-by-default egress proxy before any untrusted site is visited. No authentication or tenant isolation yet. Model output is an observation, not a confirmed defect. Independent reproduction, durable jobs, scheduling and enterprise deployment remain pending.
