from factories import fil, obj, snap
from meshes import mushroom, pin, tris
from orca_preflight.engine import analyze
from orca_preflight.rules.loader import load_ruleset
from orca_preflight.types import Level, Severity

RS = load_ruleset()


def test_empty_plate_runs_settings_only():
    a = analyze(snap(process={"outer_wall_speed": "200"}, objects=[]), RS, Level.UHQ, "fr")
    assert a.findings and all(f.object_name is None for f in a.findings)
    assert a.level == Level.UHQ and a.fingerprint == "fp" and len(a.id) == 32


def test_dedup_same_key_keeps_most_severe():
    s = snap(process={"brim_type": "no_brim"}, objects=[obj("pin", tris(pin()))])
    fs = analyze(s, RS, Level.STANDARD, "fr").findings
    brim = [f for f in fs if any(c.key == "brim_type" for c in f.corrections)]
    assert len(brim) == 1
    others = [f for f in fs if f.rule_id in ("tall_thin", "small_contact_no_brim") and not f.corrections]
    note = others[0].note if len(others) == 1 else None
    assert note is not None and note.startswith("Même correction que")



def test_two_objects_same_overhang_one_finding():
    s = snap(objects=[obj("a", tris(mushroom())), obj("b", tris(mushroom()))])
    fs = [f for f in analyze(s, RS, Level.STANDARD, "fr").findings if f.rule_id == "overhang_without_support"]
    assert len(fs) == 1 and fs[0].corrections and fs[0].object_name == "a, b"


def test_baseline_not_duplicating_settings_finding():
    s = snap(process={"outer_wall_speed": "200"}, process_system={"outer_wall_speed": "100"})
    fs = analyze(s, RS, Level.UHQ, "fr").findings
    assert [f.rule_id for f in fs if f.key == "outer_wall_speed"] == ["outer_wall_speed"]


def test_sorted_by_severity():
    s = snap(process={"outer_wall_speed": "200", "ironing_type": "top"}, objects=[obj("m", tris(mushroom()))])
    sev = [f.severity for f in analyze(s, RS, Level.STANDARD, "fr").findings]
    assert sev == sorted(sev, key=lambda x: x.rank) and sev[0] == Severity.BLOCKING


def test_header_lists_profile_per_slot():
    s = snap(filaments=[fil(1, "SILK"), fil(3, "TPU")])
    h = analyze(s, RS, Level.HQ, "fr").header
    assert h["process"] == "P"
    assert h["slots"] == [{"slot": 1, "name": "Bambu PLA Silk @BBL X1C", "profile_id": "pla-silk", "profile_label": "PLA Silk"},
                          {"slot": 3, "name": "Bambu TPU 95A @BBL X1C", "profile_id": "tpu", "profile_label": "TPU"}]


def test_finding_ids_unique():
    s = snap(process={"outer_wall_speed": "200", "brim_type": "no_brim"},
             objects=[obj("a", tris(pin())), obj("b", tris(mushroom()))])
    ids = [f.id for f in analyze(s, RS, Level.UHQ, "fr").findings]
    assert len(ids) == len(set(ids))
