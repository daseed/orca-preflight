"""Préférences persistantes : niveau de qualité choisi et calque utilisateur des règles."""
from __future__ import annotations

import json
import os
import shutil
import sys

from .rules.loader import RuleSet, validate_overlay
from .types import JSONObject, Level, is_object

PREFS, OVERLAY = "prefs.json", "overlay.json"


def _split_version(folder: str) -> tuple[str, tuple[int, ...]] | None:
    """« orca_preflight-0.2.0-py3-none-any » -> ("orca_preflight", (0, 2, 0)) ; None sans version."""
    parts = folder.split("-")
    if len(parts) < 2:
        return None
    try:
        return parts[0], tuple(int(n) for n in parts[1].split("."))
    except ValueError:
        return None


def inherit_previous(storage_dir: str) -> None:
    """Orca range les données d'un plugin installé en wheel dans un dossier par version : une mise à jour
    repartirait de zéro. Si le dossier courant n'a encore aucun réglage, reprend ceux de la version
    antérieure la plus récente qui en a (jamais une version plus récente ni un autre plugin)."""
    if any(os.path.exists(os.path.join(storage_dir, n)) for n in (PREFS, OVERLAY)):
        return
    parent, here = os.path.split(os.path.normpath(storage_dir))
    current = _split_version(here)
    if current is None:
        return
    candidates: list[tuple[tuple[int, ...], str]] = []
    try:
        names = os.listdir(parent)
    except OSError:
        return
    for name in names:
        other = _split_version(name)
        if other is None or other[0] != current[0] or other[1] >= current[1]:
            continue
        folder = os.path.join(parent, name)
        if any(os.path.isfile(os.path.join(folder, n)) for n in (PREFS, OVERLAY)):
            candidates.append((other[1], folder))
    if not candidates:
        return
    source = max(candidates)[1]
    try:
        os.makedirs(storage_dir, exist_ok=True)
        for n in (PREFS, OVERLAY):
            if os.path.isfile(os.path.join(source, n)):
                shutil.copy2(os.path.join(source, n), os.path.join(storage_dir, n))
        print(f"[orca-preflight] réglages repris de {os.path.basename(source)}", file=sys.stderr)
    except OSError as exc:
        print(f"[orca-preflight] reprise des réglages impossible ({exc})", file=sys.stderr)


class Prefs:
    def __init__(self, storage_dir: str):
        self.dir = storage_dir
        inherit_previous(storage_dir)

    def _path(self, name: str) -> str:
        return os.path.join(self.dir, name)

    def _read(self, name: str) -> JSONObject:
        path = self._path(name)
        try:
            with open(path, encoding="utf-8") as f:
                data: object = json.load(f)
            if not is_object(data):
                raise ValueError("objet JSON attendu")
            return data
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as exc:
            print(f"[orca-preflight] {name} illisible ({exc}) : valeurs par défaut, copie en .bak", file=sys.stderr)
            try:
                os.replace(path, path + ".bak")
            except OSError:
                pass
            return {}

    def _write(self, name: str, data: JSONObject) -> None:
        os.makedirs(self.dir, exist_ok=True)
        path = self._path(name)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)

    def level(self) -> Level:
        try:
            return Level(self._read(PREFS).get("level"))
        except ValueError:
            return Level.STANDARD

    def set_level(self, level: Level) -> None:
        self._write(PREFS, {**self._read(PREFS), "level": Level(level).value})

    def overlay(self) -> JSONObject:
        return self._read(OVERLAY)

    def save_overlay(self, overlay: JSONObject, ruleset_base: RuleSet) -> dict[str, str]:
        errors = validate_overlay(overlay, ruleset_base)
        if not errors:
            self._write(OVERLAY, overlay)
        return errors

    def reset_profile(self, profile_id: str) -> None:
        ov = self.overlay()
        profiles = ov.get("profiles")
        if is_object(profiles) and profiles.pop(profile_id, None) is not None:

            if not profiles:
                ov.pop("profiles")
            self._write(OVERLAY, ov)

    def reset_all(self) -> None:
        self._write(OVERLAY, {})
