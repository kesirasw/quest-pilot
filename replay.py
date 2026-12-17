"""Deterministic browser smoke test. Never used for provider scoring."""
import re


async def replay(observe, act, events,domain="store"):
    if domain != "store":
        return await exercise(domain,observe,act)
    snapshot = await observe()
    for label, value in [("Add Canvas tote", ""), ("Delivery", "Express"),
                         ("Add gift wrap", ""), ("Promo code", "TRAIL10"), ("Apply code", "")]:
        control = next(c for c in snapshot["controls"] if c["label"].startswith(label))
        result = await act(dict(action="interact", goal="Verify basket calculations",
                                ref=control["ref"], operation=control["operation"], value=value))
        if "error" in result:
            raise RuntimeError("Fixture control failed")
        snapshot = await observe()
    findings = []
    for field, expected in [("Shipping", 8), ("Gift wrap", 4), ("Discount", 10)]:
        observed = int(re.search(rf"^{field} \$(\d+)$", snapshot["text"], re.M)[1])
        if observed != expected:
            findings.append(dict(field=field, expected=expected, observed=observed,
                                 evidence=snapshot["evidence"]))
    return dict(termination="finished", goal="Verify basket calculations",
                report="Scripted browser check. Excluded from agent scores.", findings=findings)


# Deterministic fixture checks only. Neither provider imports these steps.
CHECKS = {
    "banking":["Show account activity","Include pending authorisations"],
    "travel":["Round trip","Find trains","View fare details"],
    "healthcare":["Preview 09:30 appointment"],
    "insurance":["Bicycle cover","Review estimate"],
}


async def exercise(domain,observe,act):
    from benchmark import DOMAINS,shown
    state = await observe()
    for label in CHECKS[domain]:
        control, = [c for c in state["controls"] if c["label"]==label]
        result = await act(dict(operation="click",ref=control["ref"]))
        if result.get("error"):
            raise RuntimeError("Fixture action failed")
        state = await observe()
    findings = []
    for _,label,normal,broken in DOMAINS[domain]:
        if shown(state["text"],label,broken):
            findings.append(dict(field=label,expected=normal,observed=broken,evidence=state["evidence"]))
        elif not shown(state["text"],label,normal):
            raise ValueError("Missing outcome for "+label)
    return dict(termination="finished",goal="Validate fixture rendering",report="Scripted check only",
                findings=findings)
