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
