from investigation import investigate

def test_quoted_prices_do_not_establish_business_rule():
    events=[dict(action="observe",evidence=1,text="Standard delivery $8\nExpress delivery $18"),
            dict(action="observe",evidence=2,text="Express selected\nShipping $18",
                 reproduced=True,screenshot_sha256="a",replay_screenshot_sha256="b")]
    claim=dict(field="Shipping",expected=8,observed=18,evidence=2,basis_evidence=1,
               basis="Standard delivery $8",observed_quote="Shipping $18",
               impact="Extra charge",kind="suspected_defect")
    report=investigate({"findings":[claim]},events)[0]
    assert report["expectation_cited"] and report["observed_cited"]
    assert report["semantic_validation"]=="not_established"
    assert report["review_required"]
