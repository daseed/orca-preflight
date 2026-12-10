"""Lanceur d'auto-test (scripts/orca_selftest.py) : parties testables sans Orca."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import orca_selftest as ost  # noqa: E402


def _touch(p: Path, text: str = "x") -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


def test_prepare_datadir_copies_only_whitelist(tmp_path: Path):
    src, dest = tmp_path / "src", tmp_path / "dest"
    _touch(src / "OrcaSlicer.conf")
    _touch(src / "user" / "a.json")
    _touch(src / "system" / "b.json")
    _touch(src / "python" / "packages" / "np.py")
    _touch(src / "plugins" / "libbambu_networking.dylib")
    _touch(src / "log" / "x.log")
    _touch(src / "orca_plugins" / "old" / "p.whl")
    ost.prepare_datadir(src, dest)
    assert (dest / "OrcaSlicer.conf").is_file()
    assert (dest / "user" / "a.json").is_file()
    assert (dest / "system" / "b.json").is_file()
    assert (dest / "python" / "packages" / "np.py").is_file()   # paquets des plugins (numpy)
    assert (dest / "plugins" / "libbambu_networking.dylib").is_file()   # sinon dialogue « plugin réseau »
    assert not (dest / "log").exists()
    assert not (dest / "orca_plugins" / "old").exists()
    assert (dest / "preflight_selftest").is_dir()


def test_prepare_datadir_tolerates_missing_parts(tmp_path: Path):
    ost.prepare_datadir(tmp_path / "vide", tmp_path / "dest")
    assert (tmp_path / "dest" / "preflight_selftest").is_dir()


def test_install_wheel_places_single_wheel(tmp_path: Path):
    whl = tmp_path / "orca_preflight-0.1.0-py3-none-any.whl"
    _touch(whl)
    data = tmp_path / "data"
    _touch(data / "orca_plugins" / "orca-preflight" / "ancien-0.0.1-py3-none-any.whl")
    ost.install_wheel(whl, data, capabilities=["Preflight"])
    assert [p.name for p in (data / "orca_plugins" / "orca-preflight").glob("*.whl")] == [whl.name]


def test_install_wheel_enables_plugin(tmp_path: Path):
    """Orca désactive un plugin local inconnu : l'état d'installation doit l'activer, threading compris."""
    import json
    whl = tmp_path / "p-0.1.0-py3-none-any.whl"
    _touch(whl)
    ost.install_wheel(whl, tmp_path / "data", "orca-preflight", capabilities=["Preflight"], version="0.1.0")
    st = json.loads((tmp_path / "data" / "orca_plugins" / "orca-preflight" / ".install_state.json").read_text())
    assert st["enabled"] is True
    assert st["capabilities"] == [{"Preflight": True}]
    assert st["permissions"]["threading"] is True
    assert st["installed_from"] == "local" and st["installed_version"] == "0.1.0"
    assert st["plugin_name"] == "orca-preflight"


class FakeProc:
    def __init__(self, code: int | None = None):
        self.code = code

    def poll(self) -> int | None:
        return self.code


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t

    def sleep(self, s: float) -> None:
        self.t += s


def test_wait_for_done(tmp_path: Path):
    res, hb = tmp_path / "result.json", tmp_path / "heartbeat"
    _touch(res, "{}")
    c = Clock()
    assert ost.wait_for(res, hb, FakeProc(), clock=c, sleep=c.sleep) == "done"


def test_wait_for_idle_without_heartbeat(tmp_path: Path):
    c = Clock()
    assert ost.wait_for(tmp_path / "r", tmp_path / "hb", FakeProc(), idle_s=60, total_s=300,
                        clock=c, sleep=c.sleep) == "idle"
    assert 60 <= c.t - 1000 < 70


def test_wait_for_total_with_fresh_heartbeat(tmp_path: Path):
    c = Clock()
    hb = tmp_path / "hb"
    def sleep(s: float) -> None:   # battement toujours frais
        c.sleep(s)
        _touch(hb)
    assert ost.wait_for(tmp_path / "r", hb, FakeProc(), idle_s=60, total_s=300,
                        clock=c, sleep=sleep, mtime=lambda p: c.t) == "total"


def test_wait_for_exited(tmp_path: Path):
    c = Clock()
    assert ost.wait_for(tmp_path / "r", tmp_path / "hb", FakeProc(0), clock=c, sleep=c.sleep) == "exited"


def test_log_excerpt_keeps_preflight_lines(tmp_path: Path):
    _touch(tmp_path / "log" / "python_1.log", "a\n[preflight] b\n[preflight-selftest] c\nd\n")
    assert ost.log_excerpt(tmp_path) == ["[preflight] b", "[preflight-selftest] c"]


def test_launch_command(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    calls: list[list[str]] = []

    class P:
        def __init__(self, args: list[str], **kw: object) -> None:
            calls.append(args)

    monkeypatch.setattr(ost.subprocess, "Popen", P)
    ost.launch("/bin/orca", tmp_path / "d", tmp_path / "m.stl")
    assert calls == [["/bin/orca", "--datadir", str(tmp_path / "d"), str(tmp_path / "m.stl")]]
