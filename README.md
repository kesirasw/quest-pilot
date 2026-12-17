# QuestPilot

Autonomous quality patrols for controlled synthetic applications. This branch is a local pilot. The managed deployment gates remain open.

[Latest live evaluation](evals/2026-12-17.md) · [Original baseline](evals/2026-12-14.md) · [Operations](docs/pilot.md) · [Managed hosting plan](docs/adr-002-pilot.md)

## Windows quick start

From the project directory, use the existing virtual environment. On a new machine, first run the following commands with Python 3.11+.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-copilot.txt
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe -m copilot download-runtime --in-process
```

Start one mode at a time.

| Mode | Command | Provider |
| --- | --- | --- |
| Native pilot | `.\pilot.ps1 -UseCli` | Signed-in Copilot CLI and scripted replay |
| Docker pilot | `.\pilot.ps1 -Mode Docker` | Scripted replay with worker networking disabled |
| Docker with Copilot | `.\pilot.ps1 -Mode DockerCopilot` | Explicit token file, outbound access and provider credits |

Open [the local dashboard](http://127.0.0.1:8017). On first setup the launcher provisions the pilot administrator. The username is `pilot` and the password is the contents of the private `.questpilot/pilot.key` file. Keep this separate from your Copilot token. Never paste either key into chat or an issue. Use the same Windows account that owns the files.

Choose **Scripted check** to test the plumbing offline. Choose **Copilot SDK** to dispatch two autonomous runs that consume provider credits. No OpenAI account is required. The [pilot guide](docs/pilot.md) explains Docker prerequisites, credentials and separate data locations.

Run `.\.venv\Scripts\python.exe -m pytest -q` for offline tests. Check skips, especially Chromium and optional SDK tests.

Use only isolated, authorised synthetic targets. Keep the dashboard bound to loopback. Customer traffic, real purchases, unattended recurring spend and public deployment are outside this pilot.

See the [five-domain Copilot baseline](evals/2026-12-17-cross-domain.md) and [benchmark instructions](evals/README.md).
