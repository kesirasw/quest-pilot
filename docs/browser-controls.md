# Browser controls

Generic discovery runs in the intercepted benchmark and local Trace Viewer.
It uses visible native controls, ARIA labels, labelled-by text, roles, associated
labels, placeholders and titles. Text and options are bounded. The shared tool
contract is defined in contracts.py. Unsupported controls, hidden or disabled
inputs, file fields, passwords, form submissions and high-risk button labels are
excluded. Each call checks the current reference and operation before dispatch.

External patrols require a configured trusted synthetic loopback origin. Existing
opt-in controls remain required there. Neither label filters nor route interception
provide safe isolation for arbitrary sites. See [ADR 001](adr-001-patrol-engine.md).
