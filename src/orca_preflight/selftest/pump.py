"""Pompe UI : rappelle l'exécuteur sur le thread principal d'Orca toutes les 200 ms.

L'API 2.5.3 n'offre aucun moyen de revenir sur le thread UI depuis un worker. Une petite fenêtre non modale dont le
JS poste un message toutes les 200 ms en tient lieu : son `on_message` tourne sur le thread principal (essai du
2026-12-10, docs/notes/orca-2.5.3-plugin-api.md). `storage()` n'y est pas permis."""
from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from ..orca_api import OrcaModule, UiWindow

from .texts import tr

HTML = """<!DOCTYPE html><html><body style="font:12px sans-serif">{text}
<script>setInterval(function () { window.orca.postMessage({t: "tick"}); }, 200);</script></body></html>"""


class Pump(Protocol):
    def start(self, tick: Callable[[], None]) -> None: ...
    def stop(self) -> None: ...


class WindowPump:
    def __init__(self, orca_mod: OrcaModule) -> None:
        self._orca = orca_mod
        self._win: UiWindow | None = None

    def start(self, tick: Callable[[], None]) -> None:
        self._win = self._orca.host.ui.create_window(HTML.replace("{text}", tr("pump")), "Preflight auto-test", 260, 120,
                                                     on_message=lambda _msg: tick())

    def stop(self) -> None:
        if self._win is not None:
            self._win.close()
            self._win = None


def make_pump(orca_mod: OrcaModule) -> Pump:
    return WindowPump(orca_mod)
