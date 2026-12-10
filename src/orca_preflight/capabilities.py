"""Points d'entrée Orca : onglet « Preflight » (barre du haut) et commande d'accès rapide."""
from __future__ import annotations

import json
import os
import sys
import threading
from collections.abc import Callable

import orca

from .controller import Controller
from .i18n import lang_from
from .types import is_object
from .ui import render_page

ICON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "preflight_tab.svg")

# Événements après lesquels une analyse ne reflète plus le projet (les modifications de valeurs dans un
# preset ne déclenchent aucun événement : l'empreinte vérifiée avant d'appliquer les couvre).
STALE_EVENTS = {"PresetSelected", "PresetSaved", "NewProject", "ProjectOpened", "PlateSelected",
                "ObjectAdded", "ObjectDeleted", "ObjectChanged", "ObjectTransformed"}


# Le modèle vient d'être chargé : l'auto-test (wheel de test seulement) peut démarrer.
SELFTEST_EVENTS = {"ObjectAdded", "ProjectOpened"}


def _selftest_call(fn: str) -> None:
    """Appelle `selftest.<fn>` si le paquet d'auto-test est là (wheel de test seulement)."""
    try:
        from . import selftest   # absent du wheel publié
    except ImportError:
        return
    try:
        if fn == "mark_loaded":
            selftest.mark_loaded()
        else:
            selftest.maybe_start(orca)
    except Exception as exc:   # jamais d'exception vers Orca
        print(f"[preflight-selftest] {fn} : {exc!r}", file=sys.stderr, flush=True)


def _run_async(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="orca-preflight", daemon=True).start()


def _lang() -> str:
    try:
        return lang_from(orca.host.app_info().get("language", ""))
    except Exception:
        return "en"


def _dispatch(controller: Controller, message: object) -> None:
    try:
        msg: object = json.loads(message) if isinstance(message, (str, bytes)) else message
        if not is_object(msg):
            raise ValueError("message JSON objet attendu")
    except ValueError as exc:
        controller.report_error(exc)
        return
    controller.handle(msg)


class PreflightTab(orca.pages.PagesPluginCapabilityBase):
    def __init__(self) -> None:
        super().__init__()
        self._controller: Controller | None = None
        self._selftest_tried = False
        _selftest_call("mark_loaded")

    def _ctl(self) -> Controller:
        if self._controller is None:   # créé au premier message, sur le thread UI (app_info y est permis)
            self._controller = Controller(orca, self.post_message, lambda fn: _run_async(fn), _lang)
        return self._controller

    def get_name(self) -> str:
        return "Preflight"

    def get_icon(self) -> str:
        return ICON

    def get_ui(self) -> str:
        return render_page()

    def on_message(self, message: object) -> None:
        try:
            _dispatch(self._ctl(), message)
        except Exception as exc:   # jamais d'exception vers Orca
            print(f"[preflight] on_message : {exc!r}", file=sys.stderr, flush=True)

    def on_lifecycle_event(self, event: object, ctx: object = None) -> None:
        name = getattr(event, "name", str(event))
        if name in SELFTEST_EVENTS and not self._selftest_tried:
            self._selftest_tried = True
            _selftest_call("maybe_start")
        if self._controller is not None and name in STALE_EVENTS:
            self._controller.mark_stale()
