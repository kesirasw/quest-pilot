# ADR 001 · Typed patrol engine and evidence gates

Accepted for local experiments on 14 December 2026, based on feat/copilot-sdk at
7854fe4 and the uncommitted benchmark work. No merge decision.

## Diagnosis

The original SDK schema accepted every string in Action.action. The adapter
then returned Invalid action unless it received navigate or interact. In the
installed 2.0.12 SDK, a synthetic qp_act(action="click", ref="x") passed schema
validation, returned Invalid action and made no browser call. The original
2bf4d2a3 export contains 21 tool calls but no dispatched interactions, one
blocked navigation and three empty-bag snapshots. Both reports cite the same
adapter error. No original rejected payload was recorded. This explains the
failure boundary without assuming which arguments the model chose.

## Decision

One primary model receives a shared objective and typed capabilities. Native
Copilot SDK and OpenAI function calls both reach Engine.invoke. The custom
OpenAI loop retains a bounded working set and avoids resending old snapshots.
harness.py remains the prior decision-loop reference for historical tests.
Neither provider receives seed labels, scoring rules or a scripted path.

Playwright deterministically observes DOM text, native and ARIA controls,
and exposed links. Each action checks the resulting state. As of 17 December, only unique, unused controls unchanged across every
intervening observation on the same URL can be remapped in isolated apps,
with a maximum lookback of three observations. Independent fill edits can be batched.
Ambiguity, a new control structure, or an unsuccessful edit stops the batch.
Three consecutive stalls stop execution. Screenshots support human verification.
No visual model is called. For unsupported layouts the agent should abstain.

Tool execution is serial. SDK invocation events, typed errors and changes are
recorded separately. Rejections retain parameter names and only allowlisted
enum values. Free-form rejected values, prompts, tokens and exception messages
are excluded. Use synthetic data only. Screenshots, successful observations
and model reports can contain displayed content. Local evidence is ignored by
Git and must be retained or disposed of by the operator. The CLI option can
also retain sessions in the signed-in profile.

A model finish ends execution. Achievement additionally requires an achieved
outcome, cited evidence after a verified interaction, and a displayed basket
total in the store. This is a conservative proxy, not general verification of
free-form intent. Partial discoveries remain separate from completed scores.
Only an exact seed match with cited observation, screenshots, impact, basis
and matching replay state can be confirmed in the controlled benchmark.
External observations remain unconfirmed. False-positive counts are unmatched
structured defect claims against this finite seed set. Friction and inconclusive
observations remain separate. Missing coverage is never a clean bill of health.

## Boundaries and consequences

The benchmark intercepts GETs locally. Reproduction is limited to that fixture.
A dedicated loopback server serves the installed Playwright Trace Viewer and
an ephemeral synthetic trace, with a service-worker exception required by that
app. Other external patrols require an explicitly configured, trusted local
synthetic origin and opt-in controls. GET-only routing and label filters cannot
guarantee safety against malicious sites. Do not target real transactions,
private accounts, or untrusted origins. General external deployment requires
isolated browser workers, deny-by-default network enforcement, tenant identity,
retention policy and independent service credentials.

Soft usage threshold 100,000 reported input plus output tokens, 12 browser
actions, 40 tool calls and 300 seconds per agent. Delivery of SDK usage events
can lag inference. Provider costs are unknown unless rates are supplied.
No price comparison is valid until both providers have passed live validation.
