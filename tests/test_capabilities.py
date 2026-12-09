import json
import os

import orca
import pytest
from orca_preflight import PreflightPlugin
from orca_preflight import capabilities as caps
from orca_preflight.capabilities import PreflightQuick, PreflightTab


@pytest.fixture(autouse=True)
def sync(monkeypatch):
    monkeypatch.setattr(caps, "_run_async", lambda fn: fn())


def test_tab_identity(x1c):
    tab = PreflightTab()
    assert tab.get_name() == "Preflight" and os.path.isfile(tab.get_icon()) and os.path.isabs(tab.get_icon())
    assert "window.orca.postMessage" in tab.get_ui()


def test_tab_message_posts_state(x1c):
    tab = PreflightTab()
    tab.on_message('{"cmd":"init"}')
    assert tab.posted[-1]["cmd"] == "state" and tab.posted[-1]["lang"] == "fr"


def test_tab_accepts_dict_and_reports_bad_json(x1c):
    tab = PreflightTab()
    tab.on_message({"cmd": "init"})
    tab.on_message("{oops")
    assert tab.posted[0]["cmd"] == "state" and tab.posted[-1]["cmd"] == "error"


def test_english_ui_when_orca_in_english(x1c):
    x1c.language = "en_US"
    tab = PreflightTab()
    tab.on_message(json.dumps({"cmd": "init"}))
    assert tab.posted[-1]["ui"]["tab_rules"] == "Rules"


def test_lifecycle_marks_stale_after_analysis(x1c):
    tab = PreflightTab()
    tab.on_lifecycle_event(orca.LifecycleEvent.PresetSelected, None)   # avant analyse : rien
    assert tab.posted == []
    tab.on_message('{"cmd":"analyze","level":"hq"}')
    tab.on_lifecycle_event(orca.LifecycleEvent.SliceStarted, None)     # sans effet
    assert tab.posted[-1]["cmd"] == "analysis"
    tab.on_lifecycle_event(orca.LifecycleEvent.PresetSelected, None)
    assert tab.posted[-1] == {"cmd": "stale"}


def test_quick_opens_window_with_own_controller(x1c):
    x1c.context_required = True
    x1c.in_context = True                      # execute() : callback de plugin
    r = PreflightQuick().execute()
    x1c.in_context = False                     # messages de la fenêtre : sans contexte (PluginHostUi.cpp)
    w = x1c.windows[-1]
    assert r.kind == "success" and w.title == "Preflight" and "<script>" in w.html
    w.on_message('{"cmd":"init"}')
    assert w.posted[-1]["cmd"] == "state"


def test_plugin_registers_two_capabilities_with_threading(fake):
    PreflightPlugin().register_capabilities()
    assert fake.registered == [PreflightTab, PreflightQuick] and fake.permissions == {"threading": True}
