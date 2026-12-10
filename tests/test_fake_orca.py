def test_transaction_commit_updates_config(fake):
    import orca
    fake.set_process({"name": "P", "config": {"outer_wall_speed": "200"}})
    tx = orca.host.preset.process.begin_update()
    tx.set("outer_wall_speed", "60")
    res = tx.commit()
    assert orca.host.preset_bundle().full_config_value("outer_wall_speed") == "60"
    assert res.keys == ["outer_wall_speed"] and res.dirty is True


def test_fail_commit_flag(fake):
    import orca, pytest
    fake.set_process({"name": "P", "config": {"outer_wall_speed": "200"}})
    fake.fail_commit_for = {"process"}
    tx = orca.host.preset.process.begin_update()
    tx.set("outer_wall_speed", "60")
    with pytest.raises(ValueError):
        tx.commit()
    assert orca.host.preset_bundle().full_config_value("outer_wall_speed") == "200"


def test_fake_mirrors_real_api_strictness(fake):
    import orca, pytest
    fake.set_process({"name": "P", "config": {"outer_wall_speed": "200", "ironing_type": "no ironing"}})
    tx = orca.host.preset.process.begin_update()
    tx.set("not_a_key", "1")
    with pytest.raises(ValueError):
        tx.commit()
    tx = orca.host.preset.process.begin_update()
    tx.set("ironing_type", "sometimes")
    with pytest.raises(ValueError):
        tx.commit()
    tx = orca.host.preset.process.begin_update()
    tx.set("outer_wall_speed", "200")
    assert tx.commit().dirty is False          # valeur inchangée
    with pytest.raises(RuntimeError):
        tx.commit()
    with pytest.raises(IndexError):
        orca.host.preset.filament.begin_update(slot_number=3)


def test_fake_mesh_arrays_like_real(fake):
    import orca, numpy as np
    from meshes import cube
    m = orca.TriangleMesh(*cube())
    assert m.vertices().dtype == np.float32 and m.triangles().dtype == np.int32
    assert not m.vertices().flags.writeable


def test_fake_presets_hide_config_attribute(fake):
    import orca
    fake.set_process({"name": "P", "config": {"a": "1"}})
    assert not hasattr(orca.host.preset_bundle().current_process_preset(), "config")
