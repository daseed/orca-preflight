from factories import fil, obj, one, snap
from orca_preflight.checks.settings import check_settings
from orca_preflight.rules.loader import RuleSet, load_ruleset
from orca_preflight.types import Change, Correction, Finding, Level, Severity, Snapshot, Target


RS = load_ruleset()


def run(s: Snapshot, level: Level = Level.UHQ, lang: str = "fr", rs: RuleSet = RS) -> list[Finding]:
    return check_settings(s, rs, level, lang)


def test_compliant_project_has_no_findings():
    assert run(snap()) == []


def test_uhq_outer_wall_too_fast():
    f = one(run(snap(process={"outer_wall_speed": "200"})), "outer_wall_speed")
    assert f.changes[0].proposed == "60" and f.changes[0].current == "200" and f.severity == Severity.ADVISED
    assert f.corrections == [Correction(Target.PROCESS, "outer_wall_speed", "60")]
    assert f.checked and f.title and f.reason
    assert f.id == "outer_wall_speed|process||"


def test_variants_preserved():
    f = one(run(snap(process={"outer_wall_speed": "200,350"})), "outer_wall_speed")
    assert f.corrections[0].value == "60,350"


def test_most_restrictive_across_slots_cites_tpu():
    s = snap(process={"outer_wall_speed": "60"}, filaments=[fil(1, "PLA"), fil(3, "TPU")])
    f = one(run(s), "outer_wall_speed")
    assert f.changes[0].proposed == "25" and f.note is not None and "3" in f.note and "TPU" in f.note


def test_no_limited_by_note_when_slot1_imposes():
    f = one(run(snap(process={"outer_wall_speed": "200"}, filaments=[fil(1, "TPU"), fil(2, "PLA")])), "outer_wall_speed")
    assert f.changes[0].proposed == "25" and f.note is None


def test_layer_height_nozzle_ratio():
    f = one(run(snap(process={"layer_height": "0.2"})), "layer_height")
    assert f.changes[0].proposed == "0.12"
    f = one(run(snap(process={"layer_height": "0.1"}, printer={"nozzle_diameter": "0.6"})), "layer_height")
    assert f.changes[0].proposed == "0.12"   # min 0.2 × 0.6


def test_machine_cap():
    s = snap(process={"inner_wall_speed": "400"}, printer={"machine_max_speed_x": "100", "machine_max_speed_y": "150"})
    assert one(run(s, Level.STANDARD), "inner_wall_speed").changes[0].proposed == "100"


def test_acceleration_cap():
    s = snap(process={"outer_wall_acceleration": "9000"}, printer={"machine_max_acceleration_extruding": "1500"})
    assert one(run(s, Level.STANDARD), "outer_wall_acceleration").changes[0].proposed == "1500"


def test_percent_value_skips_rule():
    assert [f for f in run(snap(process={"outer_wall_speed": "50%"})) if f.key == "outer_wall_speed"] == []


def test_nil_value_skips_rule():
    assert [f for f in run(snap(process={"outer_wall_speed": "nil,200"})) if f.key == "outer_wall_speed"] == []


def test_filament_rule_per_slot():
    s = snap(filaments=[fil(1, "PLA"), fil(2, "PETG", fan="100")])
    f = one(run(s, Level.HQ), "fan_max_speed")
    assert f.corrections == [Correction(Target.FILAMENT, "fan_max_speed", "70", 2)]
    assert f.id == "fan_max_speed|filament|2|"


def test_ironing_in_standard_is_info_unchecked():
    f = one(run(snap(process={"ironing_type": "top"}), Level.STANDARD), "ironing_standard")
    assert f.severity == Severity.INFO and f.checked is False
    assert f.corrections == [Correction(Target.PROCESS, "ironing_type", "no ironing")]
    assert run(snap(process={"ironing_type": "top"}), Level.UHQ) == []


def test_object_override_has_no_checkbox():
    s = snap(objects=[obj("Vase", overrides={"outer_wall_speed": "200"})])
    f = one(run(s), "outer_wall_speed")
    assert f.corrections == [] and f.object_name == "Vase" and f.note
    assert f.id == "outer_wall_speed|process||Vase"


def test_disabled_rule_ignored():
    rs = load_ruleset({"profiles": {"pla": {"rules": {"outer_wall_speed": {"enabled": False}}}}})
    assert run(snap(process={"outer_wall_speed": "200"}), rs=rs) == []


def test_filament_conflict_is_info_without_fix():
    rs = load_ruleset({"profiles": {"petg": {"rules": {"fan_max_speed": {}}},
                                    "pla": {"rules": {"fan_max_speed": {"levels": {"hq": {"min": 80}}}}}}})
    # fan_max_speed est une règle filament : pas de fusion entre slots, donc pas de conflit
    s = snap(filaments=[fil(1, "PLA", fan="90"), fil(2, "PETG", fan="50")])
    assert run(s, Level.HQ, rs=rs) == []
    # conflit sur une règle process : vitesse min imposée par un calque PLA > max TPU
    rs2 = load_ruleset({"profiles": {"pla": {"rules": {"outer_wall_speed": {"levels": {"uhq": {"min": 40}}}}}}})
    f = one(run(snap(process={"outer_wall_speed": "60"}, filaments=[fil(1, "PLA"), fil(2, "TPU")]), rs=rs2),
            "outer_wall_speed")
    assert f.severity == Severity.INFO and f.corrections == []


def test_english_texts():
    f = one(run(snap(process={"outer_wall_speed": "200"}), lang="en"), "outer_wall_speed")
    assert f.title.startswith("Outer wall")


def test_rounding_stays_inside_range():
    fs = check_settings(snap(process={"layer_height": "0.1"}, printer={"nozzle_diameter": "0.25"}),
                        RS, Level.STANDARD, "fr")
    f = next(f for f in fs if f.key == "layer_height")
    assert f.changes[0].proposed == "0.13"


def test_fan_percentage_not_capped_by_axis_speed():
    fs = check_settings(snap(filaments=[fil(fan="30")], printer={"machine_max_speed_x": "50", "machine_max_speed_y": "50"}),
                        RS, Level.STANDARD, "fr")
    assert next(f for f in fs if f.key == "fan_max_speed").changes[0].proposed == "80"


def test_machine_cap_below_min_is_info_without_fix():
    import copy
    rs = copy.deepcopy(RS)
    rs.profiles["pla"].rules["outer_wall_speed"].levels["standard"] = {"min": 100, "max": 200}
    fs = check_settings(snap(process={"outer_wall_speed": "40"},
                             printer={"machine_max_speed_x": "80", "machine_max_speed_y": "80"}), rs, Level.STANDARD, "fr")
    f = next(f for f in fs if f.key == "outer_wall_speed")
    assert f.severity == Severity.INFO and not f.corrections


def test_setting_finding_has_one_change():
    f = one(run(snap(process={"outer_wall_speed": "200"})), "outer_wall_speed")
    assert f.changes == [Change("outer_wall_speed", "200", "60")]


def test_finding_has_no_redundant_current_proposed():
    f = one(run(snap(process={"outer_wall_speed": "200"})), "outer_wall_speed")
    assert not hasattr(f, "proposed") and not hasattr(f, "current")
