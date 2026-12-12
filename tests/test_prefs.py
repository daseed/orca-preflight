import json
import os
from pathlib import Path

import pytest

from orca_preflight.prefs import Prefs
from orca_preflight.rules.loader import base_ruleset
from orca_preflight.types import Level

OV = {"profiles": {"pla": {"rules": {"outer_wall_speed": {"levels": {"hq": {"max": 100}}}}},
                   "petg": {"rules": {"fan_max_speed": {"severity": "info"}}}}}


def test_level_defaults_then_persists(tmp_path: Path):
    assert Prefs(str(tmp_path)).level() == Level.STANDARD
    Prefs(str(tmp_path)).set_level(Level.UHQ)
    assert Prefs(str(tmp_path)).level() == Level.UHQ


def test_save_overlay_roundtrip(tmp_path: Path):
    p = Prefs(str(tmp_path))
    assert p.overlay() == {}
    assert p.save_overlay(OV, base_ruleset()) == {}
    assert Prefs(str(tmp_path)).overlay() == OV
    assert not [f for f in os.listdir(tmp_path) if f.endswith(".tmp")]


def test_invalid_overlay_writes_nothing(tmp_path: Path):
    p = Prefs(str(tmp_path))
    p.save_overlay(OV, base_ruleset())
    bad = {"profiles": {"petg": {"rules": {"fan_max_speed": {"levels": {"hq": {"min": 90, "max": 20}}}}}}}
    errs = p.save_overlay(bad, base_ruleset())
    assert "petg/fan_max_speed/hq" in errs and Prefs(str(tmp_path)).overlay() == OV


def test_corrupt_json_falls_back_and_keeps_bak(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    (tmp_path / "prefs.json").write_text("{nope")
    (tmp_path / "overlay.json").write_text("[1,")
    p = Prefs(str(tmp_path))
    assert p.level() == Level.STANDARD and p.overlay() == {}
    assert (tmp_path / "prefs.json.bak").read_text() == "{nope"
    assert (tmp_path / "overlay.json.bak").exists() and "overlay.json" in capsys.readouterr().err


def test_unknown_level_value_defaults(tmp_path: Path):
    (tmp_path / "prefs.json").write_text(json.dumps({"level": "ultra"}))
    assert Prefs(str(tmp_path)).level() == Level.STANDARD


def test_reset_profile_keeps_others(tmp_path: Path):
    p = Prefs(str(tmp_path))
    p.save_overlay(OV, base_ruleset())
    p.reset_profile("pla")
    assert Prefs(str(tmp_path)).overlay() == {"profiles": {"petg": OV["profiles"]["petg"]}}
    p.reset_all()
    assert Prefs(str(tmp_path)).overlay() == {}


def test_missing_storage_dir_is_created(tmp_path: Path):
    d = tmp_path / "a" / "b"
    Prefs(str(d)).set_level(Level.HQ)
    assert Prefs(str(d)).level() == Level.HQ


def _version_dir(root: Path, version: str, files: dict[str, object] | None = None) -> Path:
    d = root / f"orca_preflight-{version}-py3-none-any"
    d.mkdir()
    for name, data in (files or {}).items():
        (d / name).write_text(json.dumps(data))
    return d


def test_new_version_inherits_latest_previous_settings(tmp_path: Path):
    _version_dir(tmp_path, "0.1.0", {"prefs.json": {"level": "hq"}, "overlay.json": {}})
    _version_dir(tmp_path, "0.1.10", {"prefs.json": {"level": "uhq"}, "overlay.json": OV})
    _version_dir(tmp_path, "0.1.5")  # dossier vide : ignoré
    new = _version_dir(tmp_path, "0.2.0")
    p = Prefs(str(new))
    assert p.level() == Level.UHQ and p.overlay() == OV
    assert (tmp_path / "orca_preflight-0.1.10-py3-none-any" / "overlay.json").exists()


def test_existing_settings_are_never_replaced(tmp_path: Path):
    _version_dir(tmp_path, "0.1.0", {"prefs.json": {"level": "uhq"}, "overlay.json": OV})
    new = _version_dir(tmp_path, "0.2.0", {"overlay.json": {}})
    p = Prefs(str(new))
    assert p.overlay() == {} and p.level() == Level.STANDARD


def test_newer_or_foreign_folders_are_not_inherited(tmp_path: Path):
    _version_dir(tmp_path, "0.3.0", {"prefs.json": {"level": "uhq"}})
    (tmp_path / "other_plugin-0.1.0-py3-none-any").mkdir()
    (tmp_path / "other_plugin-0.1.0-py3-none-any" / "prefs.json").write_text('{"level": "hq"}')
    new = _version_dir(tmp_path, "0.2.0")
    assert Prefs(str(new)).level() == Level.STANDARD
    assert not (new / "prefs.json").exists()


def test_storage_without_version_in_name_is_left_alone(tmp_path: Path):
    _version_dir(tmp_path, "0.1.0", {"prefs.json": {"level": "uhq"}})
    sub = tmp_path / "34c1321c-7d46-4c5a-a8e9-f6c78fa9898e"
    sub.mkdir()
    assert Prefs(str(sub)).level() == Level.STANDARD
