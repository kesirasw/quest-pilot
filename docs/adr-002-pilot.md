# ADR 002 · Single-host pilot and managed hosting gates

17 December 2026 · Local Docker pilot selected. Managed release blocked.

The API owns authentication and policy. A separately runnable worker owns browser sessions and provider calls. Both use a local SQLite job ledger. An immediate transaction admits one active batch per tenant, checks the rolling quota and records the retry key and audit entry. Workers claim jobs atomically and update a time-limited lease. Expired owners cannot publish results. A lost paid attempt is marked interrupted. A queued job can still execute after restart.

Identity is derived from the authenticated registry, never a tenant header. Job history, evidence lookup and cancellation use the derived tenant. Access-control design references the [OWASP authorization guidance](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html) and [multi-tenant guidance](https://cheatsheetseries.owasp.org/cheatsheets/Multi_Tenant_Security_Cheat_Sheet.html). No compliance assessment has been performed.

The engine records state changes, screenshots and hashes. A separate evidence check looks for exact advertised and observed excerpts without consulting the seed key. An observed contradiction remains a suspicion outside the controlled benchmark. Evidence support alone does not prove a business rule. For the benchmark only, an independent scoring stage checks seeded values and clean-context reproduction.

## Managed release gates

| Area | Pilot boundary | Evidence required before managed release |
|---|---|---|
| Deployment | Local API, single-host SQL and volume | Successful Docker builds and smoke tests, pinned dependency and image review, signed artefacts, staging rollback drill |
| Identity | Local high-entropy keys | Enterprise OIDC, MFA and group mapping, immediate revocation, tenant lifecycle and external access review |
| Storage | Shared database and local files | PostgreSQL tenant policies, atomic leases, private encrypted object storage, managed keys, immutable audit trail, reviewed retention, restore objectives tested |
| Workers | Cooperative cancellation, bounded browser sessions | Per-job sandbox and workload identity, isolated tenant secrets, enforced network egress, redirect and DNS policy, independent security review |
| Provider | Local signed-in account or optional operator token | Organisational service contract, scoped secrets, usage reconciliation, privacy terms, tested failure handling and cost limits |
| Reliability | Small synthetic benchmark | Staging load, retry and worker-loss drills, availability targets, alert ownership, representative applications and labelled evaluation across domains |
| Data | Synthetic only | Approved classification, consent and handling of personal data, redaction, private logs, incident and deletion exercises |

Move tenant identity and authorisation to the gateway first. Keep application-level tenant checks. Replace the Store boundary with database transactions and object references before scaling workers across hosts. Move browser execution into isolated jobs without provider secrets. Keep the current contracts and repeat the same evidence tests against staging. Require security, operations and product sign-off before enabling customer traffic. No cloud resources or customer environments are provisioned by this decision.
