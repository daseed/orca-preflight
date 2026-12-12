from factories import one, snap
from orca_preflight.checks.baseline import check_baseline
from orca_preflight.rules.loader import load_ruleset
from orca_preflight.types import Level, Severity, Target


RS = load_ruleset()
SYS = {"outer_wall_speed": "100,350", "inner_wall_speed": "150", "outer_wall_acceleration": "2000"}


def test_baseline_deviation_is_information_only():
    # La plage du niveau est la seule référence de correction : l'écart au preset d'origine
    # n'est qu'une information (sinon il proposait 60 en Standard alors que HQ proposait 80).
    s = snap(process={"outer_wall_speed": "50"}, process_system=SYS)
    f = one(check_baseline(s, RS, Level.STANDARD, "fr"), "baseline:outer_wall_speed")
    assert f.severity == Severity.INFO and f.checked is False
    assert f.corrections == []
    assert f.changes == []   # le titre dit déjà l'écart : pas de ligne « 100 → — »
    assert "50" in f.title and "100" in f.title and "50 %" in f.title
    assert f.id == "baseline:outer_wall_speed|process||"


def test_baseline_title_in_english():
    s = snap(process={"outer_wall_speed": "50"}, process_system=SYS)
    f = one(check_baseline(s, RS, Level.STANDARD, "en"), "baseline:outer_wall_speed")
    assert "50" in f.title and "100" in f.title and "original preset" in f.title


def test_within_tolerance_is_silent():
    s = snap(process={"outer_wall_speed": "70", "inner_wall_speed": "150", "outer_wall_acceleration": "2000"},
             process_system=SYS)
    assert check_baseline(s, RS, Level.STANDARD, "fr") == []


def test_baseline_none_when_chain_broken():
    assert check_baseline(snap(process={"outer_wall_speed": "10"}, process_system=None), RS, Level.STANDARD, "fr") == []


def test_baseline_skips_keys_flagged_by_settings():
    s = snap(process={"outer_wall_speed": "50"}, process_system=SYS)
    out = check_baseline(s, RS, Level.STANDARD, "fr", already={(Target.PROCESS, None, "outer_wall_speed")})
    assert [f for f in out if f.key == "outer_wall_speed"] == []


def test_baseline_reference_outside_level_range_is_skipped():
    # référence système 100 mm/s mais UHQ impose max 60 : revenir à 100 serait contraire au niveau
    s = snap(process={"outer_wall_speed": "40"}, process_system=SYS)
    assert [f for f in check_baseline(s, RS, Level.UHQ, "fr") if f.key == "outer_wall_speed"] == []


def test_rule_without_baseline_flag_ignored():
    s = snap(process={"layer_height": "0.3"}, process_system={"layer_height": "0.1"})
    assert check_baseline(s, RS, Level.STANDARD, "fr") == []


def test_baseline_title_uses_orca_label():
    s = snap(process={"outer_wall_speed": "50"}, process_system=SYS)
    f = one(check_baseline(s, RS, Level.STANDARD, "fr"), "baseline:outer_wall_speed")
    assert "Paroi extérieure (vitesse)" in f.title
