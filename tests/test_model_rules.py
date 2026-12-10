from __future__ import annotations

import dataclasses
from types import ModuleType
from typing import Any

import pytest


from factories import obj, one, snap
import numpy as np
from meshes import box, cube, mushroom, pin, plate_top, tris
from orca_preflight.checks.model_rules import check_model
from orca_preflight.rules.loader import RuleSet, load_ruleset
from orca_preflight.types import Change, Correction, Finding, Level, Severity, Snapshot, Target

RS = load_ruleset()


def run(s: Snapshot, level: Level = Level.UHQ, lang: str = "fr", rs: RuleSet = RS) -> list[Finding]:
    return check_model(s, rs, level, lang)


def ids(fs: list[Finding]) -> list[str]:
    return sorted(f.rule_id for f in fs)


def test_cube_is_clean():
    assert run(snap(objects=[obj("cube", tris(cube()))])) == []


def test_overhang_without_support_blocking():
    fs = run(snap(objects=[obj("Champignon", tris(mushroom()))]))
    f = [x for x in fs if x.rule_id == "overhang_without_support"][0]
    assert f.severity == Severity.BLOCKING and f.object_name == "Champignon" and f.checked
    assert Correction(Target.PROCESS, "enable_support", "1") in f.corrections
    assert Correction(Target.PROCESS, "support_type", "tree(auto)") in f.corrections
    assert "90°" in f.title
    assert f.id == "overhang_without_support|process||Champignon"


def test_overhang_ignored_when_support_enabled():
    assert "overhang_without_support" not in ids(run(snap(process={"enable_support": "1"},
                                                          objects=[obj("m", tris(mushroom()))])))


def test_overhang_skipped_when_support_painted_or_enforcer():
    assert "overhang_without_support" not in ids(run(snap(objects=[obj("m", tris(mushroom()), painted=True)])))
    assert "overhang_without_support" not in ids(run(snap(objects=[obj("m", tris(mushroom()), enforcer=True)])))


def test_object_override_enable_support_respected():
    assert "overhang_without_support" not in ids(run(snap(objects=[obj("m", tris(mushroom()),
                                                                        overrides={"enable_support": "1"})])))


def test_object_override_on_correction_key_gives_no_checkbox():
    fs = run(snap(objects=[obj("m", tris(mushroom()), overrides={"support_type": "normal(auto)"})]))
    f = [x for x in fs if x.rule_id == "overhang_without_support"][0]
    assert f.corrections == [] and f.note


def test_small_contact_without_brim():
    fs = run(snap(process={"brim_type": "no_brim"}, objects=[obj("m", tris(mushroom()))]), Level.STANDARD)
    assert "small_contact_no_brim" in ids(fs)
    assert "small_contact_no_brim" not in ids(run(snap(objects=[obj("m", tris(mushroom()))]), Level.STANDARD))


def test_tall_thin_without_brim():
    fs = run(snap(process={"brim_type": "no_brim"}, objects=[obj("pin", tris(pin()))]), Level.STANDARD)
    f = [x for x in fs if x.rule_id == "tall_thin"][0]
    assert f.severity == Severity.ADVISED
    assert Correction(Target.PROCESS, "brim_type", "outer_only") in f.corrections


def test_tall_thin_with_auto_brim():
    # Bordure « Auto » (défaut Orca) : Orca peut n'en mettre aucune sur une pièce élancée.
    fs = run(snap(process={"brim_type": "auto_brim"}, objects=[obj("pin", tris(pin()))]), Level.UHQ)
    f = [x for x in fs if x.rule_id == "tall_thin_auto_brim"][0]
    assert f.severity == Severity.ADVISED and f.checked
    assert Correction(Target.PROCESS, "brim_type", "outer_only") in f.corrections
    assert Correction(Target.PROCESS, "brim_width", "5") in f.corrections
    assert "auto" in f.title.lower()
    assert "tall_thin" not in ids(fs)


def test_auto_brim_does_not_flag_small_contact_or_stocky_parts():
    s = snap(process={"brim_type": "auto_brim"}, objects=[obj("m", tris(mushroom())), obj("c", tris(cube()))])
    assert not {"tall_thin_auto_brim", "small_contact_no_brim"} & set(ids(run(s, Level.UHQ)))


def test_no_brim_pin_not_flagged_twice_as_tall_thin():
    fs = run(snap(process={"brim_type": "no_brim"}, objects=[obj("pin", tris(pin()))]), Level.UHQ)
    assert "tall_thin_auto_brim" not in ids(fs)


def test_flat_top_only_in_uhq():
    s = snap(objects=[obj("plaque", tris(plate_top()))])
    f = [x for x in run(s, Level.UHQ) if x.rule_id == "flat_top_no_ironing"][0]
    assert f.severity == Severity.INFO and f.checked is False
    assert "flat_top_no_ironing" not in ids(run(s, Level.HQ))


def test_disabled_model_rule():
    rs = load_ruleset({"model": {"overhang_without_support": {"enabled": False}}})
    assert "overhang_without_support" not in ids(run(snap(objects=[obj("m", tris(mushroom()))]), rs=rs))


def test_numpy_unavailable_single_info():
    fs = run(snap(numpy_available=False, objects=[obj("m", None)]))
    assert len(fs) == 1 and fs[0].severity == Severity.INFO and fs[0].corrections == []
    assert fs[0].rule_id == "model_unavailable"


def test_no_objects_no_findings():
    assert run(snap(objects=[])) == []


def test_model_rules_import_without_numpy(monkeypatch: pytest.MonkeyPatch):
    import builtins, importlib, sys
    real = builtins.__import__

    def no_numpy(name: str, *a: Any, **k: Any) -> ModuleType:
        if name == "numpy" or name.startswith("numpy."):
            raise ImportError("no numpy")
        return real(name, *a, **k)

    import orca_preflight.checks as pkg
    saved = {m: sys.modules.pop(m, None) for m in ["orca_preflight.checks.model_rules", "orca_preflight.checks.geometry",
                                                   "numpy"]}
    for attr in ("model_rules", "geometry"):
        monkeypatch.delattr(pkg, attr, raising=False)
    monkeypatch.setattr(builtins, "__import__", no_numpy)
    mod = importlib.import_module("orca_preflight.checks.model_rules")
    monkeypatch.setattr(builtins, "__import__", real)
    assert mod.check_model(snap(numpy_available=False, objects=[obj("m", None)]), RS, Level.UHQ, "fr")[0].rule_id == "model_unavailable"
    for m, v in saved.items():
        if v is not None:
            sys.modules[m] = v


def test_multi_instance_evaluated_per_instance():
    one = tris(box(0, 0, 0, 10, 10, 10))
    two = [one, one + np.array([50.0, 0, 0])]
    fs = check_model(snap(process={"brim_type": "no_brim"}, objects=[obj("c", two)]), RS, Level.STANDARD, "fr")
    assert "small_contact_no_brim" in [f.rule_id for f in fs]


def test_same_rule_on_several_objects_is_one_finding():
    # recette : un copier-coller crée un 2e objet de même nom ; la correction (process) vaut pour tout le plateau
    pins = [obj("tige", tris(pin())), obj("tige", tris(pin()))]
    fs = [f for f in run(snap(process={"brim_type": "no_brim"}, objects=pins)) if f.rule_id == "tall_thin"]
    assert len(fs) == 1
    assert fs[0].object_name == "tige ×2" and fs[0].title.startswith("Pièce haute")
    assert len({f.id for f in run(snap(process={"brim_type": "no_brim"}, objects=pins))}) == \
        len(run(snap(process={"brim_type": "no_brim"}, objects=pins)))   # identifiants uniques


def test_distinct_objects_listed_in_one_finding():
    objs = [obj("cube", tris(pin())), obj("tige", tris(pin())), obj("tige", tris(pin()))]
    f = one(run(snap(process={"brim_type": "no_brim"}, objects=objs)), "tall_thin")
    assert f.object_name == "cube, tige ×2"


def test_object_with_local_override_stays_separate():
    objs = [obj("a", tris(pin())), obj("b", tris(pin()), overrides={"brim_type": "no_brim"})]
    fs = [f for f in run(snap(process={"brim_type": "no_brim"}, objects=objs)) if f.rule_id == "tall_thin"]
    assert sorted((f.object_name, bool(f.corrections)) for f in fs) == [("a", True), ("b", False)]


def test_overhang_title_uses_worst_angle_across_objects():
    objs = [obj("m1", tris(mushroom())), obj("m2", tris(mushroom()))]
    f = one(run(snap(objects=objs)), "overhang_without_support")
    assert f.object_name == "m1, m2" and "90°" in f.title


def test_model_finding_changes_use_process_values():
    fs = run(snap(process={"enable_support": "0", "support_type": "normal(auto)"},
                  objects=[obj("Champignon", tris(mushroom()))]))
    f = one(fs, "overhang_without_support")
    assert f.changes == [Change("enable_support", "0", "1"), Change("support_type", "normal(auto)", "tree(auto)")]


def test_model_finding_change_current_from_object_override():
    objs = [obj("b", tris(pin()), overrides={"brim_type": "no_brim"})]
    f = one(run(snap(process={"brim_type": "auto_brim"}, objects=objs)), "tall_thin")
    assert Change("brim_type", "no_brim", "outer_only") in f.changes
    assert [c.key for c in f.changes] == ["brim_type"]   # brim_width vaut déjà 5 : rien à montrer


def test_model_finding_hides_unchanged_values():
    f = one(run(snap(objects=[obj("Champignon", tris(mushroom()))])), "overhang_without_support")
    assert f.changes == [Change("enable_support", "0", "1")]   # support_type est déjà tree(auto)
    assert Correction(Target.PROCESS, "support_type", "tree(auto)") in f.corrections


def test_model_finding_shows_all_values_when_none_differs():
    # règle éditée dont la correction est déjà en place : le constat cochable ne doit pas être vide
    rule = dataclasses.replace(RS.model_rules["overhang_without_support"], condition={"enable_support": ["1"]})
    rs = dataclasses.replace(RS, model_rules={"overhang_without_support": rule})
    f = one(run(snap(process={"enable_support": "1"}, objects=[obj("m", tris(mushroom()))]), rs=rs),
            "overhang_without_support")
    assert [c.key for c in f.changes] == ["enable_support", "support_type"]


def test_model_finding_numeric_values_compared_as_numbers():
    f = one(run(snap(process={"brim_type": "no_brim", "brim_width": "5.0"}, objects=[obj("p", tris(pin()))])),
            "tall_thin")
    assert [c.key for c in f.changes] == ["brim_type"]


def test_same_named_objects_with_different_overrides_stay_separate():
    objs = [obj("b", tris(pin()), overrides={"brim_type": "no_brim", "brim_width": "3"}),
            obj("b", tris(pin()), overrides={"brim_type": "no_brim", "brim_width": "8"})]
    fs = [f for f in run(snap(objects=objs)) if f.rule_id == "tall_thin"]
    widths = sorted(c.current or "" for f in fs for c in f.changes if c.key == "brim_width")
    assert widths == ["3", "8"] and len({f.id for f in fs}) == 2
