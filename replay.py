"""Deterministic browser smoke test. Never used for provider scoring."""
import re


async def replay(observe, act, events):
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
