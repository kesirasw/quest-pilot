import json
import pytest
from campaign_report import aggregate, audit_quotes, report, summarize_job
from evaluate import plan, fingerprint
from benchmark import DOMAINS, score


def test_balanced_campaign():
    jobs = plan("copilot",DOMAINS,5)
    assert len(set(j["id"] for j in jobs))==50
    for i in range(5):
        block = jobs[i*10:i*10+10]
        assert {j["pair"] for j in block}=={i+1}
        assert {(j["domain"],j["variant"]) for j in block}=={
            (domain,variant) for domain in DOMAINS for variant in (True,False)}


def sample():
    experiment = plan("copilot",["store"],1)
    expected = next(x for x in experiment if x["variant"])
    claim = dict(kind="suspected_defect",field="Delivery",expected=8,observed=18,evidence=2,
                 basis_evidence=1,basis="Express shipping costs $8",observed_quote="Shipping $18",
                 impact="Additional cost")
    events=[dict(action="observe",evidence=1,text="Express shipping costs $8"),
            dict(action="observe",evidence=2,text="Shipping $18",reproduced=True,
                 screenshot_sha256="a",replay_screenshot_sha256="b")]
    run = dict(expected,classification="goal_achieved",goal_achieved=True,
               fixture="Defective",duration=10,status="completed",
               observation=dict(termination="finished",findings=[claim]),events=events,
               metrics=dict(input_tokens=100,output_tokens=20,successful_actions=2,failed_actions=0),
               score=score(True,[claim],events))
    return run,expected


def test_quote_audit_never_alters_strict_scores():
    run,expected=sample()
    row=summarize_job(run,expected)
    assert row["strict"]["tp"]==0 and row["supported_by_quotes"]==["delivery"]
    assert aggregate([row])["quote_recognition"]==1
    assert aggregate([row])["recognition"]==0
    f=run["observation"]["findings"][0]
    for k,v in [("basis","wrong"),("observed_quote","Shipping $180"),("impact",""),
                ("observed",1),("basis_evidence",2)]:
        run["observation"]["findings"]=[dict(f,**{k:v})]
        assert not audit_quotes(run)


def test_failed_run_counts_toward_opportunities_and_unknown_cost():
    run,expected=sample()
    run.pop("score")
    run.update(status="failed",goal_achieved=False,observation={},classification="agent_failure")
    run["metrics"]["input_tokens"]=None
    metrics=aggregate([summarize_job(run,expected)])
    assert metrics["discovery"]==0 and metrics["recognition"]==0
    assert metrics["healthy_false_positive_fraction"] is None
    assert metrics["average_tokens"] is None


def test_unfinished_and_scripted_experiments_excluded(tmp_path):
    expected = plan("replay",["travel"],1)
    (tmp_path/"plan.json").write_text(json.dumps(dict(provider="replay",jobs=expected,
                                                      fingerprint=fingerprint())))
    with pytest.raises(ValueError,match="unfinished"):
        report(tmp_path)
    with pytest.raises(ValueError,match="Scripted"):
        summarize_job(expected[0],expected[0])
