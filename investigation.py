"""Assess the quality of a customer report without access to the fixture or answer key."""
import re
from decimal import Decimal, InvalidOperation


def normalized(value):
    return " ".join(str(value).casefold().split())


def supported(value, quote):
    token = normalized(value)
    if not token:
        return False
    try:
        number = Decimal(token)
    except InvalidOperation:
        return token in normalized(quote)
    if not number.is_finite():
        return False
    return any(Decimal(x)==number for x in re.findall(r"(?<![\d.,-])\d+(?:\.\d+)?(?!\d|,\d)",quote))


def investigate(result,events):
    snapshots = {e["evidence"]:e for e in events if e["action"]=="observe"}
    reports = []
    for claim in result.get("findings",[]):
        observed = snapshots.get(claim["evidence"],{})
        source = snapshots.get(claim.get("basis_evidence") or claim["evidence"],{})
        basis = normalized(claim.get("basis",""))
        actual = normalized(claim.get("observed_quote",""))
        cited = bool(basis and basis in normalized(source.get("text",""))
                     and supported(claim["expected"],basis))
        seen = bool(actual and actual in normalized(observed.get("text",""))
                    and supported(claim["observed"],actual)
                    and normalized(claim["field"]) in actual)
        reproduced = bool(observed.get("reproduced") and observed.get("replay_screenshot_sha256")
                          and observed.get("screenshot_sha256"))
        category = claim.get("kind","inconclusive")
        if category=="suspected_defect" and not (
            seen and cited and basis!=actual and normalized(claim.get("impact",""))
            and normalized(claim["expected"])!=normalized(claim["observed"])
        ):
            category="inconclusive"
        reports.append(dict(classification=category, expectation_cited=cited, observed_cited=seen,
                            reproduced=reproduced, semantic_validation="not_established",
                            review_required=True))
    return reports
