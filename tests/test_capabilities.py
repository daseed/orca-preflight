import json
import os
from collections.abc import Callable


import orca
import pytest
from orca_preflight import PreflightPlugin
from orca_preflight import capabilities as caps
from orca_preflight.capabilities import PreflightTab


@pytest.fixture(autouse=True)
def sync(monkeypatch: pytest.MonkeyPatch) -> None:
    def run_now(fn: Callable[[], None]) -> None:
        fn()

    monkeypatch.setattr(caps, "_run_async", run_now)


def test_tab_identity(x1c: orca.State):
    tab = PreflightTab()
    assert tab.get_name() == "Preflight" and os.path.isfile(tab.get_icon()) and os.path.isabs(tab.get_icon())
    assert "window.orca.postMessage" in tab.get_ui()


def test_tab_message_posts_state(x1c: orca.State):
    tab = PreflightTab()
    tab.on_message('{"cmd":"init"}')
    assert tab.posted[-1]["cmd"] == "state" and tab.posted[-1]["lang"] == "fr"


def test_tab_accepts_dict_and_reports_bad_json(x1c: orca.State):
    tab = PreflightTab()
    tab.on_message({"cmd": "init"})
    tab.on_message("{oops")
    assert tab.posted[0]["cmd"] == "state" and tab.posted[-1]["cmd"] == "error"


def test_english_ui_when_orca_in_english(x1c: orca.State):
    x1c.language = "en_US"
    tab = PreflightTab()
    tab.on_message(json.dumps({"cmd": "init"}))
    assert tab.posted[-1]["ui"]["tab_rules"] == "Rules"


def test_lifecycle_marks_stale_after_analysis(x1c: orca.State):
    tab = PreflightTab()
    tab.on_lifecycle_event(orca.LifecycleEvent.PresetSelected, None)   # avant analyse : rien
    assert tab.posted == []
    tab.on_message('{"cmd":"analyze","level":"hq"}')
    tab.on_lifecycle_event(orca.LifecycleEvent.SliceStarted, None)     # sans effet
    assert tab.posted[-1]["cmd"] == "analysis"
    tab.on_lifecycle_event(orca.LifecycleEvent.PresetSelected, None)
    assert tab.posted[-1] == {"cmd": "stale"}


def test_plugin_registers_only_the_tab_with_threading(fake: orca.State):
    # Orca 2.5.3 ajoute déjà l'onglet à l'Accès rapide (ActionRegistry.cpp, PluginPageAction) :
    # une commande script « Preflight » en plus apparaissait en double (recette 2026-12-10).
    PreflightPlugin().register_capabilities()
    assert fake.registered == [PreflightTab] and fake.permissions == {"threading": True}


def test_language_follows_live_switch(x1c: orca.State):
    # Orca 2.5.3 change de langue sans redémarrer (load_language initial=0) : la page se réinitialise,
    # le plugin doit relire la langue à ce moment-là (recette 2026-12-10).
    tab = PreflightTab()
    tab.on_message('{"cmd":"init"}')
    assert tab.posted[-1]["lang"] == "fr"
    x1c.language = "en_US"
    tab.on_message('{"cmd":"init"}')
    assert tab.posted[-1]["lang"] == "en" and tab.posted[-1]["ui"]["tab_rules"] == "Rules"
    tab.on_message('{"cmd":"analyze","level":"hq"}')
    assert all("é" not in f["title"] for f in tab.posted[-1]["findings"])
