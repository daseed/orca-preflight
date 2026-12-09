import builtins

import pytest

import orca
from conftest import load_fixture
from meshes import cube, fake_object, translation
from orca_preflight.rules.loader import load_ruleset
from orca_preflight.snapshot import take_snapshot, useful_keys

RS = load_ruleset()


def snap():
    return take_snapshot(orca, RS)


def test_useful_keys_cover_rules_and_model():
    k = useful_keys(RS)
    assert {"layer_height", "outer_wall_speed", "fan_max_speed", "ironing_type", "enable_support",
            "brim_type", "brim_width", "support_type", "nozzle_diameter", "support_threshold_angle"} <= k


def test_reads_process_values_as_strings(x1c):
    s = snap()
    assert s.process["layer_height"] == "0.2"
    assert s.process["outer_wall_speed"] == "200,350"
    assert s.printer["nozzle_diameter"] == "0.4"
    assert s.process_name == "0.20mm Standard @BBL X1C"


def test_system_preset_selected_gives_no_system_config(x1c):
    s = snap()
    assert s.process_system is None and s.filaments[0].system_config is None


def test_system_chain_resolved(x1c):
    x1c.set_filaments([{"name": "Mon PLA", "config": {**load_fixture("Bambu_PLA_Basic_BBL_X1C")["config"],
                                                     "inherits": "Bambu PLA Basic @BBL X1C", "fan_max_speed": "30"}}])
    f = snap().filaments[0]
    assert f.system_config["fan_max_speed"] == "100"
    assert f.config["fan_max_speed"] == "30"
    assert f.chain_names == ["Mon PLA", "Bambu PLA Basic @BBL X1C"]
    assert f.filament_type == "PLA" and f.vendor == "Bambu Lab"


def test_broken_chain_gives_none(x1c):
    x1c.set_filaments([{"name": "Orphelin", "config": {"inherits": "Disparu", "filament_type": "PLA"}}])
    f = snap().filaments[0]
    assert f.system_config is None and f.chain_names == ["Orphelin", "Disparu"]


def test_chain_loop_does_not_hang(x1c):
    x1c.add_preset("filaments", {"name": "B", "config": {"inherits": "A"}})
    x1c.set_filaments([{"name": "A", "config": {"inherits": "B", "filament_type": "PLA"}}])
    assert snap().filaments[0].system_config is None


def test_no_object_uses_slot_1(x1c):
    assert [f.slot for f in snap().filaments] == [1]


def test_used_slots_from_volumes(x1c):
    x1c.set_filaments([load_fixture("Bambu_PLA_Basic_BBL_X1C"), load_fixture("Bambu_PETG_HF_BBL_X1C")])
    x1c.set_objects([fake_object("a", extruder=0, config={"extruder": "2"})])
    s = snap()
    assert [f.slot for f in s.filaments] == [2] and s.filaments[0].filament_type == "PETG"
    assert s.objects[0].slots == {2}


def test_slot_out_of_range_ignored(x1c):
    x1c.set_objects([fake_object("a", extruder=4)])
    assert snap().filaments == []


def test_world_triangles_apply_instance_matrix(x1c):
    x1c.set_objects([fake_object("cube", mesh=cube(10), instance_matrix=translation(dz=5))])
    tris = snap().objects[0].triangles
    assert tris.shape == (12, 3, 3)
    assert tris[..., 2].min() == pytest.approx(5.0) and tris[..., 2].max() == pytest.approx(15.0)


def test_non_printable_instance_skipped(x1c):
    x1c.set_objects([fake_object("off", printable=False)])
    assert snap().objects == []


def test_object_overrides_and_flags(x1c):
    enforcer = orca.ModelVolume(orca.TriangleMesh(*cube(2)), kind="enforcer")
    x1c.set_objects([fake_object("o", config={"enable_support": "1", "some_unrelated": "x"},
                                 support_painted=True, extra_volumes=[enforcer])])
    o = snap().objects[0]
    assert o.overrides == {"enable_support": "1"}
    assert o.support_painted and o.has_support_enforcer
    assert o.triangles.shape == (12, 3, 3)   # l'enforcer n'est pas une partie du modèle


def test_numpy_missing(x1c, monkeypatch):
    x1c.set_objects([fake_object("o")])
    real_import = builtins.__import__

    def no_numpy(name, *a, **k):
        if name == "numpy":
            raise ImportError("no numpy")
        return real_import(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", no_numpy)
    s = snap()
    assert s.numpy_available is False and s.objects[0].triangles is None


def test_fingerprint_changes_when_value_changes(x1c):
    a = snap().fingerprint
    assert snap().fingerprint == a
    x1c.process.config["outer_wall_speed"] = "60"
    assert snap().fingerprint != a


def test_fingerprint_changes_when_object_moves(x1c):
    x1c.set_objects([fake_object("o")])
    a = snap().fingerprint
    x1c.set_objects([fake_object("o", instance_matrix=translation(dx=30))])
    assert snap().fingerprint != a
