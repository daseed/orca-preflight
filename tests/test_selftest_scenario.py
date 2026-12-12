from __future__ import annotations

import copy
from typing import Any

import pytest
from orca_preflight.selftest.scenario import Expected, ScenarioError, load_scenario
from orca_preflight.types import Level

B1: dict[str, Any] = {
    "model": "test-models/7_bloc_coques.stl",
    "presets": {"printer": "P", "process": "T", "filament": ["F"]},
    "cases": [{
        "id": "B1", "level": "standard",
        "set": {"process": {"wall_loops": "1"}},
        "expect": {"present": [{"rule_id": "wall_loops", "changes": {"wall_loops": ["1", "2"]}}], "absent": []},
        "apply": ["wall_loops"],
        "expect_written": {"process": {"wall_loops": "2"}},
    }],
    "manual": ["F1 : libellés"],
}


def _with(**case: Any) -> dict[str, Any]:
    d = copy.deepcopy(B1)
    d["cases"][0].update(case)
    return d


def test_load_minimal():
    s = load_scenario(B1)
    assert s.model == "test-models/7_bloc_coques.stl"
    assert (s.presets.printer, s.presets.process, s.presets.filaments) == ("P", "T", ["F"])
    (c,) = s.cases
    assert c.id == "B1" and c.level is Level.STANDARD
    assert c.set == {"process": {"wall_loops": "1"}}
    assert c.present == [Expected("wall_loops", {"wall_loops": ("1", "2")})]
    assert c.apply == ["wall_loops"]
    assert c.expect_written == {"process": {"wall_loops": "2"}}
    assert s.manual == ["F1 : libellés"]


@pytest.mark.parametrize("target", ["filament0", "buse", "filament10"])
def test_unknown_target_rejected(target: str):
    with pytest.raises(ScenarioError, match="B1"):
        load_scenario(_with(set={target: {"k": "v"}}))


def test_filament_slot_target_accepted():
    assert load_scenario(_with(set={"filament2": {"k": "v"}})).cases[0].set == {"filament2": {"k": "v"}}


def test_unknown_level_rejected():
    with pytest.raises(ScenarioError, match="B1"):
        load_scenario(_with(level="ultra"))


def test_duplicate_case_id_rejected():
    d = copy.deepcopy(B1)
    d["cases"].append(copy.deepcopy(d["cases"][0]))
    with pytest.raises(ScenarioError, match="B1"):
        load_scenario(d)


def test_apply_must_reference_present_rule():
    with pytest.raises(ScenarioError, match="B1"):
        load_scenario(_with(apply=["seam_random"]))


def test_values_must_be_strings():
    with pytest.raises(ScenarioError, match="B1"):
        load_scenario(_with(set={"process": {"wall_loops": 1}}))


def test_defaults():
    s = load_scenario({"model": "m.stl", "cases": [{"id": "A1", "level": "hq"}]})
    c = s.cases[0]
    assert (c.set, c.present, c.absent, c.apply, c.expect_written, c.needs) == ({}, [], [], [], {}, {})
    assert s.manual == [] and s.presets.filaments == [] and s.presets.process is None


def test_missing_model_rejected():
    with pytest.raises(ScenarioError):
        load_scenario({"cases": []})


def test_ignore_list():
    d = copy.deepcopy(B1)
    d["ignore"] = ["overhang_without_support"]
    assert load_scenario(d).ignore == ["overhang_without_support"]
    assert load_scenario(B1).ignore == []


def test_apply_requires_expect_written():
    """Sans valeur attendue, « Appliquer » serait jugé OK même si rien n'est écrit."""
    with pytest.raises(ScenarioError, match="B1"):
        load_scenario(_with(expect_written={}))


def test_needs_list_or_expected_values():
    a = load_scenario({"model": "m.stl", "cases": [{"id": "A", "level": "standard", "needs": ["curr_bed_type"]}]})
    b = load_scenario({"model": "m.stl", "cases": [{"id": "A", "level": "standard",
                                         "needs": {"curr_bed_type": "Textured PEI Plate"}}]})
    assert a.cases[0].needs == {"curr_bed_type": None}
    assert b.cases[0].needs == {"curr_bed_type": "Textured PEI Plate"}


def test_needs_values_must_be_strings():
    with pytest.raises(ScenarioError, match="needs"):
        load_scenario({"model": "m.stl", "cases": [{"id": "A", "level": "standard", "needs": {"curr_bed_type": 1}}]})


def test_errors_in_english_when_orca_not_french():
    from orca_preflight.selftest import texts
    texts.set_lang("en")
    with pytest.raises(ScenarioError, match=r"^case B1: unknown level 'xx'"):
        load_scenario({"model": "m.stl", "cases": [{"id": "B1", "level": "xx"}]})


def test_manual_texts_follow_report_language():
    from orca_preflight.selftest import texts
    data = {"model": "m.stl", "manual": ["libre", {"fr": "D3 : plateau", "en": "D3: plate"}, {"fr": "seul"}]}
    assert load_scenario(data).manual == ["libre", "D3 : plateau", "seul"]
    texts.set_lang("en")
    assert load_scenario(data).manual == ["libre", "D3: plate", "seul"]
    with pytest.raises(ScenarioError, match="manual"):
        load_scenario({"model": "m.stl", "manual": [{"de": "x"}]})


def test_scenario_overlay_parsed():
    ov = {"custom": {"sparse_infill_speed": {"kind": "range", "groups": ["pla"], "severity": "advised",
                                             "levels": {"standard": {"max": 100}}}}}
    assert load_scenario({**copy.deepcopy(B1), "overlay": ov}).overlay == ov
    assert load_scenario(copy.deepcopy(B1)).overlay is None
    with pytest.raises(ScenarioError):
        load_scenario({**copy.deepcopy(B1), "overlay": ["x"]})
