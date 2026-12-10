"""Préférences persistantes : niveau de qualité choisi et calque utilisateur des règles."""
from __future__ import annotations

import json
import os
import sys

from .rules.loader import RuleSet, validate_overlay
from .types import JSONObject, Level, is_object

PREFS, OVERLAY = "prefs.json", "overlay.json"


class Prefs:
    def __init__(self, storage_dir: str):
        self.dir = storage_dir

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
