from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any, NoReturn

import orca
import pytest
from orca_preflight.controller import Controller
from orca_preflight.prefs import Prefs
from orca_preflight.rules.loader import RuleSet
from orca_preflight.types import JSONObject, Level, Snapshot

if TYPE_CHECKING:
    from orca_preflight.orca_api import OrcaModule


Ctl = tuple[Controller, list[JSONObject]]   # contrôleur, messages postés à la page


def _sync(fn: Callable[[], None]) -> None:
    fn()


@pytest.fixture
def ctl(x1c: orca.State) -> Ctl:
    posted: list[JSONObject] = []
    c = Controller(orca, posted.append, _sync, "fr")
    return c, posted


def _analysis(c: Controller, posted: list[JSONObject], level: str = "uhq") -> Any:
    c.handle({"cmd": "analyze", "level": level})
    return posted[-1]



def test_init_returns_state_with_saved_level(x1c: orca.State):
    Prefs(orca.host.plugin.storage()).set_level(Level.HQ)
    posted: list[JSONObject] = []
    Controller(orca, posted.append, _sync, "fr").handle({"cmd": "init"})
    s = posted[-1]
    assert s["cmd"] == "state" and s["level"] == "hq" and s["lang"] == "fr"
    assert s["ui"]["tab_rules"] == "Règles" and {"id": "pla", "label": "PLA"} in s["profiles"]


def test_set_level_persists(ctl: Ctl):
    c, posted = ctl
    c.handle({"cmd": "set_level", "level": "uhq"})
    assert Prefs(orca.host.plugin.storage()).level() == Level.UHQ and posted == []


def test_analyze_posts_findings(ctl: Ctl):
    c, posted = ctl
    a = _analysis(c, posted)
    assert a["cmd"] == "analysis" and a["header"]["process"] == "0.20mm Standard @BBL X1C"
    f = next(f for f in a["findings"] if f["key"] == "outer_wall_speed")
    assert f["severity"] == "advised" or f["severity"] in ("blocking", "info")
    assert f["checkable"] is True and set(f) >= {"id", "title", "reason", "note", "object_name", "checked"}
    assert f["changes"] == [{"key": "outer_wall_speed", "text": "Paroi extérieure (vitesse) : 200 → 60 mm/s"}]
    assert "current" not in f and "proposed" not in f


def test_apply_failure_carries_readable_label(ctl: Ctl, x1c: orca.State):
    c, posted = ctl
    a = _analysis(c, posted)
    ows = next(f for f in a["findings"] if f["key"] == "outer_wall_speed")
    x1c.fail_commit_for.add("process")
    c.handle({"cmd": "apply", "analysis_id": a["id"], "finding_ids": [ows["id"]]})
    res = next(p for p in posted if p["cmd"] == "apply_result")
    assert res["failed"] and res["failed"][0]["key"] == "outer_wall_speed"
    assert res["failed"][0]["text"] == "Paroi extérieure (vitesse) : invalid value"


def test_apply_failure_text_in_english(x1c: orca.State):
    posted: list[JSONObject] = []
    c = Controller(orca, posted.append, _sync, "en")
    a = _analysis(c, posted)
    ows = next(f for f in a["findings"] if f["key"] == "outer_wall_speed")
    x1c.fail_commit_for.add("process")
    c.handle({"cmd": "apply", "analysis_id": a["id"], "finding_ids": [ows["id"]]})
    res = next(p for p in posted if p["cmd"] == "apply_result")
    assert res["failed"][0]["text"] == "Outer wall (speed): invalid value"


def test_apply_only_checked_checkable_findings(ctl: Ctl, x1c: orca.State):
    c, posted = ctl
    a = _analysis(c, posted)
    ows = next(f for f in a["findings"] if f["key"] == "outer_wall_speed")
    others = [f["id"] for f in a["findings"] if f["id"] != ows["id"] and not f["checkable"]]
    c.handle({"cmd": "apply", "analysis_id": a["id"], "finding_ids": [ows["id"]] + others})
    res = next(p for p in posted if p["cmd"] == "apply_result")
    assert x1c.writes == [("process", "outer_wall_speed", "60,350")]
    assert res["applied"] == [{"key": "outer_wall_speed", "value": "60,350"}] and res["failed"] == []
    assert posted[-1]["cmd"] == "apply_result"   # la page relance l'analyse elle-même


def test_apply_refused_when_stale(ctl: Ctl, x1c: orca.State):
    c, posted = ctl
    a = _analysis(c, posted)
    x1c.selected_process().config_data["outer_wall_speed"] = "150"
    c.handle({"cmd": "apply", "analysis_id": a["id"], "finding_ids": [f["id"] for f in a["findings"]]})
    assert posted[-1] == {"cmd": "stale"} and x1c.writes == []


def test_apply_refused_after_mark_stale(ctl: Ctl, x1c: orca.State):
    c, posted = ctl
    a = _analysis(c, posted)
    c.mark_stale()
    assert posted[-1] == {"cmd": "stale"}
    c.handle({"cmd": "apply", "analysis_id": a["id"], "finding_ids": [f["id"] for f in a["findings"]]})
    assert posted[-1] == {"cmd": "stale"} and x1c.writes == []


def test_apply_unknown_analysis_id_is_stale(ctl: Ctl, x1c: orca.State):
    c, posted = ctl
    _analysis(c, posted)
    c.handle({"cmd": "apply", "analysis_id": "nope", "finding_ids": []})
    assert posted[-1] == {"cmd": "stale"} and x1c.writes == []


def test_apply_deferred_filament_warns(ctl: Ctl, x1c: orca.State):
    from conftest import load_fixture
    x1c.set_filaments([load_fixture("Bambu_PLA_Basic_BBL_X1C"), load_fixture("Bambu_PETG_HF_BBL_X1C")])
    x1c.filament(1).config_data["fan_max_speed"] = "10"
    x1c.filament(2).config_data["fan_max_speed"] = "100"
    x1c.selected_process().config_data["sparse_infill_filament_id"] = "2"
    c, posted = ctl
    a = _analysis(c, posted)
    fans = [f["id"] for f in a["findings"] if f["key"] == "fan_max_speed" and f["checkable"]]
    assert len(fans) == 2
    c.handle({"cmd": "apply", "analysis_id": a["id"], "finding_ids": fans})
    res = next(p for p in posted if p["cmd"] == "apply_result")
    assert len(res["applied"]) == 1
    w = next(w for w in res["warnings"] if "Un seul preset filament" in w)
    assert x1c.filament(1).name in w and "slot 2" in w and x1c.filament(2).name in w


def test_rules_save_invalid_reports_cells(ctl: Ctl):
    c, posted = ctl
    c.handle({"cmd": "rules_save", "profile_id": "petg",
              "changes": {"fan_max_speed": {"levels": {"hq": {"min": 90, "max": 20}}}}})
    assert posted[-1]["cmd"] == "rules_error"
    assert posted[-1]["errors"] == {"petg/fan_max_speed/hq": "min supérieur à max"}
    assert Prefs(orca.host.plugin.storage()).overlay() == {}


def test_rules_save_valid_then_used_by_analysis(ctl: Ctl):
    c, posted = ctl
    c.handle({"cmd": "rules_save", "profile_id": "pla",
              "changes": {"outer_wall_speed": {"levels": {"uhq": {"max": 250}}}}})
    assert {"cmd": "rules_saved"} in posted and posted[-1]["cmd"] == "rules"
    a = _analysis(c, posted)
    assert not [f for f in a["findings"] if f["rule_id"] == "outer_wall_speed"]


def test_rules_get_marks_inherited_and_modified(ctl: Ctl):
    c, posted = ctl
    c.handle({"cmd": "rules_save", "profile_id": "pla-silk",
              "changes": {"layer_height": {"severity": "info"}}})
    c.handle({"cmd": "rules_get", "profile_id": "pla-silk"})
    r = posted[-1]
    assert r["cmd"] == "rules" and r["chain"] == ["PLA Silk", "PLA", "Défaut"]
    rows = {x["rule_id"]: x for x in r["rows"]}
    assert rows["outer_wall_speed"]["inherited_from"] is None
    assert rows["layer_height"]["inherited_from"] == "default" and rows["layer_height"]["modified"] is True
    assert rows["outer_wall_speed"]["modified"] is False and rows["outer_wall_speed"]["levels"]["uhq"]["max"] == 50


def test_rules_get_defaults_to_slot1_profile(ctl: Ctl):
    c, posted = ctl
    _analysis(c, posted)
    c.handle({"cmd": "rules_get"})
    assert posted[-1]["profile_id"] == "pla"


def test_rules_reset_one_rule(ctl: Ctl):
    c, posted = ctl
    ch = {"outer_wall_speed": {"severity": "info"}, "inner_wall_speed": {"severity": "info"}}
    c.handle({"cmd": "rules_save", "profile_id": "pla", "changes": ch})
    c.handle({"cmd": "rules_reset", "profile_id": "pla", "rule_id": "outer_wall_speed"})
    rows = {x["rule_id"]: x for x in posted[-1]["rows"]}
    assert not rows["outer_wall_speed"]["modified"] and rows["inner_wall_speed"]["modified"]


def test_model_rules_editable(ctl: Ctl):
    c, posted = ctl
    c.handle({"cmd": "rules_save", "profile_id": "model", "changes": {"tall_thin": {"enabled": False}}})
    c.handle({"cmd": "rules_get", "profile_id": "model"})
    rows = {x["rule_id"]: x for x in posted[-1]["rows"]}
    assert rows["tall_thin"]["enabled"] is False and rows["tall_thin"]["modified"] is True


def test_exception_is_reported_not_raised(ctl: Ctl, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]):
    c, posted = ctl
    import orca_preflight.controller as m
    def boom(*_: object) -> float:
        return 1 / 0

    monkeypatch.setattr(m, "take_snapshot", boom)
    c.handle({"cmd": "analyze", "level": "hq"})
    assert posted[-1]["cmd"] == "error" and "division" in posted[-1]["message"]
    assert "Traceback" in capsys.readouterr().err


def test_unknown_command_reports_error(ctl: Ctl):
    c, posted = ctl
    c.handle({"cmd": "bogus"})
    assert posted[-1]["cmd"] == "error"


def _ordered(monkeypatch: pytest.MonkeyPatch,
             x1c: orca.State) -> tuple[Controller, list[JSONObject], list[str], list[Callable[[], None]]]:
    import orca_preflight.controller as m
    calls: list[str] = []
    jobs: list[Callable[[], None]] = []
    real = m.take_snapshot

    def snapshot(orca_mod: OrcaModule, ruleset: RuleSet) -> Snapshot:
        calls.append("snapshot")
        return real(orca_mod, ruleset)

    def run_async(fn: Callable[[], None]) -> None:
        calls.append("async")
        jobs.append(fn)

    monkeypatch.setattr(m, "take_snapshot", snapshot)
    posted: list[JSONObject] = []
    c = Controller(orca, posted.append, run_async, "fr")
    return c, posted, calls, jobs


def test_snapshot_taken_on_calling_thread_before_async(monkeypatch: pytest.MonkeyPatch, x1c: orca.State):
    c, posted, calls, jobs = _ordered(monkeypatch, x1c)
    c.handle({"cmd": "analyze", "level": "uhq"})
    assert calls == ["snapshot", "async"]
    jobs.pop()()
    assert posted[-1]["cmd"] == "analysis"


def test_apply_checks_fingerprint_before_async_and_writes_in_worker(monkeypatch: pytest.MonkeyPatch, x1c: orca.State):
    c, posted, calls, jobs = _ordered(monkeypatch, x1c)
    c.handle({"cmd": "analyze", "level": "uhq"})
    jobs.pop()()
    a = posted[-1]
    calls.clear()
    c.handle({"cmd": "apply", "analysis_id": a["id"], "finding_ids": [f["id"] for f in a["findings"]]})
    assert calls == ["snapshot", "async"] and x1c.writes == []
    jobs.pop()()
    assert x1c.writes and posted[-1]["cmd"] == "apply_result"


def test_check_fresh_flags_unsaved_process_edit(ctl: Ctl, x1c: orca.State):
    # Orca 2.5.3 n'émet aucun événement quand on modifie une valeur dans Traitement : la page sonde.
    c, posted = ctl
    _analysis(c, posted)
    n = len(posted)
    c.handle({"cmd": "check_fresh"})
    assert len(posted) == n   # rien n'a changé : silence
    x1c.selected_process().config_data["outer_wall_speed"] = "150"
    c.handle({"cmd": "check_fresh"})
    assert posted[-1] == {"cmd": "stale"}
    c.handle({"cmd": "check_fresh"})
    assert posted.count({"cmd": "stale"}) == 1   # signalé une seule fois


def test_check_fresh_flags_unsaved_filament_edit(ctl: Ctl, x1c: orca.State):
    c, posted = ctl
    _analysis(c, posted)
    saved = x1c.filament(1)
    x1c.edited["filaments"] = orca.Preset(saved.name, {**saved.config_data, "fan_max_speed": "10"}, saved.is_system)
    c.handle({"cmd": "check_fresh"})
    assert posted[-1] == {"cmd": "stale"}


def test_check_fresh_without_analysis_is_silent(ctl: Ctl):
    c, posted = ctl
    c.handle({"cmd": "check_fresh"})
    assert posted == []


def test_check_fresh_does_not_read_the_model(ctl: Ctl, x1c: orca.State, monkeypatch: pytest.MonkeyPatch):
    # sondé toutes les 2 s sur le thread UI : ne doit jamais extraire les maillages
    c, posted = ctl
    _analysis(c, posted)
    import orca_preflight.controller as mod
    def forbidden(what: str) -> Callable[..., NoReturn]:
        def read(*_: object, **__: object) -> NoReturn:
            raise AssertionError(what)
        return read

    monkeypatch.setattr(mod, "take_snapshot", forbidden("maillage lu"))
    monkeypatch.setattr(orca.host, "model", forbidden("modèle lu"))
    c.handle({"cmd": "check_fresh"})
    assert all(p.get("cmd") != "error" for p in posted)


def test_second_filament_waits_for_first_to_be_saved(ctl: Ctl, x1c: orca.State):
    # recette : 2e Appliquer → dialogue Orca « Transférer / Abandonner / Enregistrer » ; « Transférer » perdait la
    # 1re correction (boucle). Le plugin ne déclenche plus ce dialogue : il demande d'enregistrer d'abord.
    from conftest import load_fixture
    x1c.set_filaments([load_fixture("Bambu_PLA_Basic_BBL_X1C"), load_fixture("Bambu_PETG_HF_BBL_X1C")])
    x1c.filament(1).config_data["fan_max_speed"] = "10"
    x1c.filament(2).config_data["fan_max_speed"] = "10"
    x1c.selected_process().config_data["sparse_infill_filament_id"] = "2"
    c, posted = ctl
    a = _analysis(c, posted)
    c.handle({"cmd": "apply", "analysis_id": a["id"], "finding_ids": [f["id"] for f in a["findings"] if f["checkable"]]})
    assert x1c.filament(1).is_dirty
    n_writes = len(x1c.writes)

    a = _analysis(c, posted)
    fan2 = [f["id"] for f in a["findings"] if f["key"] == "fan_max_speed" and f["checkable"]]
    assert len(fan2) == 1
    posted.clear()
    c.handle({"cmd": "apply", "analysis_id": a["id"], "finding_ids": fan2})
    res = next(p for p in posted if p["cmd"] == "apply_result")
    assert len(x1c.writes) == n_writes and res["failed"] == []
    w = next(w for w in res["warnings"] if "enregistrez d'abord" in w.lower())
    # recette : le message doit dire quel filament attend sa correction, pas seulement lequel enregistrer
    assert x1c.filament(1).name in w and "slot 2" in w and x1c.filament(2).name in w

    x1c.filament(1).is_dirty = False   # l'utilisateur enregistre le preset
    a = _analysis(c, posted)
    fan2 = [f["id"] for f in a["findings"] if f["key"] == "fan_max_speed" and f["checkable"]]
    c.handle({"cmd": "apply", "analysis_id": a["id"], "finding_ids": fan2})
    assert x1c.writes[-1][0] == "filament:2"


def test_filament_finding_names_its_slot_and_preset(ctl: Ctl, x1c: orca.State):
    # recette : sans le slot, on ne sait pas quel preset filament la correction va modifier
    from conftest import load_fixture
    x1c.set_filaments([load_fixture("Bambu_PLA_Basic_BBL_X1C"), load_fixture("Bambu_PETG_HF_BBL_X1C")])
    x1c.filament(2).config_data["fan_max_speed"] = "10"
    x1c.selected_process().config_data["sparse_infill_filament_id"] = "2"
    c, posted = ctl
    a = _analysis(c, posted)
    fan = next(f for f in a["findings"] if f["key"] == "fan_max_speed")
    assert fan["filament"] == "Slot 2 · " + x1c.filament(2).name
    assert all(f["filament"] is None for f in a["findings"] if f["key"] == "outer_wall_speed")



def test_untranslated_orca_language_shows_orca_setting_names(x1c: orca.State):
    from orca_preflight import i18n, languages
    x1c.language = "hu_HU"
    posted: list[JSONObject] = []
    c = Controller(orca, posted.append, _sync, lambda: i18n.lang_from(orca.host.app_info()["language"]))
    c.handle({"cmd": "init"})
    assert posted[-1]["lang"] == "hu" and posted[-1]["ui"]["tab_rules"] == "Rules"   # interface : anglais
    a = _analysis(c, posted)
    f = next(f for f in a["findings"] if f["key"] == "outer_wall_speed")
    hu = languages.orca("hu")["settings"]["outer_wall_speed"]
    assert f["changes"][0]["text"].startswith(f"{hu['label']} ({hu['qualifier']}): ")   # réglage : hongrois
    assert f["title"] == "Outer wall too fast for this level"


def test_last_analysis_none_then_set(ctl: Ctl):
    c, posted = ctl
    assert c.last_analysis() is None
    c.handle({"cmd": "analyze", "level": "standard"})
    a = c.last_analysis()
    assert a is not None and a.id == posted[-1]["id"]


def test_rules_rows_carry_unit_and_nozzle(ctl: Ctl):
    """Hauteur de couche : bornes en multiples de buse, pas en mm ; la page les traduit avec la buse en cours."""
    c, posted = ctl
    c.handle({"cmd": "rules_get", "profile_id": "pla"})
    r = posted[-1]
    rows = {x["rule_id"]: x for x in r["rows"]}
    assert r["nozzle"] == 0.4
    assert rows["layer_height"]["unit"] == "× diamètre de buse"
    assert rows["outer_wall_speed"]["unit"] == "mm/s"
    assert rows["bed_temp_smooth_pei"]["unit"] == "℃"


# ------------------------------------------------------------------ règles perso
def _add(c: Controller, key: str = "sparse_infill_speed", kind: str = "range", groups: list[str] | None = None,
         bounds: dict[str, Any] | None = None) -> None:
    c.handle({"cmd": "custom_add", "key": key, "kind": kind, "groups": ["pla"] if groups is None else groups,
              "bounds": {"max": 100} if bounds is None else bounds, "severity": "advised"})


def test_catalog_excludes_checked_keys(ctl: Ctl):
    c, posted = ctl
    _add(c, "top_surface_speed")
    c.handle({"cmd": "catalog_get"})
    m = posted[-1]
    assert m["cmd"] == "catalog"
    keys = {s["key"] for p in m["pages"] for s in p["settings"]}
    assert "outer_wall_speed" not in keys and "top_surface_speed" not in keys
    speed = next(p for p in m["pages"] if p["page"] == "Speed" and p["target"] == "process")
    assert speed["label"] == "Vitesse"
    s = next(s for s in speed["settings"] if s["key"] == "sparse_infill_speed")
    assert s["label"] == "Remplissage (Vitesse › Autres couches)" and s["type"] == "float" and s["unit"] == "mm/s"
    assert "seam_position" not in keys   # vérifié par la règle livrée « couture aléatoire »
    pattern = next(s for p in m["pages"] for s in p["settings"] if s["key"] == "sparse_infill_pattern")
    assert pattern["type"] == "enum" and {"value": "gyroid", "label": "Gyroïde"} in pattern["values"]
    flag = next(s for p in m["pages"] for s in p["settings"] if s["key"] == "enable_pressure_advance")
    assert [v["value"] for v in flag["values"]] == ["0", "1"]
    groups = {g["id"]: g for g in m["groups"]}
    assert groups["pla"]["children"] == ["pla-silk"] and groups["pla"]["label"] == "PLA" and "model" not in groups
    assert [p["target"] for p in m["pages"]].index("filament") > [p["target"] for p in m["pages"]].index("process")


def test_custom_add_then_analysis_flags_custom(ctl: Ctl):
    c, posted = ctl
    _add(c)
    assert posted[-1]["cmd"] == "rules" and posted[-1]["profile_id"] == "pla"
    row = next(r for r in posted[-1]["rows"] if r["rule_id"] == "custom:sparse_infill_speed")
    assert row["custom"] is True and row["standby"] is False and row["levels"]["hq"] == {"max": 100}
    assert row["label"] == "Remplissage (Vitesse › Autres couches)" and row["unit"] == "mm/s"
    a = _analysis(c, posted)
    f = next(f for f in a["findings"] if f["rule_id"] == "custom:sparse_infill_speed")
    assert f["custom"] is True and "270" in f["changes"][0]["text"] and "100" in f["changes"][0]["text"]


def test_custom_add_requires_group(ctl: Ctl):
    c, posted = ctl
    _add(c, groups=[])
    assert posted[-1] == {"cmd": "custom_error", "errors": {"groups": "cochez au moins un type de filament"}}
    assert Prefs(orca.host.plugin.storage()).overlay() == {}


def test_custom_add_refuses_checked_key(ctl: Ctl):
    c, posted = ctl
    _add(c, "outer_wall_speed")
    assert posted[-1] == {"cmd": "custom_error", "errors": {"key": "ce réglage est déjà vérifié"}}


def test_custom_delete_removes_adjustments(ctl: Ctl):
    c, posted = ctl
    _add(c, groups=["pla", "petg"])
    c.handle({"cmd": "rules_save", "profile_id": "pla",
              "changes": {"custom:sparse_infill_speed": {"levels": {"uhq": {"max": 150}}}}})
    assert posted[-1]["cmd"] == "rules", posted[-1]
    assert Prefs(orca.host.plugin.storage()).overlay()["profiles"]["pla"]["rules"]["custom:sparse_infill_speed"]
    c.handle({"cmd": "custom_delete", "key": "sparse_infill_speed"})
    assert Prefs(orca.host.plugin.storage()).overlay() == {}
    assert not [r for r in posted[-1]["rows"] if r["rule_id"].startswith("custom:")]


def test_standby_reported_until_ack(ctl: Ctl):
    c, posted = ctl
    Prefs(orca.host.plugin.storage())._write("overlay.json", {"custom": {"outer_wall_speed": {
        "kind": "range", "groups": ["pla"], "levels": {lv: {"max": 30} for lv in ("standard", "hq", "uhq")},
        "severity": "advised"}}})
    c = Controller(orca, posted.append, _sync, "fr")
    c.handle({"cmd": "init"})
    assert posted[-1]["standby"] == [{"key": "outer_wall_speed", "label": "Paroi extérieure (vitesse)"}]
    c.handle({"cmd": "rules_get", "profile_id": "pla"})
    row = next(r for r in posted[-1]["rows"] if r["rule_id"] == "custom:outer_wall_speed")
    assert row["standby"] is True and posted[-1]["standby"]
    c.handle({"cmd": "custom_ack", "key": "outer_wall_speed"})
    assert posted[-1]["standby"] == []
    c.handle({"cmd": "custom_reactivate", "key": "outer_wall_speed"})
    a = _analysis(c, posted)
    assert any(f["rule_id"] == "custom:outer_wall_speed" for f in a["findings"]) and a["standby"] == []


def test_stale_custom_entry_does_not_block_saves(ctl: Ctl):
    c, posted = ctl
    Prefs(orca.host.plugin.storage())._write("overlay.json", {"custom": {"gone_key": {
        "kind": "range", "groups": ["pla"], "levels": {"standard": {"max": 1}}, "severity": "advised"}}})
    c = Controller(orca, posted.append, _sync, "fr")
    c.handle({"cmd": "rules_save", "profile_id": "pla", "changes": {"outer_wall_speed": {"severity": "info"}}})
    assert {"cmd": "rules_saved"} in posted
    _add(c)
    assert "sparse_infill_speed" in Prefs(orca.host.plugin.storage()).overlay()["custom"]


def test_default_group_has_no_cascade(ctl: Ctl):
    c, posted = ctl
    c.handle({"cmd": "catalog_get"})
    groups = {g["id"]: g for g in posted[-1]["groups"]}
    assert groups["default"]["children"] == []


def test_builtin_rows_use_orca_label_like_custom_rows(ctl: Ctl):
    c, posted = ctl
    c.handle({"cmd": "rules_get", "profile_id": "pla"})
    rows = {r["rule_id"]: r for r in posted[-1]["rows"]}
    assert rows["outer_wall_speed"]["label"] == "Paroi extérieure (vitesse)"
    assert rows["seam_random"]["label"] == "Position de la couture"
