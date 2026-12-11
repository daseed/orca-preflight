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


def test_launch_command_without_model(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Sans modèle : il est ouvert une fois le plugin chargé (sinon ObjectAdded part avant qu'il écoute)."""
    calls: list[list[str]] = []

    class P:
        def __init__(self, args: list[str], **kw: object) -> None:
            calls.append(args)

    monkeypatch.setattr(ost.subprocess, "Popen", P)
    ost.launch("/bin/orca", tmp_path / "d")
    assert calls == [["/bin/orca", "--datadir", str(tmp_path / "d")]]


def test_open_model_uses_app_bundle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    calls: list[list[str]] = []

    def run(args: list[str], **kw: object) -> None:
        calls.append(args)

    monkeypatch.setattr(ost.subprocess, "run", run)
    ost.open_model("/Applications/OrcaSlicer.app/Contents/MacOS/OrcaSlicer", tmp_path / "m.stl")
    assert calls == [["open", "-a", "/Applications/OrcaSlicer.app", str(tmp_path / "m.stl")]]


def test_wait_file_ok_and_timeout(tmp_path: Path):
    c = Clock()
    assert ost.wait_file(tmp_path / "loaded", FakeProc(), 30, clock=c, sleep=c.sleep) is False
    _touch(tmp_path / "loaded")
    assert ost.wait_file(tmp_path / "loaded", FakeProc(), 30, clock=c, sleep=c.sleep) is True
    assert ost.wait_file(tmp_path / "absent", FakeProc(0), 30, clock=c, sleep=c.sleep) is False


SCEN_DIR = Path(__file__).resolve().parent / "orca_selftest" / "scenarios"


def test_all_scenarios_files_load():
    from orca_preflight.selftest.scenario import scenario_from_file
    files = sorted(SCEN_DIR.glob("*.json"))
    assert files
    for f in files:
        sc = scenario_from_file(f)
        assert (Path(__file__).resolve().parents[1] / sc.model).name == Path(sc.model).name


def test_main_refuses_when_orca_running(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]):
    monkeypatch.setattr(ost, "orca_running", lambda: True)

    def no_launch(*a: object) -> None:
        raise AssertionError("ne doit pas lancer Orca")

    monkeypatch.setattr(ost, "launch", no_launch)
    assert ost.main([]) == 3
    assert "fermez OrcaSlicer" in capsys.readouterr().out


def test_main_idle_turns_cases_into_check(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    scen = tmp_path / "s.json"
    scen.write_text('{"model": "test-models/x.stl", "cases": [{"id": "A1", "level": "hq"}, {"id": "A2", "level": "hq"}]}')
    whl = tmp_path / "orca_preflight-0.1.0-py3-none-any.whl"
    _touch(whl)
    monkeypatch.setattr(ost, "USER_DATADIR", tmp_path / "user-data")
    monkeypatch.setattr(ost, "orca_running", lambda: False)
    def build_wheel(outdir: Path, selftest: bool) -> Path:
        return whl

    def launch(binary: str, datadir: Path) -> FakeProc:
        return FakeProc()

    def wait_file(path: Path, proc: object, timeout_s: float) -> bool:
        return True

    def open_model(binary: str, model: Path) -> None:
        return None

    def wait_for(*a: object, **k: object) -> str:
        return "idle"

    def screenshot(dest: Path) -> None:
        return None

    def stop(proc: object) -> None:
        return None

    for name, fn in [("build_wheel", build_wheel), ("launch", launch), ("wait_for", wait_for),
                     ("wait_file", wait_file), ("open_model", open_model), ("find_model", _found),
                     ("screenshot", screenshot), ("stop", stop)]:
        monkeypatch.setattr(ost, name, fn)
    monkeypatch.setattr(ost.tempfile, "gettempdir", lambda: str(tmp_path / "tmp"))
    out = tmp_path / "out"
    assert ost.main([str(scen), "--out", str(out)]) == 2
    report = (out / "report.md").read_text()
    assert "A1" in report and "A2" in report and "Orca bloqué" in report
    (work,) = (tmp_path / "tmp" / "orca-selftest").iterdir()
    assert (work / "data-s" / "preflight_selftest" / "scenario.json").is_file()
    assert (work / "data-s" / "orca_plugins" / "orca-preflight" / ".install_state.json").is_file()


def test_main_plugin_never_loaded_is_check(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    scen = tmp_path / "s.json"
    scen.write_text('{"model": "test-models/x.stl", "cases": [{"id": "A1", "level": "hq"}]}')
    whl = tmp_path / "orca_preflight-0.1.0-py3-none-any.whl"
    _touch(whl)
    opened: list[Path] = []

    def build_wheel(outdir: Path, selftest: bool) -> Path:
        return whl

    def launch(binary: str, datadir: Path) -> FakeProc:
        return FakeProc()

    def wait_file(path: Path, proc: object, timeout_s: float) -> bool:
        return False

    def open_model(binary: str, model: Path) -> None:
        opened.append(model)

    def nothing(*a: object, **k: object) -> None:
        return None

    monkeypatch.setattr(ost, "USER_DATADIR", tmp_path / "user-data")
    monkeypatch.setattr(ost, "orca_running", lambda: False)
    for name, fn in [("build_wheel", build_wheel), ("launch", launch), ("wait_file", wait_file),
                     ("open_model", open_model), ("screenshot", nothing), ("stop", nothing),
                     ("find_model", _found)]:
        monkeypatch.setattr(ost, name, fn)
    assert ost.main([str(scen), "--out", str(tmp_path / "out")]) == 2
    assert opened == []
    assert "plugin non chargé" in (tmp_path / "out" / "report.md").read_text()


def test_scenario_without_cases_does_not_launch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    scen = tmp_path / "s.json"
    scen.write_text('{"model": "test-models/x.stl", "cases": [], "manual": ["C1 : à la main"]}')

    def no_launch(*a: object) -> None:
        raise AssertionError("ne doit pas lancer Orca")

    monkeypatch.setattr(ost, "launch", no_launch)
    outcomes, manual = ost.run_scenario(scen, tmp_path / "out", tmp_path / "absent.whl", "/bin/orca", "0.1.0")
    assert outcomes == [] and manual == ["C1 : à la main"]


# --------------------------------------------------------------------------- corrections après relecture
def test_prepare_datadir_clears_previous_run(tmp_path: Path):
    """I-4 : un --out réutilisé ne doit pas resservir l'ancien result.json ni imbriquer user/user."""
    src, dest = tmp_path / "src", tmp_path / "dest"
    _touch(src / "user" / "a.json")
    _touch(dest / "preflight_selftest" / "result.json", "{}")
    _touch(dest / "preflight_selftest" / "loaded")
    _touch(dest / "user" / "a.json")
    ost.prepare_datadir(src, dest)
    assert not (dest / "preflight_selftest" / "result.json").exists()
    assert not (dest / "preflight_selftest" / "loaded").exists()
    assert not (dest / "user" / "user").exists()


_ORCA_LANGUAGE = ost.orca_language   # avant la fixture qui la remplace


@pytest.fixture(autouse=True)
def _orca_in_french(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(ost, "orca_language", lambda datadir: "fr")


def _found(model: str) -> Path:
    return Path("/models") / model


def _patch_run(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, **over: object) -> list[str]:
    """Lanceur sans Orca ; renvoie le journal des appels."""
    calls: list[str] = []
    whl = tmp_path / "orca_preflight-0.1.0-py3-none-any.whl"
    _touch(whl)

    def launch(binary: str, datadir: Path) -> FakeProc:
        calls.append("launch")
        return FakeProc()

    def wait_file(path: Path, proc: object, timeout_s: float) -> bool:
        return True

    def open_model(binary: str, model: Path) -> None:
        calls.append("open")

    def stop(proc: object) -> None:
        calls.append("stop")

    def nothing(*a: object, **k: object) -> None:
        return None

    def no_pids() -> list[int]:
        return []

    def not_running() -> bool:
        return False

    def idle(*a: object, **k: object) -> str:
        return "idle"

    defaults: dict[str, object] = {"launch": launch, "wait_file": wait_file, "open_model": open_model, "stop": stop,
                                   "screenshot": nothing, "orca_pids": no_pids, "orca_running": not_running,
                                   "wait_for": idle, "find_model": _found}
    defaults.update(over)
    monkeypatch.setattr(ost, "USER_DATADIR", tmp_path / "user-data")
    for name, fn in defaults.items():
        monkeypatch.setattr(ost, name, fn)
    return calls


def _one_case(tmp_path: Path) -> Path:
    scen = tmp_path / "s.json"
    scen.write_text('{"model": "test-models/x.stl", "cases": [{"id": "A1", "level": "hq"}]}')
    return scen


def test_orca_opened_between_files_is_check_without_launch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """I-5 : Orca ouvert par l'utilisateur entre deux fichiers : ne rien lancer, ne rien tuer."""
    calls = _patch_run(monkeypatch, tmp_path, orca_running=lambda: True)
    outcomes, _ = ost.run_scenario(_one_case(tmp_path), tmp_path / "out", tmp_path / "orca_preflight-0.1.0-py3-none-any.whl", "/bin/orca", "0.1.0")
    assert calls == []
    assert outcomes[0].status.value == "CHECK"


def test_no_open_if_test_orca_already_gone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """I-5 : sans l'Orca de test, `open -a` lancerait un Orca sur les vraies données de l'utilisateur."""
    def launch(binary: str, datadir: Path) -> FakeProc:
        return FakeProc(0)   # déjà fermé
    calls = _patch_run(monkeypatch, tmp_path, launch=launch)
    outcomes, _ = ost.run_scenario(_one_case(tmp_path), tmp_path / "out", tmp_path / "orca_preflight-0.1.0-py3-none-any.whl", "/bin/orca", "0.1.0")
    assert "open" not in calls
    assert outcomes[0].status.value == "CHECK"


def test_other_orca_instance_after_open_is_reported_not_killed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """I-5 : si `open -a` a démarré un autre Orca, le signaler et ne pas le tuer."""
    calls = _patch_run(monkeypatch, tmp_path, orca_pids=lambda: [111, 222])
    outcomes, _ = ost.run_scenario(_one_case(tmp_path), tmp_path / "out", tmp_path / "orca_preflight-0.1.0-py3-none-any.whl", "/bin/orca", "0.1.0")
    assert outcomes[0].status.value == "CHECK"
    assert "autre instance" in outcomes[0].messages[0]
    assert calls.count("stop") == 1     # seulement le processus lancé par le test


def test_case_missing_from_result_is_check(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Un cas du scénario absent de result.json ne doit pas disparaître du rapport."""
    scen = tmp_path / "s.json"
    scen.write_text('{"model": "test-models/x.stl", "cases": [{"id": "A1", "level": "hq"}, {"id": "A2", "level": "hq"}]}')
    out = tmp_path / "out"

    def wait_for(result: Path, *a: object, **k: object) -> str:
        result.write_text('{"outcomes": [{"case_id": "A1", "model": "x", "status": "OK", "messages": []}], "manual": []}')
        return "done"

    _patch_run(monkeypatch, tmp_path, wait_for=wait_for)
    outcomes, _ = ost.run_scenario(scen, out, tmp_path / "orca_preflight-0.1.0-py3-none-any.whl", "/bin/orca", "0.1.0")
    assert [(o.case_id, o.status.value) for o in outcomes] == [("A1", "OK"), ("A2", "CHECK")]


def test_missing_model_is_check_without_launch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """test-models/ n'est pas versionné : un modèle absent ne doit ni lancer Orca ni arrêter la série."""
    def none(model: str) -> None:
        return None
    calls = _patch_run(monkeypatch, tmp_path, find_model=none)
    outcomes, _ = ost.run_scenario(_one_case(tmp_path), tmp_path / "out", tmp_path / "w.whl", "/bin/orca", "0.1.0")
    assert calls == []
    assert outcomes[0].status.value == "CHECK" and "x.stl" in outcomes[0].messages[0]


def test_launcher_errors_do_not_stop_the_series(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """JSON invalide puis erreur du lanceur : chaque fichier a son verdict, la série va au bout avec un rapport."""
    bad = tmp_path / "a_bad.json"
    bad.write_text("{ pas du json")
    boom = tmp_path / "b_boom.json"
    boom.write_text('{"model": "test-models/y.stl", "cases": [{"id": "Y1", "level": "hq"}]}')
    good = _one_case(tmp_path)

    def launch(binary: str, datadir: Path) -> FakeProc:
        if "b_boom" in str(datadir):
            raise OSError("binaire introuvable")
        return FakeProc()

    def build_wheel(outdir: Path, selftest: bool) -> Path:
        return tmp_path / "orca_preflight-0.1.0-py3-none-any.whl"

    _patch_run(monkeypatch, tmp_path, launch=launch, build_wheel=build_wheel)
    out = tmp_path / "out"
    assert ost.main([str(bad), str(boom), str(good), "--out", str(out)]) == 2
    report = (out / "report.md").read_text()
    assert "a_bad.json" in report and "scénario illisible" in report
    assert "Y1" in report and "binaire introuvable" in report
    assert "A1" in report and "Orca bloqué" in report


def test_default_report_in_project_and_data_in_temp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Sans --out : rapport, logs et captures dans selftest-reports/<horodatage>/ ; datadir jetable hors du projet."""
    def build_wheel(outdir: Path, selftest: bool) -> Path:
        return tmp_path / "orca_preflight-0.1.0-py3-none-any.whl"

    _patch_run(monkeypatch, tmp_path, build_wheel=build_wheel)
    monkeypatch.setattr(ost, "REPORTS", tmp_path / "selftest-reports")
    monkeypatch.setattr(ost.tempfile, "gettempdir", lambda: str(tmp_path / "tmp"))
    assert ost.main([str(_one_case(tmp_path))]) == 2
    (run,) = (tmp_path / "selftest-reports").iterdir()
    assert (run / "report.md").is_file() and (run / "report.json").is_file() and (run / "s.log").is_file()
    assert not any(run.glob("data-*"))
    (work,) = (tmp_path / "tmp" / "orca-selftest").iterdir()
    assert (work / "data-s" / "preflight_selftest" / "scenario.json").is_file()


def test_orca_language_read_from_conf(tmp_path: Path):
    (tmp_path / "OrcaSlicer.conf").write_text('{"app": {"language": "de_DE"}}')
    assert _ORCA_LANGUAGE(tmp_path) == "de_DE"
    assert _ORCA_LANGUAGE(tmp_path / "absent") == ""


def test_report_in_english_when_orca_not_french(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                capsys: pytest.CaptureFixture[str]):
    monkeypatch.setattr(ost, "orca_language", lambda datadir: "de")
    monkeypatch.setattr(ost, "orca_running", lambda: True)
    assert ost.main([]) == 3
    assert "OrcaSlicer is open" in capsys.readouterr().out
