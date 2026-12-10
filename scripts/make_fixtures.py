"""Génère des presets système d'Orca « aplatis » (chaîne inherits résolue) pour les tests.

Usage : python scripts/make_fixtures.py <racine du code source Orca v2.5.3> tests/fixtures/presets
Tous les fichiers listés existent au tag v2.5.3 (BBL, X1C)."""
import json
import os
import sys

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


def load_by_name(folder):
    out = {}
    for f in os.listdir(folder):
        if f.endswith(".json"):
            try:
                d = json.load(open(os.path.join(folder, f), encoding="utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                continue
            if isinstance(d, dict) and "name" in d:
                out[d["name"]] = d
    return out


# Listes de chaînes (coStrings) : Orca les sérialise avec `;` et des guillemets (escape_strings_cstyle).
# Les listes numériques (coFloats, coInts, coBools…) sont jointes par `,`.
STRING_LISTS = {"filament_type", "filament_vendor", "filament_settings_id", "print_settings_id",
                "printer_settings_id", "filament_start_gcode", "filament_end_gcode", "filament_notes"}


def _escape_strings(lst):
    out = []
    for x in lst:
        x = str(x)
        if (len(lst) == 1 and x == "") or any(c in ' \t;\\"\r\n' for c in x):
            out.append('"' + x.replace("\\", "\\\\").replace('"', '\\"') + '"')
        else:
            out.append(x)
    return ";".join(out)


def ser(v, key=""):
    if isinstance(v, list):
        if key in STRING_LISTS:
            return _escape_strings(v)
        return ",".join(str(x) for x in v)
    return str(v)


def flatten(name, presets):
    chain, cur = [], name
    while cur and cur in presets and cur not in chain:
        chain.append(cur)
        cur = presets[cur].get("inherits", "")
    cfg = {}
    for n in reversed(chain):
        for k, v in presets[n].items():
            if k not in SKIP:
                cfg[k] = ser(v, k)
    return {"name": name, "is_system": True, "inherits_chain": chain[1:], "config": cfg}


def main(src, out):
    os.makedirs(out, exist_ok=True)
    root = os.path.join(src, "resources", "profiles", "BBL")
    cache = {}
    for kind, name in FIXTURES:
        cache.setdefault(kind, load_by_name(os.path.join(root, kind)))
        if name not in cache[kind]:
            sys.exit(f"introuvable : {kind}/{name}")
        d = flatten(name, cache[kind])
        fn = name.replace(" ", "_").replace("@", "").replace(".", "_") + ".json"
        json.dump(d, open(os.path.join(out, fn), "w", encoding="utf-8"), ensure_ascii=False, indent=1, sort_keys=True)
        print(fn, len(d["config"]), "clés")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
