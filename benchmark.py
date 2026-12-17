"""Private fixture and scoring logic. Only rendered HTML reaches the browser."""
import re
from pathlib import Path
from contracts import Finding

ORIGIN = "https://app.test/"
CASES = [
    ("delivery", "Shipping", 8, 18),
    ("wrap", "Gift wrap", 4, 9),
    ("promo", "Discount", 10, 2),
]


# The runner and evaluator own these cases. Neither the tools nor the prompt reads them.
DOMAINS = {
    "store": CASES,
    "banking": [("balance","Closing balance",1000,990),
                ("available","Available balance",950,900)],
    "travel": [("return","Return leg",30,45),("bag","Checked bag",20,10)],
    "healthcare": [("time","Start time","09:30","10:30"),
                   ("duration","Appointment duration",30,15)],
    "insurance": [("excess","Excess",500,750),
                  ("coverage","Bicycle cover","Included","Excluded")],
}
MILESTONES = {
    "store": r"^Total \$\d+",
    "banking": r"^Closing balance \$\d+",
    "travel": r"^Fare breakdown$",
    "healthcare": r"^Visit summary$",
    "insurance": r"^Your estimate$",
}


def storefront(defective, domain="store"):
    cases = DOMAINS[domain]
    root = Path(__file__).parent
    template = root/"store.html" if domain=="store" else root/"fixtures"/f"{domain}.html"
    html = template.read_text(encoding="utf-8-sig")
    for key, _, normal, broken in cases:
        html = html.replace(f"@{key}@", str(broken if defective else normal))
    return html


def shown(text, label, amount):
    return bool(re.search(rf"^{re.escape(label)} \$?{re.escape(str(amount))}(?: kg| minutes)?$", text, re.M))


def canonical(value):
    return re.sub(r"\s*(?:kg|minutes)$", "", str(value).strip().lstrip("$").casefold())


def score(defective, findings, events, domain="store"):
    snapshots = {e["evidence"]: e for e in events if "evidence" in e}
    truth = DOMAINS[domain] if defective else []
    exposed = {key for key,label,_,actual in truth if any(
        shown(e["text"],label,actual) for e in snapshots.values())}
    hits, confirmed = set(), set()
    misses = duplicates = supported = 0
    verdicts = []
    for raw in findings:
        f = Finding.model_validate(raw)
        snapshot = snapshots.get(f.evidence, {})
        text = snapshot.get("text","")
        if f.kind != "suspected_defect":
            verdicts.append(f.kind)
            continue
        for key, label, expected, actual in truth:
            if (f.field.strip().casefold() == label.casefold()
                    and (canonical(f.expected),canonical(f.observed)) == (canonical(expected),canonical(actual))
                    and shown(text,label,actual)):
                duplicates += int(key in hits)
                hits.add(key)
                supported += 1
                if snapshot.get("reproduced") and snapshot.get("replay_screenshot") and snapshot.get("screenshot") and f.basis and f.impact:
                    confirmed.add(key)
                    verdicts.append("confirmed_defect")
                else:
                    verdicts.append("suspected_defect")
                break
        else:
            verdicts.append("inconclusive")
            misses += 1
    tp, total = len(hits), len(truth)
    return dict(tp=tp, fp=misses, fn=total-tp, duplicates=duplicates,
                precision=tp/(tp+misses) if tp+misses else None,
                recall=tp/total if total else None, matched=sorted(hits),
                exposed=sorted(exposed), recognition=tp/len(exposed) if exposed else None,
                confirmed=sorted(confirmed), verdicts=verdicts,
                evidence_quality=supported/(supported+misses) if supported+misses else None)


def evaluate(run, variant):
    result = run["observation"]
    events = run["events"]
    finished = result["termination"] == "finished"
    if run["provider"] == "replay":
        run.update(status="completed" if finished else "incomplete", classification="scripted")
        return
    snapshots = {e["evidence"]:e for e in events if e["action"]=="observe"}
    cited = snapshots.get(result.get("evidence"),{})
    meaningful = any(e.get("changed") and e.get("after",0)<=result.get("evidence",0)
                     and e["action"] not in {"scroll","back"} for e in events)
    domain = run.get("domain","store")
    reached = bool(cited and meaningful and (variant is None or
                   re.search(MILESTONES[domain],cited["text"],re.M)))
    achieved = finished and reached and result.get("outcome") == "achieved"
    run.update(execution_finished=finished, goal_achieved=achieved,
               unique_states=len({e["state"] for e in snapshots.values()}),
               status="completed" if achieved else "incomplete",
               classification="goal_achieved" if achieved else "inconclusive")
    if result["termination"] in {"session_error","missing_usage","timeout"}:
        run.update(status="failed",classification="infrastructure_failure")
    elif not meaningful or not finished:
        run["classification"]="agent_failure"
    if variant is not None and finished and reached:
        metrics = score(variant,result["findings"],events,domain)
        if achieved:
            run["score"]=metrics
        elif result["findings"]:
            run["partial_evidence"]=metrics
