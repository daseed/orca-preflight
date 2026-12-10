"""Génère des presets système d'Orca « aplatis » (chaîne inherits résolue) pour les tests.

Usage : python scripts/make_fixtures.py <racine du code source Orca v2.5.3> tests/fixtures/presets
Tous les fichiers listés existent au tag v2.5.3 (BBL, X1C)."""
from __future__ import annotations

import json
import os
import sys
from typing import Any, TypedDict, cast

FIXTURES = [
    ("process", "0.20mm Standard @BBL X1C"),
    ("filament", "Bambu PLA Basic @BBL X1C"),
    ("filament", "Bambu PLA Silk @BBL X1C"),
    ("filament", "Bambu PETG HF @BBL X1C"),
    ("filament", "Bambu TPU 95A @BBL X1C"),
    ("filament", "Bambu ABS @BBL X1C"),
    ("machine", "Bambu Lab X1 Carbon 0.4 nozzle"),
]
SKIP = {"name", "inherits", "from", "instantiation", "setting_id", "type", "version", "compatible_printers",
        "compatible_prints", "renamed_from", "filament_id", "description"}


Preset = dict[str, Any]   # preset Orca tel que lu en JSON


def load_by_name(folder: str) -> dict[str, Preset]:
    out: dict[str, Preset] = {}
    for f in os.listdir(folder):
        if f.endswith(".json"):
            try:
                with open(os.path.join(folder, f), encoding="utf-8") as fh:
                    d = json.load(fh)
            except (json.JSONDecodeError, UnicodeDecodeError):
                continue
            if isinstance(d, dict) and "name" in d:
                out[d["name"]] = d
    return out


# Listes de chaînes (coStrings) : Orca les sérialise avec `;` et des guillemets (escape_strings_cstyle).
# Les listes numériques (coFloats, coInts, coBools…) sont jointes par `,`.
STRING_LISTS = {"filament_type", "filament_vendor", "filament_settings_id", "print_settings_id",
                "printer_settings_id", "filament_start_gcode", "filament_end_gcode", "filament_notes"}


def _escape_strings(lst: list[Any]) -> str:
    out: list[str] = []
    for x in lst:
        x = str(x)
        if (len(lst) == 1 and x == "") or any(c in ' \t;\\"\r\n' for c in x):
            out.append('"' + x.replace("\\", "\\\\").replace('"', '\\"') + '"')
        else:
            out.append(x)
    return ";".join(out)


def ser(v: object, key: str = "") -> str:
    if isinstance(v, list):
        items = cast(list[Any], v)
        if key in STRING_LISTS:
            return _escape_strings(items)
        return ",".join(str(x) for x in items)
    return str(v)


class Fixture(TypedDict):
    name: str
    is_system: bool
    inherits_chain: list[str]
    config: dict[str, str]


def flatten(name: str, presets: dict[str, Preset]) -> Fixture:
    chain: list[str] = []
    cur = name
    while cur and cur in presets and cur not in chain:
        chain.append(cur)
        cur = presets[cur].get("inherits", "")
    cfg: dict[str, str] = {}
    for n in reversed(chain):
        for k, v in presets[n].items():
            if k not in SKIP:
                cfg[k] = ser(v, k)
    return {"name": name, "is_system": True, "inherits_chain": chain[1:], "config": cfg}


def main(src: str, out: str) -> None:
    os.makedirs(out, exist_ok=True)
    root = os.path.join(src, "resources", "profiles", "BBL")
    cache: dict[str, dict[str, Preset]] = {}
    for kind, name in FIXTURES:
        cache.setdefault(kind, load_by_name(os.path.join(root, kind)))
        if name not in cache[kind]:
            sys.exit(f"introuvable : {kind}/{name}")
        d = flatten(name, cache[kind])
        fn = name.replace(" ", "_").replace("@", "").replace(".", "_") + ".json"
        with open(os.path.join(out, fn), "w", encoding="utf-8") as fh:
            json.dump(d, fh, ensure_ascii=False, indent=1, sort_keys=True)

        print(fn, len(d["config"]), "clés")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
