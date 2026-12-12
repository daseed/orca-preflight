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


# --- Paramètres ajoutés (branche new_parameters) ---

GOOD = {"wall_loops": "2", "top_shell_layers": "5", "top_shell_thickness": "0", "bottom_shell_layers": "5",
        "bottom_shell_thickness": "0", "spiral_mode": "0", "initial_layer_speed": "50", "seam_position": "aligned",
        "curr_bed_type": "Textured PEI Plate"}


def test_new_parameters_compliant():
    s = snap(process=GOOD, filaments=[fil(1, "PLA", nozzle_temperature="220", textured_plate_temp="55")])
    assert [f.rule_id for f in run(s)] == []


def test_single_wall_flagged_but_not_in_vase_mode():
    f = one(run(snap(process={**GOOD, "wall_loops": "1"})), "wall_loops")
    assert f.changes[0].proposed == "2" and f.corrections == [Correction(Target.PROCESS, "wall_loops", "2")]
    assert [x for x in run(snap(process={**GOOD, "wall_loops": "1", "spiral_mode": "1"})) if x.rule_id == "wall_loops"] == []


def test_condition_on_missing_key_skips_rule():
    p = {k: v for k, v in GOOD.items() if k != "spiral_mode"}
    assert [x for x in run(snap(process={**p, "wall_loops": "1"})) if x.rule_id == "wall_loops"] == []


def test_top_shell_counts_layers_and_thickness():
    # 3 × 0.12 = 0.36 mm < 0.6 → 5 couches proposées
    f = one(run(snap(process={**GOOD, "top_shell_layers": "3"})), "top_shell")
    assert (f.changes[0].current, f.changes[0].proposed) == ("3", "5")
    # même nombre de couches, mais l'épaisseur minimale d'Orca (0.6 mm) impose déjà 5 couches : rien à dire
    assert [x for x in run(snap(process={**GOOD, "top_shell_layers": "3", "top_shell_thickness": "0.6"}))
            if x.rule_id == "top_shell"] == []


def test_bottom_shell_counts_layers():
    f = one(run(snap(process={**GOOD, "bottom_shell_layers": "2"})), "bottom_shell")
    assert (f.changes[0].current, f.changes[0].proposed) == ("2", "3")
    # 2 couches, mais l'épaisseur minimale (0.5 mm à 0.12 mm) en impose 5 : rien à dire
    assert [x for x in run(snap(process={**GOOD, "bottom_shell_layers": "2", "bottom_shell_thickness": "0.5"}))
            if x.rule_id == "bottom_shell"] == []


def test_shell_object_override_not_fixable():
    o = obj("cube", overrides={"top_shell_layers": "1"})
    f = one(run(snap(process=GOOD, objects=[o])), "top_shell")
    assert f.object_name == "cube" and f.corrections == [] and f.note


def test_initial_layer_speed_and_random_seam():
    fs = run(snap(process={**GOOD, "initial_layer_speed": "120", "seam_position": "random"}), Level.HQ)
    assert one(fs, "initial_layer_speed").changes[0].proposed == "60"
    assert one(fs, "seam_random").changes[0].proposed == "aligned"
    assert [f for f in run(snap(process={**GOOD, "seam_position": "random"}), Level.STANDARD)
            if f.rule_id == "seam_random"] == []


def test_nozzle_temperature_per_material():
    f = one(run(snap(process=GOOD, filaments=[fil(1, "PETG", fan="50", nozzle_temperature="200")])),
            "nozzle_temperature")
    assert f.changes[0].proposed == "220" and f.slot == 1 and f.corrections[0].target == Target.FILAMENT
    assert one(run(snap(process=GOOD, filaments=[fil(1, "PLA", nozzle_temperature="250")])),
               "nozzle_temperature").changes[0].proposed == "245"
    # le PLA Silk tolère une buse plus chaude
    assert [f for f in run(snap(process=GOOD, filaments=[fil(1, "SILK", nozzle_temperature="250")]))
            if f.rule_id == "nozzle_temperature"] == []


def test_bed_temperature_follows_selected_plate():
    abs_ = fil(1, "ABS", fan="30", textured_plate_temp="60", hot_plate_temp="100")
    f = one(run(snap(process=GOOD, filaments=[abs_])), "bed_temp_textured_pei")
    assert f.key == "textured_plate_temp" and f.changes[0].proposed == "80"
    assert [x for x in run(snap(process=GOOD, filaments=[abs_])) if x.rule_id == "bed_temp_smooth_pei"] == []
    smooth = run(snap(process={**GOOD, "curr_bed_type": "High Temp Plate"}, filaments=[abs_]))
    assert [x.rule_id for x in smooth if x.rule_id.startswith("bed_temp")] == []


# ------------------------------------------------------------------ règles perso, pourcentages, listes
from orca_preflight.rules.loader import Rule  # noqa: E402

ALL = {"standard": {}, "hq": {}, "uhq": {}}


def _with(rule: Rule, profile: str = "pla") -> RuleSet:
    rs = load_ruleset()
    rs.profiles[profile].rules[rule.id] = rule
    return rs


def _rule(rid: str, key: str, kind: str, bounds: dict[str, object], target: Target = Target.PROCESS,
          **kw: object) -> Rule:
    return Rule(id=rid, target=target, key=key, kind=kind, levels={lv: dict(bounds) for lv in ALL},
                severity=Severity.ADVISED, **kw)  # type: ignore[arg-type]


def test_percent_rule_proposes_percent():
    rs = _with(_rule("custom:sparse_infill_density", "sparse_infill_density", "range", {"max": 20}, percent=True))
    f = one(run(snap(process={"sparse_infill_density": "30%"}), rs=rs), "custom:sparse_infill_density")
    assert f.changes[0].proposed == "20%"
    assert f.corrections == [Correction(Target.PROCESS, "sparse_infill_density", "20%")]
    assert [x for x in run(snap(process={"sparse_infill_density": "15%"}), rs=rs) if x.rule_id.startswith("custom")] == []


def test_enum_expect_process():
    rs = _with(_rule("custom:seam_position", "seam_position", "enum_expect", {"expect": "aligned"}))
    f = one(run(snap(process={"seam_position": "nearest"}), rs=rs), "custom:seam_position")
    assert f.changes[0].proposed == "aligned"
    assert [x for x in run(snap(process={"seam_position": "aligned"}), rs=rs) if x.rule_id.startswith("custom")] == []


def test_enum_expect_filament():
    rs = _with(_rule("custom:enable_pressure_advance", "enable_pressure_advance", "enum_expect", {"expect": "1"},
                     target=Target.FILAMENT))
    f = one(run(snap(filaments=[fil(1, "PLA", enable_pressure_advance="0")]), rs=rs), "custom:enable_pressure_advance")
    assert f.slot == 1 and f.corrections == [Correction(Target.FILAMENT, "enable_pressure_advance", "1", 1)]


def test_enum_avoid_filament():
    rs = _with(_rule("custom:enable_pressure_advance", "enable_pressure_advance", "enum_avoid",
                     {"avoid": ["0"], "propose": "1"}, target=Target.FILAMENT))
    f = one(run(snap(filaments=[fil(1, "PLA", enable_pressure_advance="0")]), rs=rs), "custom:enable_pressure_advance")
    assert f.changes[0].proposed == "1"
    assert run(snap(filaments=[fil(1, "PLA", enable_pressure_advance="1")]), rs=rs) == []


def test_custom_finding_flag_and_text():
    rs = _with(_rule("custom:sparse_infill_speed", "sparse_infill_speed", "range", {"max": 100}, custom=True))
    f = one(run(snap(process={"sparse_infill_speed": "270"}), rs=rs), "custom:sparse_infill_speed")
    assert f.custom and f.title == "Remplissage (Vitesse › Autres couches)"
    assert f.reason and f.reason != "custom_reason_range"
    builtin = one(run(snap(process={"outer_wall_speed": "200"})), "outer_wall_speed")
    assert not builtin.custom


def test_custom_rule_missing_key_silent():
    rs = _with(_rule("custom:not_a_setting", "not_a_setting", "range", {"max": 1}, custom=True))
    assert run(snap(), rs=rs) == []


# ------------------------------------------------------------------ filaments qui comptent
def test_support_interface_filament_ignored():
    s = snap(process={"outer_wall_speed": "60"}, filaments=[fil(1, "PLA"), fil(2, "TPU")], wall_slots={1},
             support_slots={2})
    assert [f for f in run(s) if f.key == "outer_wall_speed"] == []


def test_two_wall_filaments_strictest():
    s = snap(process={"outer_wall_speed": "60"}, filaments=[fil(1, "PLA"), fil(3, "TPU")], wall_slots={1, 3})
    f = one(run(s), "outer_wall_speed")
    assert f.changes[0].proposed == "25" and f.note is not None and "3" in f.note


def test_support_page_rule_follows_support_filament():
    rs = _with(_rule("custom:support_top_z_distance", "support_top_z_distance", "range", {"max": 0.1}, decimals=2),
               profile="petg")
    s = snap(process={"support_top_z_distance": "0.2"}, filaments=[fil(1, "PLA"), fil(2, "PETG")], wall_slots={1},
             support_slots={2})
    assert one(run(s, rs=rs), "custom:support_top_z_distance").changes[0].proposed == "0.1"
    s2 = snap(process={"support_top_z_distance": "0.2"}, filaments=[fil(1, "PLA"), fil(2, "PETG")], wall_slots={1})
    assert [f for f in run(s2, rs=rs) if f.rule_id.startswith("custom")] == []   # pas de support dédié : le PLA


def test_incompatible_expectations_info_only():
    rs = _with(_rule("custom:seam_position", "seam_position", "enum_expect", {"expect": "aligned"}))
    rs.profiles["petg"].rules["custom:seam_position"] = _rule("custom:seam_position", "seam_position", "enum_expect",
                                                             {"expect": "back"})
    s = snap(process={"seam_position": "nearest"}, filaments=[fil(1, "PLA"), fil(2, "PETG")], wall_slots={1, 2})
    f = one(run(s, rs=rs), "custom:seam_position")
    assert f.severity == Severity.INFO and f.corrections == [] and f.note
