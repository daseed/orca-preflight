from __future__ import annotations

import builtins
from types import ModuleType
from typing import TYPE_CHECKING, Any

import numpy as np

import pytest

import orca
from conftest import load_fixture
from meshes import cube, fake_object, translation
from orca_preflight.rules.loader import load_ruleset
from orca_preflight.snapshot import take_snapshot, useful_keys
from orca_preflight.types import ObjectInfo, Snapshot

if TYPE_CHECKING:
    from orca_preflight.types import Triangles

RS = load_ruleset()


def snap() -> Snapshot:
    return take_snapshot(orca, RS)


def inst_tris(o: ObjectInfo) -> list[Triangles]:
    """Triangles de chaque instance de l'objet (numpy présent)."""
    assert o.triangles is not None
    return o.triangles


def test_useful_keys_cover_rules_and_model():
    k = useful_keys(RS)
    assert {"layer_height", "outer_wall_speed", "fan_max_speed", "ironing_type", "enable_support",
            "brim_type", "brim_width", "support_type", "nozzle_diameter", "support_threshold_angle"} <= k
    # conditions des règles de profil et réglages d'épaisseur des couches pleines
    assert {"spiral_mode", "curr_bed_type", "top_shell_thickness", "bottom_shell_thickness"} <= k


def test_reads_process_values_as_strings(x1c: orca.State):
    s = snap()
    assert s.process["layer_height"] == "0.2"
    assert s.process["outer_wall_speed"] == "200,350"
    assert s.printer["nozzle_diameter"] == "0.4"
    assert s.process_name == "0.20mm Standard @BBL X1C"


def test_system_preset_selected_gives_no_system_config(x1c: orca.State):
    s = snap()
    assert s.process_system is None and s.filaments[0].system_config is None


def test_system_chain_resolved(x1c: orca.State):
    x1c.set_filaments([{"name": "Mon PLA", "config": {**load_fixture("Bambu_PLA_Basic_BBL_X1C")["config"],
                                                     "inherits": "Bambu PLA Basic @BBL X1C", "fan_max_speed": "30"}}])
    f = snap().filaments[0]
    assert f.system_config is not None and f.system_config["fan_max_speed"] == "100"
    assert f.config["fan_max_speed"] == "30"
    assert f.chain_names == ["Mon PLA", "Bambu PLA Basic @BBL X1C"]
    assert f.filament_type == "PLA" and f.vendor == "Bambu Lab"


def test_broken_chain_gives_none(x1c: orca.State):
    x1c.set_filaments([{"name": "Orphelin", "config": {"inherits": "Disparu", "filament_type": "PLA"}}])
    f = snap().filaments[0]
    assert f.system_config is None and f.chain_names == ["Orphelin", "Disparu"]


def test_chain_loop_does_not_hang(x1c: orca.State):
    x1c.add_preset("filaments", {"name": "B", "config": {"inherits": "A"}})
    x1c.set_filaments([{"name": "A", "config": {"inherits": "B", "filament_type": "PLA"}}])
    assert snap().filaments[0].system_config is None


def test_no_object_uses_slot_1(x1c: orca.State):
    assert [f.slot for f in snap().filaments] == [1]


def test_used_slots_from_volumes(x1c: orca.State):
    x1c.set_filaments([load_fixture("Bambu_PLA_Basic_BBL_X1C"), load_fixture("Bambu_PETG_HF_BBL_X1C")])
    x1c.set_objects([fake_object("a", extruder=0, config={"extruder": "2"})])
    s = snap()
    assert [f.slot for f in s.filaments] == [2] and s.filaments[0].filament_type == "PETG"
    assert s.objects[0].slots == {2}


def test_slot_out_of_range_ignored(x1c: orca.State):
    x1c.set_objects([fake_object("a", extruder=4)])
    assert snap().filaments == []


def test_world_triangles_apply_instance_matrix(x1c: orca.State):
    x1c.set_objects([fake_object("cube", mesh=cube(10), instance_matrix=translation(dz=5))])
    tris = inst_tris(snap().objects[0])[0]
    assert tris.shape == (12, 3, 3)
    assert tris[..., 2].min() == pytest.approx(5.0) and tris[..., 2].max() == pytest.approx(15.0)


def test_non_printable_instance_skipped(x1c: orca.State):
    x1c.set_objects([fake_object("off", printable=False)])
    assert snap().objects == []


def test_object_overrides_and_flags(x1c: orca.State):
    enforcer = orca.ModelVolume(orca.TriangleMesh(*cube(2)), kind="enforcer")
    x1c.set_objects([fake_object("o", config={"enable_support": "1", "some_unrelated": "x"},
                                 support_painted=True, extra_volumes=[enforcer])])
    o = snap().objects[0]
    assert o.overrides == {"enable_support": "1"}
    assert o.support_painted and o.has_support_enforcer
    assert inst_tris(o)[0].shape == (12, 3, 3)   # l'enforcer n'est pas une partie du modèle


def test_numpy_missing(x1c: orca.State, monkeypatch: pytest.MonkeyPatch):
    x1c.set_objects([fake_object("o")])
    real_import = builtins.__import__

    def no_numpy(name: str, *a: Any, **k: Any) -> ModuleType:
        if name == "numpy":
            raise ImportError("no numpy")
        return real_import(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", no_numpy)
    s = snap()
    assert s.numpy_available is False and s.objects[0].triangles is None


def test_fingerprint_changes_when_value_changes(x1c: orca.State):
    a = snap().fingerprint
    assert snap().fingerprint == a
    x1c.selected_process().config_data["outer_wall_speed"] = "60"
    assert snap().fingerprint != a


def test_fingerprint_changes_when_object_moves(x1c: orca.State):
    x1c.set_objects([fake_object("o")])
    a = snap().fingerprint
    x1c.set_objects([fake_object("o", instance_matrix=translation(dx=30))])
    assert snap().fingerprint != a


# ---- correctifs relecture 2 (fidélité à l'API réelle)
def test_quoted_vendor_is_unescaped(x1c: orca.State):
    x1c.set_filaments([{"name": "F", "config": {"filament_type": "PLA", "filament_vendor": '"Bambu Lab"'}}])
    f = snap().filaments[0]
    assert f.vendor == "Bambu Lab" and f.filament_type == "PLA"


def test_object_outside_bed_still_analysed(x1c: orca.State):
    x1c.set_objects([fake_object("dehors", inside=False)])
    assert [o.name for o in snap().objects] == ["dehors"]


def test_none_filament_slot_is_skipped(x1c: orca.State):
    x1c.set_filaments([load_fixture("Bambu_PLA_Basic_BBL_X1C"), None])
    x1c.set_objects([fake_object("a", extruder=1), fake_object("b", extruder=2)])
    assert [f.slot for f in snap().filaments] == [1]


def test_feature_filament_slots_counted(x1c: orca.State):
    x1c.set_filaments([load_fixture("Bambu_PLA_Basic_BBL_X1C"), load_fixture("Bambu_TPU_95A_BBL_X1C")])
    x1c.selected_process().config_data["support_filament"] = "2"
    x1c.set_objects([fake_object("a", extruder=1)])
    assert [f.slot for f in snap().filaments] == [1, 2]


def test_object_feature_filament_override_counted(x1c: orca.State):
    x1c.set_filaments([load_fixture("Bambu_PLA_Basic_BBL_X1C"), load_fixture("Bambu_TPU_95A_BBL_X1C")])
    x1c.set_objects([fake_object("a", extruder=1, config={"outer_wall_filament_id": "2"})])
    assert snap().objects[0].slots == {1, 2}


def test_mm_painted_uses_all_slots(x1c: orca.State):
    x1c.set_filaments([load_fixture("Bambu_PLA_Basic_BBL_X1C"), load_fixture("Bambu_PETG_HF_BBL_X1C")])
    x1c.set_objects([fake_object("a", extruder=1, mm_painted=True)])
    assert [f.slot for f in snap().filaments] == [1, 2]


def test_modifier_overrides_are_seen(x1c: orca.State):
    mod = orca.ModelVolume(orca.TriangleMesh(*cube(2)), kind="modifier", config={"outer_wall_speed": "300"})
    x1c.set_objects([fake_object("o", extra_volumes=[mod])])
    o = snap().objects[0]
    assert o.overrides["outer_wall_speed"] == "300" and inst_tris(o)[0].shape == (12, 3, 3)


def test_chain_names_continue_past_system_ancestor(x1c: orca.State):
    x1c.add_preset("filaments", {"name": "Generic PLA Silk", "is_system": True,
                                 "config": {"inherits": "fdm_filament_pla_silk", "filament_type": "PLA"}})
    x1c.set_filaments([{"name": "Mien", "config": {"inherits": "Generic PLA Silk", "filament_type": "PLA"}}])
    assert snap().filaments[0].chain_names == ["Mien", "Generic PLA Silk", "fdm_filament_pla_silk"]


def test_fingerprint_covers_printer_and_overrides(x1c: orca.State):
    x1c.set_objects([fake_object("o")])
    a = snap().fingerprint
    x1c.selected_printer().config_data["nozzle_diameter"] = "0.6"
    b = snap().fingerprint
    assert a != b
    x1c.set_objects([fake_object("o", config={"enable_support": "1"})])
    assert snap().fingerprint != b


def test_mirrored_instance_keeps_outward_normals(x1c: orca.State):
    from orca_preflight.checks import geometry
    mirror = np.diag([-1.0, 1.0, 1.0, 1.0])
    x1c.set_objects([fake_object("m", mesh=cube(10), instance_matrix=mirror)])
    assert geometry.contact_area(inst_tris(snap().objects[0])[0], 0.1) == pytest.approx(100.0)


def test_each_instance_kept_separately(x1c: orca.State):
    v, t = cube(10)
    insts = [orca.ModelInstance(translation(dx=0)), orca.ModelInstance(translation(dx=50))]
    x1c.set_objects([orca.ModelObject("two", [orca.ModelVolume(orca.TriangleMesh(v, t))], insts)])
    tris = inst_tris(snap().objects[0])
    assert len(tris) == 2 and tris[1][..., 0].min() == pytest.approx(50.0)


def test_unsaved_filament_edit_is_read(x1c: orca.State):
    # Orca relit current_filament_presets() par nom (version sauvegardée) : la copie éditée doit primer.
    saved = x1c.filament(1)
    x1c.edited["filaments"] = orca.Preset(saved.name, {**saved.config_data, "fan_max_speed": "999"}, saved.is_system)
    f = snap().filaments[0]
    assert f.config["fan_max_speed"] == "999"


def test_edited_copy_of_another_filament_is_ignored(x1c: orca.State):
    x1c.edited["filaments"] = orca.Preset("Autre filament", {"fan_max_speed": "999"})
    assert snap().filaments[0].config.get("fan_max_speed") != "999"


# ------------------------------------------------------------------ filaments qui comptent (parois, support)
def _two(x1c: orca.State, third: bool = False) -> None:
    fs = [load_fixture("Bambu_PLA_Basic_BBL_X1C"), load_fixture("Bambu_TPU_95A_BBL_X1C")]
    x1c.set_filaments(fs + ([load_fixture("Bambu_PETG_HF_BBL_X1C")] if third else []))


def test_wall_slot_is_outer_wall_filament_or_part_extruder(x1c: orca.State):
    _two(x1c)
    x1c.set_objects([fake_object("a", extruder=1)])
    assert snap().wall_slots == {1}
    x1c.set_objects([fake_object("a", extruder=1, config={"outer_wall_filament_id": "2"})])
    s = snap()
    assert s.wall_slots == {2} and s.objects[0].wall_slots == {2}


def test_support_interface_slot(x1c: orca.State):
    _two(x1c)
    x1c.selected_process().config_data["support_interface_filament"] = "2"
    x1c.set_objects([fake_object("a", extruder=1)])
    s = snap()
    assert s.support_slots == {2} and s.wall_slots == {1}


def test_painted_object_counts_all_slots(x1c: orca.State):
    _two(x1c, third=True)
    x1c.set_objects([fake_object("a", extruder=1, mm_painted=True)])
    assert snap().wall_slots == {1, 2, 3}


def test_counting_slots_without_objects(x1c: orca.State):
    _two(x1c)
    assert snap().wall_slots == {1}
    x1c.selected_process().config_data["outer_wall_filament_id"] = "2"
    assert snap().wall_slots == {2}
