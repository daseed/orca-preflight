"""Points d'entrée Orca : onglet « Preflight » (barre du haut) et commande d'accès rapide."""
from __future__ import annotations

import json
import os
import sys
import threading

import orca

from .controller import Controller
from .i18n import lang_from
from .ui import render_page

ICON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "preflight_tab.svg")

# Événements après lesquels une analyse ne reflète plus le projet (les modifications de valeurs dans un
# preset ne déclenchent aucun événement : l'empreinte vérifiée avant d'appliquer les couvre).
STALE_EVENTS = {"PresetSelected", "PresetSaved", "NewProject", "ProjectOpened", "PlateSelected",
                "ObjectAdded", "ObjectDeleted", "ObjectChanged", "ObjectTransformed"}


def _run_async(fn) -> None:
    threading.Thread(target=fn, name="orca-preflight", daemon=True).start()


def _lang() -> str:
    try:
        return lang_from(orca.host.app_info().get("language", ""))
    except Exception:
        return "en"


def _dispatch(controller: Controller, message) -> None:
    try:
        msg = json.loads(message) if isinstance(message, (str, bytes)) else message
        if not isinstance(msg, dict):
            raise ValueError("message JSON objet attendu")
    except ValueError as exc:
        controller._error(exc)
        return
    controller.handle(msg)


class PreflightTab(orca.pages.PagesPluginCapabilityBase):
    def __init__(self):
        super().__init__()
        self._controller: Controller | None = None

    def _ctl(self) -> Controller:
        if self._controller is None:   # créé au premier message, sur le thread UI (app_info y est permis)
            self._controller = Controller(orca, self.post_message, lambda fn: _run_async(fn), _lang())
        return self._controller

    def get_name(self):
        return "Preflight"

    def get_icon(self):
        return ICON

    def get_ui(self):
        return render_page()

    def on_message(self, message):
        try:
            _dispatch(self._ctl(), message)
        except Exception as exc:   # jamais d'exception vers Orca
            print(f"[preflight] on_message : {exc!r}", file=sys.stderr, flush=True)

    def on_lifecycle_event(self, event, ctx=None):
        if self._controller is not None and getattr(event, "name", str(event)) in STALE_EVENTS:
            self._controller.mark_stale()


class PreflightQuick(orca.script.ScriptPluginCapabilityBase):
    def get_name(self):
        return "Preflight"

    def execute(self, *args, **kwargs):
        holder: dict = {}
        ctl_box: dict = {}
        # storage() exige le contexte d'un callback de plugin : présent ici, absent des messages de la fenêtre
        storage = orca.host.plugin.storage()

        def post(data):
            if "w" in holder:
                holder["w"].post(data)

        def on_message(message):
            if "c" not in ctl_box:
                ctl_box["c"] = Controller(orca, post, lambda fn: _run_async(fn), _lang(), storage_dir=storage)
            _dispatch(ctl_box["c"], message)

        holder["w"] = orca.host.ui.create_window(html=render_page(), title="Preflight", width=760, height=640,
                                                 on_message=on_message, style=orca.host.ui.WINDOW_MODELESS)
        return orca.ExecutionResult.success()
