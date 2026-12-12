from pathlib import Path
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


def test_overlay_orphans_are_ignored(capsys: pytest.CaptureFixture[str]):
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


def test_cycle_detected(tmp_path: Path):
    fil = tmp_path / "filaments"
    fil.mkdir()
    (tmp_path / "model.json").write_text('{"rules": {}}')
    for a, b in [("a", "b"), ("b", "a")]:
        (fil / f"{a}.json").write_text(json.dumps({"id": a, "extends": b, "label": {"fr": a, "en": a},
                                                   "match": {}, "rules": {}}))
    with pytest.raises(ValueError):
        load_ruleset(data_dir=str(tmp_path), strict=True)


# ---- correctifs relecture 1
def test_returned_ruleset_does_not_alias_base_cache():
    load_ruleset().profiles["pla"].rules["outer_wall_speed"].levels["uhq"]["max"] = 999
    assert base_rule("pla", "outer_wall_speed").levels["uhq"]["max"] == 60
    base_rule("pla", "outer_wall_speed").levels["uhq"]["max"] = 999
    assert load_ruleset().profiles["pla"].rules["outer_wall_speed"].levels["uhq"]["max"] == 60


@pytest.mark.parametrize("bad", [
    {"severity": "panic"}, {"levels": "oops"}, {"levels": {"uhq": None}}, {"enabled": "false"},
    {"levels": {"uhq": {"max": "abc"}}}, {"levels": {"uhq": {"max": float("nan")}}}, {"levels": {"zzz": {"max": 1}}},
])
def test_bad_overlay_field_is_ignored_not_fatal(bad: object):
    r = load_ruleset({"profiles": {"pla": {"rules": {"outer_wall_speed": bad}}}}).profiles["pla"].rules["outer_wall_speed"]
    assert r.enabled is True and r.severity == Severity.ADVISED and r.levels["uhq"] == {"max": 60}


@pytest.mark.parametrize("bad", [{"pla": "x"}, {"pla": {"rules": None}}, {"pla": {"rules": {"outer_wall_speed": None}}}])
def test_malformed_overlay_structure_does_not_crash(bad: object):
    assert "outer_wall_speed" in load_ruleset({"profiles": bad, "model": "x"}).profiles["pla"].rules


def test_partial_bad_overlay_keeps_good_fields():
    r = load_ruleset({"profiles": {"pla": {"rules": {"outer_wall_speed": {
        "severity": "panic", "levels": {"uhq": {"max": 70}, "hq": {"max": -1}}}}}}}).profiles["pla"].rules["outer_wall_speed"]
    assert r.severity == Severity.ADVISED and r.levels["uhq"]["max"] == 70 and r.levels["hq"]["max"] == 120


def test_model_overlay_cannot_change_levels():
    r = load_ruleset({"model": {"tall_thin": {"levels": {"uhq": {}}}}}).model_rules["tall_thin"]
    assert set(r.levels) == {"standard", "hq", "uhq"}


def test_validate_overlay_does_not_crash_on_bad_types():
    rs = load_ruleset()
    errs = validate_overlay({"profiles": {"pla": {"rules": {"outer_wall_speed": {"levels": ["x"]}}}},
                             "model": {"tall_thin": {"levels": ["uhq"]}}}, rs)
    assert "pla/outer_wall_speed/levels" in errs


def test_validate_overlay_rejects_nan_and_ratio_above_one():
    rs = load_ruleset()
    errs = validate_overlay({"profiles": {"pla": {"rules": {
        "outer_wall_speed": {"levels": {"hq": {"max": float("nan")}}},
        "layer_height": {"levels": {"hq": {"max": 5}}}}}}}, rs)
    assert "pla/outer_wall_speed/hq" in errs and "pla/layer_height/hq" in errs


def test_broken_extends_is_skipped_at_runtime(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    fil = tmp_path / "filaments"
    fil.mkdir()
    (tmp_path / "model.json").write_text('{"rules": {}}')
    (fil / "default.json").write_text(json.dumps({"id": "default", "label": {"fr": "d", "en": "d"}, "match": {}, "rules": {}}))
    (fil / "bad.json").write_text(json.dumps({"id": "bad", "extends": "ghost", "label": {"fr": "b", "en": "b"},
                                              "match": {}, "rules": {}}))
    rs = load_ruleset(data_dir=str(tmp_path))
    assert set(rs.profiles) == {"default"} and "ghost" in capsys.readouterr().err


# ------------------------------------------------------------------ règles perso (section « custom » du calque)
from orca_preflight.rules.loader import validate_custom  # noqa: E402

LV3 = ("standard", "hq", "uhq")


def _custom(kind: str = "range", groups: list[str] | None = None, bounds: dict[str, object] | None = None,
            **extra: object) -> dict[str, object]:
    b = bounds if bounds is not None else {"max": 100}
    return {"kind": kind, "groups": ["pla"] if groups is None else groups, "levels": {lv: dict(b) for lv in LV3},
            "severity": "advised", **extra}


def test_custom_injected_only_in_checked_groups():
    rs = load_ruleset({"custom": {"sparse_infill_speed": _custom()}})
    r = rs.profiles["pla"].rules["custom:sparse_infill_speed"]
    assert r.custom and r.enabled and r.key == "sparse_infill_speed" and r.target == Target.PROCESS
    assert r.levels["uhq"] == {"max": 100} and r.decimals == 2
    assert "custom:sparse_infill_speed" in rs.profiles["pla"].own_rule_ids
    for pid in ("default", "petg", "pla-silk"):
        assert "custom:sparse_infill_speed" not in rs.profiles[pid].rules, pid


def test_custom_in_default_only_for_unmatched():
    rs = load_ruleset({"custom": {"sparse_infill_speed": _custom(groups=["default"])}})
    assert [pid for pid, p in rs.profiles.items() if "custom:sparse_infill_speed" in p.rules] == ["default"]


def test_custom_percent_and_filament_target():
    rs = load_ruleset({"custom": {"sparse_infill_density": _custom(bounds={"max": 20}),
                                  "enable_pressure_advance": _custom("enum_expect", bounds={"expect": "1"})}})
    assert rs.profiles["pla"].rules["custom:sparse_infill_density"].percent
    assert rs.profiles["pla"].rules["custom:enable_pressure_advance"].target == Target.FILAMENT


def test_custom_adjusted_per_profile():
    rs = load_ruleset({"custom": {"sparse_infill_speed": _custom(groups=["pla", "petg"])},
                       "profiles": {"pla": {"rules": {"custom:sparse_infill_speed": {"levels": {"uhq": {"max": 150}}}}}}})
    assert rs.profiles["pla"].rules["custom:sparse_infill_speed"].levels["uhq"]["max"] == 150
    assert rs.profiles["pla"].rules["custom:sparse_infill_speed"].levels["hq"]["max"] == 100
    assert rs.profiles["petg"].rules["custom:sparse_infill_speed"].levels["uhq"]["max"] == 100


def test_custom_standby_when_builtin_key():
    rs = load_ruleset({"custom": {"outer_wall_speed": _custom()}})
    assert rs.standby == ["outer_wall_speed"] and rs.unacknowledged == ["outer_wall_speed"]
    assert not rs.profiles["pla"].rules["custom:outer_wall_speed"].enabled
    assert rs.profiles["pla"].rules["outer_wall_speed"].enabled
    seen = load_ruleset({"custom": {"outer_wall_speed": _custom(acknowledged=True)}})
    assert seen.standby == ["outer_wall_speed"] and seen.unacknowledged == []


def test_custom_reactivated_wins():
    rs = load_ruleset({"custom": {"outer_wall_speed": _custom(reactivated=True)}})
    assert rs.standby == [] and rs.unacknowledged == []
    assert rs.profiles["pla"].rules["custom:outer_wall_speed"].enabled
    assert not rs.profiles["pla"].rules["outer_wall_speed"].enabled
    assert rs.profiles["petg"].rules["outer_wall_speed"].enabled      # groupe non coché : règle livrée intacte


def test_custom_invalid_entry_ignored_alone(capsys: pytest.CaptureFixture[str]):
    rs = load_ruleset({"custom": {"sparse_infill_speed": _custom(), "inner_wall_line_width": _custom(),
                                  "top_surface_speed": _custom(groups=[])}})
    assert "custom:sparse_infill_speed" in rs.profiles["pla"].rules
    assert "custom:top_surface_speed" not in rs.profiles["pla"].rules
    assert "top_surface_speed" in capsys.readouterr().err
    for bad in (None, 3, [], "x", {"k": 1}):
        load_ruleset({"custom": bad})   # ne lève jamais


def test_custom_negative_bound_allowed_when_orca_allows():
    assert validate_custom("z_offset_like", _custom(bounds={"min": -1}), ["pla"]) != {}   # hors catalogue
    errors = validate_custom("sparse_infill_speed", _custom(bounds={"min": -1}), ["pla"])
    assert errors == {"custom/sparse_infill_speed/bounds": "out_of_orca_range"}   # Orca : min 1


@pytest.mark.parametrize("key, entry, cell, code", [
    ("sparse_infill_speed", _custom(groups=[]), "groups", "no_group"),
    ("sparse_infill_speed", _custom(groups=["nylon"]), "groups", "unknown_group"),
    ("filename_format", _custom(), "key", "unknown_setting"),
    ("seam_position", _custom("range"), "kind", "kind_mismatch"),
    ("sparse_infill_speed", _custom("enum_expect", bounds={"expect": "1"}), "kind", "kind_mismatch"),
    ("seam_position", _custom("enum_expect", bounds={"expect": "spiral"}), "value", "value_unknown"),
    ("seam_position", _custom("enum_avoid", bounds={"avoid": ["random"], "propose": "x"}), "value", "value_unknown"),
    ("enable_pressure_advance", _custom("enum_expect", bounds={"expect": "2"}), "value", "value_unknown"),
    ("sparse_infill_speed", _custom(bounds={}), "bounds", "bound_required"),
    ("sparse_infill_speed", _custom(bounds={"min": 200, "max": 100}), "bounds", "min_gt_max"),
    ("fan_max_speed", _custom(bounds={"max": 150}), "bounds", "out_of_orca_range"),
    ("sparse_infill_speed", _custom(severity="loud"), "severity", "unknown_severity"),
])
def test_validate_custom(key: str, entry: dict[str, object], cell: str, code: str):
    assert validate_custom(key, entry, ["pla", "petg", "default"]) == {f"custom/{key}/{cell}": code}


def test_validate_custom_already_checked_only_when_adding():
    assert validate_custom("outer_wall_speed", _custom(), ["pla"]) == {}
    assert validate_custom("outer_wall_speed", _custom(), ["pla"], checked_keys={"outer_wall_speed"}) == \
        {"custom/outer_wall_speed/key": "already_checked"}


def test_validate_overlay_ignores_stale_custom():
    # une règle perso devenue invalide (catalogue d'une autre version d'Orca) est ignorée au chargement ; elle ne
    # doit pas bloquer l'enregistrement du reste du calque (validée à l'ajout seulement, par validate_custom)
    assert validate_overlay({"custom": {"gone_key": _custom()}}, load_ruleset()) == {}


def test_standby_rule_cannot_be_enabled_by_adjustment():
    rs = load_ruleset({"custom": {"outer_wall_speed": _custom()},
                       "profiles": {"pla": {"rules": {"custom:outer_wall_speed": {"enabled": True}}}}})
    assert not rs.profiles["pla"].rules["custom:outer_wall_speed"].enabled
    assert rs.profiles["pla"].rules["outer_wall_speed"].enabled
