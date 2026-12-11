from __future__ import annotations

from orca_preflight.engine import Analysis
from orca_preflight.selftest.scenario import Case, Expected
from orca_preflight.selftest.verdict import Outcome, Status, check, judge_apply, judge_findings, merge
from orca_preflight.types import Change, Finding, Level, Severity


def _f(rule_id: str, *changes: tuple[str, str, str]) -> Finding:
    return Finding(id=f"{rule_id}|process||", rule_id=rule_id, severity=Severity.ADVISED, title=rule_id, reason="",
                   key=None, corrections=[], changes=[Change(k, c, p) for k, c, p in changes])


def _a(*findings: Finding) -> Analysis:
    return Analysis(id="a1", level=Level.STANDARD, fingerprint="fp", header={"process": "P", "slots": []},
                    findings=list(findings))


def _case(**kw: object) -> Case:
    return Case(id="B1", level=Level.STANDARD, **kw)  # type: ignore[arg-type]


def test_expected_present_ok():
    c = _case(present=[Expected("wall_loops", {"wall_loops": ("1", "2")})])
    o = judge_findings(c, "m", _a(_f("wall_loops", ("wall_loops", "1", "2"))))
    assert o.status is Status.OK and o.case_id == "B1" and o.model == "m"


def test_expected_missing_fails():
    o = judge_findings(_case(present=[Expected("wall_loops")]), "m", _a())
    assert o.status is Status.FAIL and "wall_loops" in o.messages[0]


def test_forbidden_present_fails():
    o = judge_findings(_case(absent=["seam_random"]), "m", _a(_f("seam_random")))
    assert o.status is Status.FAIL


def test_wrong_proposed_value_fails():
    c = _case(present=[Expected("wall_loops", {"wall_loops": ("1", "2")})])
    o = judge_findings(c, "m", _a(_f("wall_loops", ("wall_loops", "1", "3"))))
    assert o.status is Status.FAIL and "3" in o.messages[0]


def test_numeric_same_value_other_form_is_check():
    c = _case(present=[Expected("nozzle_temperature", {"nozzle_temperature": ("260", "245")})])
    o = judge_findings(c, "m", _a(_f("nozzle_temperature", ("nozzle_temperature", "260", "245.0"))))
    assert o.status is Status.CHECK


def test_extra_findings_are_check_not_fail():
    c = _case(present=[Expected("wall_loops")])
    o = judge_findings(c, "m", _a(_f("wall_loops"), _f("layer_height")))
    assert o.status is Status.CHECK and "layer_height" in " ".join(o.messages)


def test_apply_ok():
    c = _case(expect_written={"process": {"wall_loops": "2"}})
    o = judge_apply(c, "m", {"applied": [], "failed": [], "warnings": []}, {"process": {"wall_loops": "2"}})
    assert o.status is Status.OK


def test_apply_failed_entry_fails():
    o = judge_apply(_case(), "m", {"failed": [{"key": "k", "text": "refusé"}], "warnings": []}, {})
    assert o.status is Status.FAIL and "refusé" in o.messages[0]


def test_apply_written_mismatch_fails():
    c = _case(expect_written={"process": {"wall_loops": "2"}})
    o = judge_apply(c, "m", {"failed": [], "warnings": []}, {"process": {"wall_loops": "1"}})
    assert o.status is Status.FAIL


def test_apply_written_other_form_is_check():
    c = _case(expect_written={"process": {"wall_loops": "2"}})
    o = judge_apply(c, "m", {"failed": [], "warnings": []}, {"process": {"wall_loops": "2.0"}})
    assert o.status is Status.CHECK


def test_apply_warnings_are_check():
    o = judge_apply(_case(), "m", {"failed": [], "warnings": ["slot 2 à enregistrer"]}, {})
    assert o.status is Status.CHECK and "slot 2 à enregistrer" in o.messages[0]


def test_merge_worst_wins():
    ok, chk, fail = (Outcome("B1", "m", s, [s.value]) for s in (Status.OK, Status.CHECK, Status.FAIL))
    assert merge(ok, chk).status is Status.CHECK
    assert merge(chk, fail).status is Status.FAIL
    assert merge(chk, fail).messages == ["À VÉRIFIER", "ÉCHEC"]


def test_check_carries_how_to():
    o = check("D2", "m", "plateau inconnu", "choisir PEI texturé puis analyser")
    assert o.status is Status.CHECK
    assert o.messages == ["plateau inconnu — dans Orca : choisir PEI texturé puis analyser"]


def test_ignored_extra_findings_do_not_count():
    c = _case(present=[Expected("wall_loops")])
    o = judge_findings(c, "m", _a(_f("wall_loops"), _f("overhang_without_support")),
                       ignore=["overhang_without_support"])
    assert o.status is Status.OK


def _fs(rule_id: str, slot: int, *changes: tuple[str, str, str]) -> Finding:
    f = _f(rule_id, *changes)
    return Finding(id=f"{rule_id}|filament|{slot}|", rule_id=f.rule_id, severity=f.severity, title=f.title,
                   reason=f.reason, key=f.key, corrections=f.corrections, changes=f.changes)


def test_several_findings_same_rule_one_matching_is_check():
    """Une règle qui produit plusieurs constats : chacun est vu ; l'attendu est trouvé, mais le doublon est signalé."""
    c = _case(present=[Expected("temp", {"t": ("1", "2")})])
    o = judge_findings(c, "m", _a(_fs("temp", 1, ("t", "5", "6")), _fs("temp", 2, ("t", "1", "2"))))
    assert o.status is Status.CHECK
    assert any("2 constats" in m for m in o.messages)


def test_several_findings_same_rule_none_matching_fails():
    c = _case(present=[Expected("temp", {"t": ("1", "2")})])
    o = judge_findings(c, "m", _a(_fs("temp", 1, ("t", "5", "6")), _fs("temp", 2, ("t", "7", "8"))))
    assert o.status is Status.FAIL
