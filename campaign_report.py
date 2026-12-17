"""Reproducible report of live benchmark attempts. Read-only with respect to raw exports."""
import argparse
from collections import Counter
import hashlib
import json
import os
import re
from pathlib import Path
from statistics import mean

from artifacts import check_run
from benchmark import DOMAINS, score, shown, canonical
from investigation import normalized, supported


def ratio(numerator, denominator):
    return round(numerator/denominator, 5) if denominator else None


def audit_quotes(run):
    """Secondary analysis. Never replace original verdicts or credit a guessed label."""
    snapshots = {e["evidence"]:e for e in run["events"] if e["action"]=="observe"}
    matches = set()
    for f in run.get("observation",{}).get("findings",[]):
        if f.get("kind")!="suspected_defect" or not f.get("impact","").strip():
            continue
        actual = snapshots.get(f["evidence"],{})
        source = snapshots.get(f.get("basis_evidence") or f["evidence"],{})
        basis = normalized(f.get("basis",""))
        quote = normalized(f.get("observed_quote",""))
        if not (basis and quote and basis!=quote and basis in normalized(source.get("text",""))
                and quote in normalized(actual.get("text","")) and actual.get("reproduced")
                and actual.get("replay_screenshot_sha256") and actual.get("screenshot_sha256")):
            continue
        for key,label,expected,observed in DOMAINS[run["domain"]]:
            line = next((s for s in actual["text"].splitlines() if shown(s,label,observed)),None)
            if (line and normalized(line) in quote and supported(expected,basis)
                    and canonical(f["observed"])==canonical(observed)
                    and canonical(f["expected"])==canonical(expected)):
                matches.add(key)
    return sorted(matches)


def summarize_job(job, expected):
    if job["provider"]=="replay":
        raise ValueError("Scripted checks cannot be counted in a live evaluation")
    for key in ("id","provider","domain","pair"):
        if expected[key]!=job[key]:
            raise ValueError("Unexpected run identity")
    defective = expected["variant"]
    if job.get("fixture")!=("Defective" if defective else "Healthy"):
        raise ValueError("Variant mismatch")
    domain = job["domain"]
    observation = job.get("observation",{})
    claims = observation.get("findings",[])
    original = job.get("score") or job.get("partial_evidence")
    computed = score(defective,claims,job["events"],domain)
    if original is not None and original!=computed:
        raise ValueError("Scorer changed. Use the matching engine revision.")
    achieved = job.get("goal_achieved",False)
    if achieved and "score" not in job:
        raise ValueError("Missing evaluation")
    # A failed journey contributes no successful discoveries. Exposures are
    # counted using all snapshots, including unsuccessful journeys.
    documented = sum(bool(f.get("basis") and f.get("observed_quote") and f.get("impact")
                          and i.get("reproduced")) for f,i in zip(claims,job.get("investigation",[]))
                     if f.get("kind")=="suspected_defect")
    return dict(documented=documented,id=job["id"],domain=domain,pair=job["pair"],fixture=job["fixture"],
                status=job["status"],classification=job["classification"],
                termination=observation.get("termination",job.get("error")),
                achieved=achieved,elapsed=job["duration"],metrics=job["metrics"],
                models=sorted({e["model"] for e in job["events"] if e.get("model")}),
                seeds=len(DOMAINS[domain]) if defective else 0,
                exposed=computed["exposed"],strict=job.get("score"),
                partial=job.get("partial_evidence"),
                supported_by_quotes=audit_quotes(job) if defective and achieved else [],
                claim_count=sum(f.get("kind")=="suspected_defect" for f in claims),
                verified_artifacts=job.get("verified_artifacts",0),
                action_errors=sorted(e["result"]["error"] for e in job["events"]
                                     if e.get("changed") is False and "error" in e["result"]))


def aggregate(rows):
    complete = [r for r in rows if r["achieved"]]
    healthy = [r for r in complete if r["fixture"]=="Healthy"]
    seeds = sum(r["seeds"] for r in rows)
    exposures = sum(len(r["exposed"]) for r in rows)
    hits = sum(r["strict"]["tp"] for r in complete)
    errors = sum(r["strict"]["fp"] for r in complete)
    supported = sum(len(r["supported_by_quotes"]) for r in complete)
    failed = sum(r["metrics"]["failed_actions"] for r in rows)
    actions = sum(r["metrics"]["successful_actions"] for r in rows)
    clean_errors = sum(r["strict"]["fp"]>0 for r in healthy)
    usage = [r["metrics"] for r in rows]
    def total(key):
        values = [m.get(key) for m in usage]
        return sum(values) if values and None not in values else None
    inputs,outputs = total("input_tokens"),total("output_tokens")
    tokens = inputs+outputs if inputs is not None and outputs is not None else None
    claims = sum(r["claim_count"] for r in rows)
    documented = sum(r["documented"] for r in rows)
    return dict(claims=claims,documented=documented,documentation_fraction=ratio(documented,claims),
                attempts=len(rows),achieved=len(complete),completion=ratio(len(complete),len(rows)),
                successful_actions=actions,failed_actions=failed,
                interaction_success=ratio(actions,actions+failed),
                seed_opportunities=seeds,exposures=exposures,strict_hits=hits,
                discovery=ratio(hits,seeds),recognition=ratio(hits,exposures),
                unmatched_claims=errors,precision=ratio(hits,hits+errors),
                confirmed=sum(len(r["strict"]["confirmed"]) for r in complete),
                healthy_completed=len(healthy),healthy_with_claims=clean_errors,
                healthy_false_positive_fraction=ratio(clean_errors,len(healthy)),
                quote_supported=supported,quote_discovery=ratio(supported,seeds),
                quote_recognition=ratio(supported,exposures),
                input_tokens=inputs,output_tokens=outputs,cached_tokens=total("cached_tokens"),
                reported_tokens=tokens,average_tokens=ratio(tokens,len(rows)) if tokens is not None else None,
                tokens_per_achievement=ratio(tokens,len(complete)) if tokens is not None else None,
                verified_artifacts=sum(r["verified_artifacts"] for r in rows),
                average_seconds=round(mean(r["elapsed"] for r in rows),2) if rows else None,
                outcomes=dict(Counter(r["classification"] for r in rows)))


def report(folder):
    manifest=json.loads((folder/"plan.json").read_text(encoding="utf-8"))
    ids=set()
    rows=[]
    for i,job in enumerate(manifest["jobs"]):
        path=folder/f"{i}.json"
        if job["id"] in ids or not path.is_file():
            raise ValueError("Duplicate or unfinished attempt. Report withheld.")
        ids.add(job["id"])
        raw=path.read_bytes()
        data=json.loads(raw)
        if data["batch"]!=folder.name:
            raise ValueError("Batch mismatch")
        refs=check_run(data,Path("evidence").resolve())
        if refs!=data.get("verified_artifacts",refs):
            raise ValueError("Artifact count mismatch")
        row=summarize_job(data,job)
        row["sha256"]=hashlib.sha256(raw).hexdigest()
        rows.append(row)
    if not rows or any(j["provider"]!=manifest["provider"] or j["domain"] not in DOMAINS
                       for j in manifest["jobs"]):
        raise ValueError("Expected a single live provider and supported domains")
    for domain in {r["domain"] for r in rows}:
        pairs = Counter((r["pair"],r["fixture"]) for r in rows if r["domain"]==domain)
        expected = {(i,k) for i in range(1,1+max(r["pair"] for r in rows))
                    for k in ("Healthy","Defective")}
        if set(pairs)!=expected or any(n!=1 for n in pairs.values()):
            raise ValueError("Unbalanced campaign")
    groups={k:aggregate([r for r in rows if r["domain"]==k])
            for k in DOMAINS if any(r["domain"]==k for r in rows)}
    return dict(batch=folder.name,provider=manifest["provider"],fingerprint=manifest["fingerprint"],
                totals=aggregate(rows),domains=groups,runs=rows)


def install_summary(doc,tenant):
    if not re.fullmatch("[a-z][a-z0-9_-]{0,47}",tenant):
        raise ValueError("Invalid tenant")
    root = Path(os.getenv("QP_DATA_DIR",".questpilot/data")).resolve()
    folder = root/"reports"/tenant
    if not (root/"patrols.db").is_file() or folder.resolve()!=folder:
        raise ValueError("Set QP_DATA_DIR to the active pilot store")
    folder.mkdir(parents=True,exist_ok=True,mode=0o700)
    summary={k:doc[k] for k in ("batch","provider","fingerprint","totals","domains")}
    tmp=folder/"latest.tmp"
    with tmp.open("x",encoding="utf-8") as out:
        json.dump(summary,out)
    tmp.replace(folder/"latest.json")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("folder",type=Path)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--install-for",metavar="TENANT")
    args=parser.parse_args()
    doc=report(args.folder)
    args.output.write_text(json.dumps(doc,indent=2)+"\n",encoding="utf-8")
    if args.install_for:
        install_summary(doc,args.install_for)
    print(json.dumps(doc["totals"],indent=2))
