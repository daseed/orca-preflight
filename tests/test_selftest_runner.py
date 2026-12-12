"""Exécuteur d'auto-test, joué contre le faux orca (pompe et threads simulés)."""
from __future__ import annotations

import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import orca
import pytest
from orca_preflight import selftest
from orca_preflight.controller import Controller
from orca_preflight.selftest.runner import Runner
from orca_preflight.selftest.scenario import load_scenario
from orca_preflight.types import JSONObject

PROCESS = "0.20mm Standard @BBL X1C"


class FakePump:
    def __init__(self) -> None:
        self.tick: Callable[[], None] | None = None
        self.stopped = False

    def start(self, tick: Callable[[], None]) -> None:
        self.tick = tick

    def stop(self) -> None:
        self.stopped = True


class Clock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


def _sync(fn: Callable[[], None]) -> None:
    fn()


def _scenario(**case: Any) -> Any:
    c: dict[str, Any] = {"id": "B1", "level": "standard", "set": {"process": {"wall_loops": "1"}},
                         "expect": {"present": [{"rule_id": "wall_loops", "changes": {"wall_loops": ["1", "2"]}}]},
                         "apply": ["wall_loops"], "expect_written": {"process": {"wall_loops": "2"}}}
    c.update(case)
    return load_scenario({"model": "test-models/7_bloc_coques.stl", "presets": {"process": PROCESS},
                          "cases": [c], "manual": ["F1 : libellés"]})


Post = Callable[[JSONObject], None]
MakeCtl = Callable[[Post], Controller]


def _real(post: Post) -> Controller:
    return Controller(orca, post, _sync, "fr")


def _mute(post: Post) -> Controller:
    return _Mute(orca, post, _sync, "fr")


def _run(tmp_path: Path, scenario: Any, make_controller: MakeCtl = _real,
         max_ticks: int = 200) -> tuple[JSONObject, FakePump, Clock]:
    pump, clock = FakePump(), Clock()
    mk = make_controller
    r = Runner(orca, scenario, tmp_path, pump, mk, step_timeout_s=20, clock=clock, spawn=_sync)
    r.start()
    for _ in range(max_ticks):
        if (tmp_path / "result.json").exists():
            break
        assert pump.tick is not None
        clock.t += 0.2
        pump.tick()
    return json.loads((tmp_path / "result.json").read_text()), pump, clock


def _status(res: JSONObject, cid: str) -> str:
    return next(o["status"] for o in res["outcomes"] if o["case_id"] == cid)


def test_case_ok_end_to_end(x1c: orca.State, tmp_path: Path):
    res, _, _ = _run(tmp_path, _scenario())
    assert res["outcomes"] == [{"case_id": "B1", "model": "7_bloc_coques", "status": "OK", "messages": []}]
    assert res["manual"] == ["F1 : libellés"]
    assert [w for w in x1c.writes if w[1] == "wall_loops"] == [
        ("process", "wall_loops", "1"),    # réglage du cas
        ("process", "wall_loops", "2"),    # Appliquer
        ("process", "wall_loops", "2")]    # remise en état (valeur d'origine)


def test_values_restored_after_case(x1c: orca.State, tmp_path: Path):
    _run(tmp_path, _scenario(apply=[], expect_written={}))
    assert x1c.selected_process().config_value("wall_loops") == "2"    # valeur d'origine du preset
    assert ("process", "wall_loops", "1") in x1c.writes


def test_missing_preset_marks_all_check(x1c: orca.State, tmp_path: Path):
    sc = load_scenario({"model": "m.stl", "presets": {"process": "Inconnu"},
                        "cases": [{"id": "A1", "level": "hq"}, {"id": "A2", "level": "hq"}]})
    res, _, _ = _run(tmp_path, sc)
    assert [o["status"] for o in res["outcomes"]] == ["CHECK", "CHECK"]
    assert "Inconnu" in res["outcomes"][0]["messages"][0]


def test_restore_failure_marks_following_check(x1c: orca.State, tmp_path: Path):
    sc = load_scenario({"model": "m.stl", "cases": [
        {"id": "C1", "level": "standard", "set": {"process": {"wall_loops": "1"}}},
        {"id": "C2", "level": "standard"}]})
    pump, clock = FakePump(), Clock()
    holder: list[Runner] = []

    def spawn(fn: Callable[[], None]) -> None:
        if holder[0].current_case == "C1" and holder[0].restoring:   # la remise en état de C1 échoue
            x1c.fail_commit_for.add("process")
        fn()

    r = Runner(orca, sc, tmp_path, pump, _real, clock=clock, spawn=spawn)
    holder.append(r)
    r.start()
    assert pump.tick is not None
    for _ in range(200):
        if (tmp_path / "result.json").exists():
            break
        clock.t += 0.2
        pump.tick()
    res = json.loads((tmp_path / "result.json").read_text())
    assert _status(res, "C2") == "CHECK"
    assert "remise en état" in res["outcomes"][1]["messages"][0]


class _Mute(Controller):
    def handle(self, msg: JSONObject) -> None:   # ne répond jamais
        return None


def test_step_timeout_marks_check(x1c: orca.State, tmp_path: Path):
    res, _, clock = _run(tmp_path, _scenario(apply=[], expect_written={}),
                         make_controller=_mute)
    assert _status(res, "B1") == "CHECK"
    assert "analyse" in res["outcomes"][0]["messages"][0]
    assert clock.t >= 20


def test_needs_empty_marks_check(x1c: orca.State, tmp_path: Path):
    res, _, _ = _run(tmp_path, _scenario(needs=["curr_bed_type"], apply=[], expect_written={}))
    assert _status(res, "B1") == "CHECK" and "curr_bed_type" in res["outcomes"][0]["messages"][0]


def test_result_written_last_and_heartbeat_touched(x1c: orca.State, tmp_path: Path):
    res, pump, _ = _run(tmp_path, _scenario())
    assert (tmp_path / "heartbeat").exists()
    assert pump.stopped
    assert set(res) == {"outcomes", "manual"}


def test_no_scenario_no_start(fake: orca.State, tmp_path: Path):
    plugin_file = tmp_path / "data" / "orca_plugins" / "orca-preflight" / "x" / "orca_preflight" / "selftest" / "__init__.py"
    plugin_file.parent.mkdir(parents=True)
    assert selftest.scenario_dir(str(plugin_file)) == tmp_path / "data" / "preflight_selftest"
    assert selftest.maybe_start(orca, module_file=str(plugin_file)) is None
    assert fake.windows == []


def test_scenario_dir_outside_orca_is_none(tmp_path: Path):
    assert selftest.scenario_dir(str(tmp_path / "a" / "b.py")) is None


def test_lifecycle_without_selftest_module_is_noop(fake: orca.State, monkeypatch: pytest.MonkeyPatch):
    from orca_preflight.capabilities import PreflightTab
    monkeypatch.setitem(sys.modules, "orca_preflight.selftest", None)   # wheel publié : module absent
    tab = PreflightTab()
    tab.on_lifecycle_event(orca.LifecycleEvent.ObjectAdded)
    assert fake.windows == []


def test_lifecycle_starts_selftest_once(fake: orca.State, monkeypatch: pytest.MonkeyPatch):
    from orca_preflight.capabilities import PreflightTab
    calls: list[object] = []

    def fake_start(orca_mod: object) -> None:
        calls.append(orca_mod)

    monkeypatch.setattr(selftest, "maybe_start", fake_start)
    tab = PreflightTab()
    tab.on_lifecycle_event(orca.LifecycleEvent.ObjectAdded)
    tab.on_lifecycle_event(orca.LifecycleEvent.ProjectOpened)
    tab.on_lifecycle_event(orca.LifecycleEvent.PresetSelected)
    assert len(calls) == 1



def test_mark_loaded_writes_file_only_with_scenario(tmp_path: Path):
    plugin_file = tmp_path / "data" / "orca_plugins" / "p" / "orca_preflight" / "selftest" / "__init__.py"
    d = tmp_path / "data" / "preflight_selftest"
    selftest.mark_loaded(str(plugin_file))
    assert not d.exists()
    d.mkdir(parents=True)
    (d / "scenario.json").write_text("{}")
    selftest.mark_loaded(str(plugin_file))
    assert (d / "loaded").is_file()


def test_tab_creation_marks_loaded(fake: orca.State, monkeypatch: pytest.MonkeyPatch):
    from orca_preflight.capabilities import PreflightTab
    calls: list[str] = []

    def fake_mark(module_file: str = "") -> None:
        calls.append("loaded")

    monkeypatch.setattr(selftest, "mark_loaded", fake_mark)
    PreflightTab()
    assert calls == ["loaded"]


# --------------------------------------------------------------------------- corrections après relecture
class _LateFirst(Controller):
    """Ne répond pas à la première analyse dans les délais (réponse tardive envoyée par le test)."""
    late: list[Callable[[], None]] = []

    def handle(self, msg: JSONObject) -> None:
        if msg.get("cmd") == "analyze" and not _LateFirst.late:
            _LateFirst.late.append(lambda: Controller.handle(self, msg))
            return
        super().handle(msg)


def test_timeout_makes_following_cases_check(x1c: orca.State, tmp_path: Path):
    """I-1 : après une étape sans réponse, l'état est incertain (réponse tardive possible) : cas suivants À VÉRIFIER."""
    _LateFirst.late = []
    sc = load_scenario({"model": "m.stl", "cases": [
        {"id": "C1", "level": "standard"},
        {"id": "C2", "level": "standard", "expect": {"absent": ["wall_loops"]}}]})
    pump, clock = FakePump(), Clock()
    r = Runner(orca, sc, tmp_path, pump, lambda post: _LateFirst(orca, post, _sync, "fr"), clock=clock, spawn=_sync)
    r.start()
    assert pump.tick is not None
    for _ in range(400):
        if (tmp_path / "result.json").exists():
            break
        if r.current_case == "C2" and _LateFirst.late:
            _LateFirst.late.pop()()        # la réponse de C1 arrive pendant C2
        clock.t += 0.2
        pump.tick()
    res = json.loads((tmp_path / "result.json").read_text())
    assert [o["status"] for o in res["outcomes"]] == ["CHECK", "CHECK"]
    assert "incertain" in res["outcomes"][1]["messages"][0]


class _ExtraKey(Controller):
    """Ajoute à la correction de wall_loops une 2e clé, absente de expect_written (règle à plusieurs clés)."""
    def _analyze(self, *a: Any, **k: Any) -> None:
        super()._analyze(*a, **k)
        from orca_preflight.types import Correction, Target
        a2 = self.last_analysis()
        assert a2 is not None
        for f in a2.findings:
            if f.rule_id == "wall_loops":
                f.corrections.append(Correction(Target.PROCESS, "top_shell_layers", "9"))


def test_restore_covers_keys_written_by_apply(x1c: orca.State, tmp_path: Path):
    """I-2 : toute clé écrite par Appliquer est remise à sa valeur d'origine, même hors expect_written."""
    before = x1c.selected_process().config_value("top_shell_layers")
    _run(tmp_path, _scenario(), make_controller=lambda post: _ExtraKey(orca, post, _sync, "fr"))
    assert ("process", "top_shell_layers", "9") in x1c.writes
    assert x1c.selected_process().config_value("top_shell_layers") == before


def test_preset_not_actually_selected_marks_all_check(x1c: orca.State, tmp_path: Path,
                                                      monkeypatch: pytest.MonkeyPatch):
    """I-3 : Orca ne lève rien mais garde un autre preset : précondition non tenue → À VÉRIFIER."""
    x1c.add_preset("prints", {"name": "Autre", "config": {"wall_loops": "2"}, "is_system": True})
    editor = orca.host.preset.process
    real = type(editor).begin_update

    def ignore_name(self: object, preset_name: str = "") -> orca.PresetTransaction:
        return real(editor)            # le nom est ignoré

    monkeypatch.setattr(type(editor), "begin_update", ignore_name)
    sc = load_scenario({"model": "m.stl", "presets": {"process": "Autre"}, "cases": [{"id": "A1", "level": "hq"}]})
    res, _, _ = _run(tmp_path, sc)
    assert _status(res, "A1") == "CHECK"
    assert "Autre" in res["outcomes"][0]["messages"][0]


def test_needs_value_mismatch_is_check_not_fail(x1c: orca.State, tmp_path: Path):
    """D2 : le plateau sélectionné n'est pas celui que le cas suppose → précondition non tenue, pas un ÉCHEC."""
    assert x1c.printer is not None
    x1c.printer.config_data["curr_bed_type"] = "Cool Plate"
    res, _, _ = _run(tmp_path, _scenario(needs={"curr_bed_type": "Textured PEI Plate"}, apply=[],
                                         expect_written={}))
    msg = res["outcomes"][0]["messages"][0]
    assert _status(res, "B1") == "CHECK"
    assert "précondition non tenue" in msg and "Cool Plate" in msg and "Textured PEI Plate" in msg


def test_needs_value_met_runs_case(x1c: orca.State, tmp_path: Path):
    assert x1c.printer is not None
    x1c.printer.config_data["curr_bed_type"] = "Textured PEI Plate"
    res, _, _ = _run(tmp_path, _scenario(needs={"curr_bed_type": "Textured PEI Plate"}))
    assert _status(res, "B1") == "OK"


class _BadStopPump(FakePump):
    def stop(self) -> None:
        raise RuntimeError("fenêtre déjà détruite")


def test_result_written_even_if_pump_stop_fails(x1c: orca.State, tmp_path: Path):
    pump, clock = _BadStopPump(), Clock()
    r = Runner(orca, _scenario(), tmp_path, pump, _real, clock=clock, spawn=_sync)
    r.start()
    assert pump.tick is not None
    for _ in range(200):
        if (tmp_path / "result.json").exists():
            break
        clock.t += 0.2
        pump.tick()
    res = json.loads((tmp_path / "result.json").read_text())
    assert _status(res, "B1") == "OK"


def _broken_ctl(post: Post) -> Controller:
    raise RuntimeError("stockage indisponible")


def test_error_before_first_step_is_reported(x1c: orca.State, tmp_path: Path):
    """Une erreur avant le premier pas doit écrire result.json avec la vraie cause, pas laisser croire Orca bloqué."""
    r = Runner(orca, _scenario(), tmp_path, FakePump(), _broken_ctl, clock=Clock(), spawn=_sync)
    r.start()   # ne lève pas vers Orca
    res = json.loads((tmp_path / "result.json").read_text())
    assert _status(res, "B1") == "CHECK"
    assert "erreur au démarrage" in res["outcomes"][0]["messages"][0]
    assert "stockage indisponible" in res["outcomes"][0]["messages"][0]


def test_maybe_start_uses_orca_language(fake: orca.State, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Orca en allemand : messages du résultat en anglais, contrôleur dans la langue d'Orca."""
    plugin_file = tmp_path / "data" / "orca_plugins" / "p" / "orca_preflight" / "selftest" / "__init__.py"
    d = tmp_path / "data" / "preflight_selftest"
    d.mkdir(parents=True)
    (d / "scenario.json").write_text("{}")
    monkeypatch.setattr(selftest, "_runner", None)
    fake.language = "de_DE"
    runner = selftest.maybe_start(orca, module_file=str(plugin_file))
    assert runner is not None and runner.ctl is not None and runner.ctl.lang == "de"
    res = json.loads((d / "result.json").read_text(encoding="utf-8"))
    assert res["manual"][0].startswith("invalid scenario, nothing was run")


def test_runner_applies_overlay(x1c: orca.State, tmp_path: Path):
    lv = {"max": 100}
    data = {"model": "test-models/7_bloc_coques.stl", "presets": {"process": PROCESS},
            "overlay": {"custom": {"sparse_infill_speed": {"kind": "range", "groups": ["pla"], "severity": "advised",
                                                           "levels": {k: lv for k in ("standard", "hq", "uhq")}}}},
            "cases": [{"id": "C1", "level": "standard", "set": {"process": {"sparse_infill_speed": "270"}},
                       "expect": {"present": [{"rule_id": "custom:sparse_infill_speed",
                                               "changes": {"sparse_infill_speed": ["270", "100"]}}]}}]}
    res, _, _ = _run(tmp_path, load_scenario(data))
    assert _status(res, "C1") == "OK", res
