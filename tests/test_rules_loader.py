import json

import pytest

from orca_preflight.rules.loader import load_ruleset, validate_overlay, base_rule
from orca_preflight.types import Severity, Target


def test_extends_merges_levels():
    rs = load_ruleset()
    r = rs.profiles["pla-silk"].rules["outer_wall_speed"]
    assert r.levels["uhq"]["max"] == 50 and r.severity == Severity.ADVISED
    assert r.levels["standard"]["max"] == 120
    assert r.target == Target.PROCESS and r.key == "outer_wall_speed"
    assert rs.profiles["pla-silk"].chain == ["pla-silk", "pla", "default"]


def test_child_inherits_untouched_rules():
    rs = load_ruleset()
    assert rs.profiles["pla-silk"].rules["layer_height"].levels["uhq"] == {"min": 0.2, "max": 0.3}
    assert "outer_wall_speed" in rs.profiles["pla-silk"].own_rule_ids
    assert "layer_height" not in rs.profiles["pla-silk"].own_rule_ids


def test_overlay_applies_on_named_profile_only():
    rs = load_ruleset({"profiles": {"pla": {"rules": {"outer_wall_speed": {"levels": {"uhq": {"max": 70}}}}}}})
    assert rs.profiles["pla"].rules["outer_wall_speed"].levels["uhq"]["max"] == 70
    assert rs.profiles["pla-silk"].rules["outer_wall_speed"].levels["uhq"]["max"] == 50


def test_overlay_orphans_are_ignored(capsys):
    rs = load_ruleset({"profiles": {"nylon": {"rules": {}},
                                    "pla": {"rules": {"gone": {"enabled": False},
                                                      "outer_wall_speed": {"enabled": False}}}},
                       "model": {"vanished": {"enabled": False}}})
    assert rs.profiles["pla"].rules["outer_wall_speed"].enabled is False
    assert "gone" not in rs.profiles["pla"].rules
    err = capsys.readouterr().err
    assert "nylon" in err and "gone" in err and "vanished" in err


def test_overlay_on_model_rule():
    rs = load_ruleset({"model": {"tall_thin": {"severity": "info", "params": {"ratio": 8}}}})
    r = rs.model_rules["tall_thin"]
    assert r.severity == Severity.INFO and r.params["ratio"] == 8


def test_validate_overlay_rejects_min_gt_max_and_negative():
    rs = load_ruleset()
    errs = validate_overlay({"profiles": {"petg": {"rules": {"fan_max_speed": {"levels": {"hq": {"min": 90, "max": 20}}}}}}}, rs)
    assert "petg/fan_max_speed/hq" in errs
    errs = validate_overlay({"profiles": {"pla": {"rules": {"outer_wall_speed": {"levels": {"hq": {"max": -5}}}}}}}, rs)
    assert "pla/outer_wall_speed/hq" in errs


def test_validate_overlay_checks_against_base_bound():
    rs = load_ruleset()
    # min seul, au-dessus du max de base (petg hq max 70)
    errs = validate_overlay({"profiles": {"petg": {"rules": {"fan_max_speed": {"levels": {"hq": {"min": 80}}}}}}}, rs)
    assert "petg/fan_max_speed/hq" in errs
    assert validate_overlay({"profiles": {"pla": {"rules": {"outer_wall_speed": {"levels": {"hq": {"max": 100}}}}}}}, rs) == {}


def test_validate_overlay_rejects_bad_severity():
    errs = validate_overlay({"profiles": {"pla": {"rules": {"outer_wall_speed": {"severity": "panic"}}}}}, load_ruleset())
    assert "pla/outer_wall_speed/severity" in errs


def test_base_rule_ignores_overlay():
    load_ruleset({"profiles": {"pla": {"rules": {"outer_wall_speed": {"levels": {"uhq": {"max": 70}}}}}}})
    assert base_rule("pla", "outer_wall_speed").levels["uhq"]["max"] == 60


def test_cycle_detected(tmp_path):
    fil = tmp_path / "filaments"
    fil.mkdir()
    (tmp_path / "model.json").write_text('{"rules": {}}')
    for a, b in [("a", "b"), ("b", "a")]:
        (fil / f"{a}.json").write_text(json.dumps({"id": a, "extends": b, "label": {"fr": a, "en": a},
                                                   "match": {}, "rules": {}}))
    with pytest.raises(ValueError):
        load_ruleset(data_dir=str(tmp_path))
