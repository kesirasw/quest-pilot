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

## Public guest patrols

In PowerShell, set these variables before starting the API and worker. Both processes must have the same settings. Replace local with the intended tenant ID and remove any unapproved sites.

```powershell
$env:QP_GUEST_TENANT = "local"
$env:QP_GUEST_SITES = "AutomationExercise,DemoBlaze,Toolshop,RestfulBooker,ParaBank"
```

The feature defaults to disabled. Use the existing Copilot configuration. Select a guest application, inspect its URL and choose **Start Copilot guest patrol**. Each dispatch consumes one run from the tenant quota and may incur provider charges. Only operators and admins can dispatch. Select the run in history, then expand **Actions & evidence** observations to open screenshots.

The application registry in guest.py limits public page paths, supporting resources and product lookups. Each run starts with an empty browser context. Search, sorting, navigation and other permitted controls depend on visible labels. DemoBlaze uses a POST for a single product lookup and Toolshop uses QUERY for its catalogue. Redirects, sockets, checkout, login and booking submissions are outside this policy. Changes to public sites may require policy review. Use only approved demo targets. This pilot policy is not a network isolation boundary. Use separate egress controls for hosted deployments.

Copilot receives visible public page content. Screenshots and observations are stored with the tenant's patrol history. The same guest objective applies to all sites. Completion requires the agent to report success with a cited observation and a verified action beyond scrolling or going back. Review evidence before accepting claims. There is no seeded ground truth or replay for live sites. Keep these runs separate from benchmark precision and recall.

### Comparing prices

For AutomationExercise, DemoBlaze or Toolshop, choose **Compare two prices** under Journey. API clients can POST to /guest/{site}?compare=true with a new idempotency key and the usual request marker. Explore remains the default.

Copilot chooses the products. The first two report lines must each contain #observation | product name | displayed price, with the cheaper item first. The final evidence number must identify that item. The worker checks screenshot integrity and evaluates the saved text from two distinct public detail URLs. The evaluator expects the current title and price layout for each catalogue, one unambiguous price per detail view, matching currencies and different prices. Page changes, discounts and multiple prices can make a result unverifiable. The check covers the structured selection only. It does not judge suitability, shipping, tax equivalence or the free-text explanation.

## Experimental local exploration profiles

For a trusted, synthetic application hosted on loopback only, configure the existing authorised target and tenant, then set QP_LOCAL_GENERIC=1 to discover controls without data-qp-safe attributes. Set QP_LOCAL_PROFILE to baseline, quick, standard or deep before starting the API and worker. Both processes must share configuration. Restart before changing profiles. This is host configuration, not a tenant-editable setting. The benchmark and public guest runs retain baseline budgets. Generic local mode captures screenshots and visible input values: use synthetic data only. Same-origin GET restrictions remain; applications requiring POST or external dependencies are not supported. GET and client-side scripts can still mutate state: use disposable trusted fixtures only. No production or arbitrary remote URLs. Token thresholds remain soft. See docs/adr-004-deep-patrol.md.
