# Single-host pilot operations

## Startup and credentials

Use the [Windows launcher](../README.md) or provision an identity manually before running the API. Example for a fresh workspace with Python dependencies installed:

```powershell
.\.venv\Scripts\python.exe access.py pilot local admin --key-file .questpilot/pilot.key
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8017 --no-proxy-headers --no-access-log
```

The registry contains a SHA-256 digest of each randomly generated high-entropy password. User names must be unique. Keep key files private and transfer them via a password manager. Do not use human-chosen passwords. The API loads the registry at startup. Add a different username for rotation, remove the obsolete registry entry and restart. Browser Basic credentials may remain cached until the browser session is closed.

| Permission | Viewer | Operator | Admin |
|---|---|---|---|
| Read own tenant history, evidence and export | Yes | Yes | Yes |
| Submit and cancel own tenant batches | No | Yes | Yes |
| Read own tenant audit records | No | No | Yes |

Add a viewer with `python access.py reviewer local viewer --key-file .questpilot/reviewer.key`. Account provisioning requires host access. The administrative role never confers cross-tenant API access. The API and worker still share a filesystem and database. Keep hosts restricted to trusted operators. The CLI credential is appropriate only for a local development profile with one trust boundary.

## Docker

Use a Docker engine running Linux containers and the Compose v2 plugin. Native history stays in `.questpilot/data`. Docker history is in the Compose `state` volume mounted at `/var/lib/questpilot` in both processes. The two stores are separate. Keep the volume local to one host. SQLite WAL needs local filesystem locking.

```powershell
docker compose config --quiet
docker compose up --build --wait --wait-timeout 120
.\.venv\Scripts\python.exe smoke.py pilot .questpilot/pilot.key
docker compose ps
docker compose down
```

The smoke test dispatches one offline pair twice using the same idempotency key, checks a single batch ID and validates authenticated screenshots. The default worker has no network. Only the loopback API port is published. On Linux, the mounted digest registry must be readable by container UID 10001. Use a read-only file ACL. Never make the private key public.

For Docker Copilot, place a dedicated authorised token in the private file `.questpilot/copilot.key` using a secret manager. Ensure UID 10001 can read the mounted token. Run `.\pilot.ps1 -Mode DockerCopilot`. The override adds the SDK runtime during build, a writable SDK cache and bridge networking for this worker. It does not mount the Windows CLI profile. Bridge networking is unrestricted outbound and suitable only for these controlled fixtures. Stop this mode with `docker compose -f compose.yaml -f compose.copilot.yaml down`.

## Operation

- GET /health/live checks API availability. GET /health/ready requires a worker heartbeat within 45 seconds. Neither endpoint validates model entitlement.
- The default API embeds one worker. For separate processes use QP_EMBED_WORKER=0, QP_PROVIDERS=copilot on the API and `python -m worker` with credentials in the worker only. Use identical QP_DATA_DIR mounts. The default offline Compose file already separates the processes.
- The signed-in CLI path requires QP_COPILOT_AUTH=cli. The SDK token path accepts QP_COPILOT_TOKEN_FILE or QP_COPILOT_TOKEN. A user token remains a personal dependency. Do not use the CLI fallback for a managed service.
- Non-browser clients must authenticate and send X-QuestPilot set to 1 on writes. Supply an Idempotency-Key of 12–100 alphanumeric, underscore or dash characters for POST /benchmark/replay, POST /benchmark/copilot and POST /patrols. Reuse it only for the same request. Keys are scoped by tenant and actor.
- POST /batches/{id}/cancel stops pending jobs and requests cancellation of the active one. An already accepted model request can still be charged. Interrupted active runs are marked failed after lease expiry. Queued runs remain pending. Review interruption and usage before starting a new batch.
- GET /patrols returns the newest 100 jobs. Use limit and offset for earlier records. GET /audit returns the latest 250 lifecycle and evidence events. GET /evidence/{id}/{number}?replay=true retrieves the independent replay image. A digest mismatch returns 409. Preserve the data and investigate before trusting the report.
- QP_DAILY_RUN_LIMIT defaults to 20 jobs per tenant over 24 hours, including scripted jobs. Engine budgets are enforced separately. Set QP_ALLOWED_ORIGIN to a trusted loopback root URL and QP_TARGET_TENANT to the matching tenant only if an external synthetic fixture is explicitly authorised. Set both in the API and worker. Built-in tests need neither.

## Recovery and retention

Stop submissions, drain or cancel work and stop both processes. Do not use a shared network drive. The following commands use the native layout. For containers use the same commands inside an offline maintenance container with the state volume mounted at its original path and a separate secured backup mount.

```powershell
.\.venv\Scripts\python.exe maintenance.py verify .questpilot/data
.\.venv\Scripts\python.exe maintenance.py clone .questpilot/data --dest .questpilot/snapshot-01
.\.venv\Scripts\python.exe maintenance.py restore .questpilot/snapshot-01 --dest .questpilot/restored-01
.\.venv\Scripts\python.exe maintenance.py expire .questpilot/data --days 30
```

Clone requires a fresh destination. Restore checks the manifest and copies into a new directory without overwriting the current store. Verify the recovered store before switching QP_DATA_DIR. The snapshot includes synthetic evidence and database history. Protect identity records separately. The manifest is unsigned and must be kept under independent access controls. This is a same-platform restore procedure.

Expiry is a dry run unless explicitly invoked with --apply. It removes eligible terminal job records and their managed evidence directories. Audit entries and separately stored backups remain. Legacy CLI output in evidence/ is outside this policy. No automatic deletion is enabled. No application-level encryption or immutable audit sink is configured.
