"""Auto-test du plugin dans Orca : présent seulement dans le wheel de test (ORCA_PREFLIGHT_SELFTEST=1).

Ne fait rien sans `<datadir>/preflight_selftest/scenario.json`, que seul le lanceur scripts/orca_selftest.py écrit
dans un dossier de données Orca jetable."""
from __future__ import annotations

import os
import threading
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..orca_api import OrcaModule
    from .runner import Runner

_runner: Runner | None = None


def scenario_dir(module_file: str) -> Path | None:
    """`<datadir>/preflight_selftest`, le datadir étant le parent du dossier `orca_plugins` qui contient le module."""
    p = Path(os.path.abspath(module_file))
    for parent in p.parents:
        if parent.name == "orca_plugins":
            return parent.parent / "preflight_selftest"
    return None


def mark_loaded(module_file: str = __file__) -> None:
    """Thread de chargement du plugin : signale au lanceur qu'il peut ouvrir le modèle (fichier `loaded`)."""
    d = scenario_dir(module_file)
    if d is not None and (d / "scenario.json").is_file():
        (d / "loaded").write_text("1")


def _run_async(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="orca-preflight", daemon=True).start()


def maybe_start(orca_mod: OrcaModule, module_file: str = __file__) -> Runner | None:
    """Thread UI, dans l'événement de chargement du modèle. Un seul runner par session."""
    global _runner
    d = scenario_dir(module_file)
    if _runner is not None or d is None or not (d / "scenario.json").is_file():
        return None
    from ..controller import Controller
    from ..i18n import lang_from
    from .pump import make_pump
    from .runner import Runner, log
    from .scenario import Presets, Scenario, ScenarioError, scenario_from_file
    from .texts import set_lang, tr
    try:   # langue d'Orca : celle du contrôleur (textes des constats) et, fr ou en, celle du rapport
        lang = lang_from(orca_mod.host.app_info().get("language", ""))
    except Exception:
        lang = "en"
    set_lang(lang)
    try:
        scenario = scenario_from_file(d / "scenario.json")
    except (ScenarioError, ValueError) as exc:
        log(f"scénario invalide : {exc}")
        scenario = Scenario(model=tr("scenario_invalid_model"), presets=Presets(), cases=[],
                            manual=[tr("scenario_invalid", exc=exc)])
    _runner = Runner(orca_mod, scenario, d, make_pump(orca_mod),
                     lambda post: Controller(orca_mod, post, _run_async, lang))
    _runner.start()
    return _runner
