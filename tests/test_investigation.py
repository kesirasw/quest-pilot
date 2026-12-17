from investigation import investigate, supported


def test_citation_checks_are_independent_of_seeded_truth():
    events=[dict(action="observe",evidence=1,text="Loans last 14 days."),
            dict(action="observe",evidence=2,text="Loan term 7 days",screenshot_sha256="a",
                 replay_screenshot_sha256="b",reproduced=True)]
    f=dict(field="Loan term",expected=14,observed=7,basis="Loans last 14 days.",
           impact="Short loan",evidence=2,basis_evidence=1,observed_quote="Loan term 7 days",
           kind="suspected_defect")
    result=investigate({"findings":[f,dict(f,basis="Loans last 140 days."),
                                    dict(f,observed_quote="Loan term 17 days")]},events)
    assert result[0]["classification"]=="suspected_defect" and result[0]["reproduced"]
    assert all(x["classification"]=="inconclusive" for x in result[1:])
    assert not supported(4,"$14.00")
    assert not supported(1,"1,000")
    assert supported(4,"$4.00")
