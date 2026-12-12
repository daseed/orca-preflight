"""Extrait d'Orca les libellés des réglages visés par les règles, pour chaque langue d'Orca.

Usage : python scripts/extract_orca_labels.py ORCA_SRC
  ORCA_SRC : clone d'OrcaSlicer au tag de la version visée (v2.5.3), avec au moins
  src/libslic3r/PrintConfig.cpp et localization/i18n/*/OrcaSlicer_*.po

Écrit src/orca_preflight/rules/data/catalog.json (réglages Traitement et Filament proposés aux règles perso :
  {"settings": {clé: {"target", "page", "group", "type", "values", "min", "max"}}}, page et groupe en msgid anglais)
et src/orca_preflight/languages/orca/<code>.json :
  {"settings": {clé: {"label", "qualifier", "unit", "values": {valeur: libellé}}}, "pages": {msgid: texte},
   "groups": {msgid: texte}}
"qualifier" est un mot d'Orca qui lève une ambiguïté (« Paroi extérieure » sert à la vitesse et à l'accélération) ;
les fichiers de langue écrits à la main peuvent proposer un libellé plus naturel (section « settings »).
Rien n'est inventé : tout texte vient de PrintConfig.cpp ou des traductions d'Orca, une traduction absente
laisse le texte anglais d'Orca.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import TypedDict

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "src" / "orca_preflight" / "rules" / "data"
OUT = ROOT / "src" / "orca_preflight" / "languages" / "orca"
CATALOG = DATA / "catalog.json"

# Précision ajoutée au libellé d'Orca quand il est ambigu (msgid d'Orca, traduit comme le reste).
QUALIFIERS = {
    "outer_wall_speed": "Speed",
    "inner_wall_speed": "Speed",
    "outer_wall_acceleration": "Acceleration",
    "support_type": "Support",
    "fan_max_speed": "Max fan speed threshold",
    "initial_layer_speed": "Speed",
    "nozzle_temperature": "Nozzle temperature",
    "hot_plate_temp": "Smooth PEI Plate / High Temp Plate",
    "textured_plate_temp": "Textured PEI Plate",
}
BOOL_VALUES = {"0": "No", "1": "Yes"}


def used_keys() -> set[str]:
    keys: set[str] = set()
    files = [*sorted((DATA / "filaments").glob("*.json")), DATA / "model.json"]
    for path in files:
        for r in json.loads(path.read_text(encoding="utf-8")).get("rules", {}).values():
            if r.get("key"):
                keys.add(r["key"])
            keys.update(r.get("correction", {}))
    return keys


def _unescape(s: str) -> str:
    s = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), s)   # « \u2103 » → « ℃ »
    return s.replace('\\"', '"').replace("\\n", "\n").replace("\\\\", "\\")


class OptionDef(TypedDict):
    label: str
    unit: str | None
    values: dict[str, str]
    type: str            # int, float, percent, bool, enum ; "" = non vérifiable (texte, nombre ou %, points…)
    min: float | None
    max: float | None


TYPES = {"coFloat": "float", "coFloats": "float", "coInt": "int", "coInts": "int", "coPercent": "percent",
         "coPercents": "percent", "coBool": "bool", "coBools": "bool", "coEnum": "enum", "coEnums": "enum"}
# Fonctions de Tab.cpp qui construisent les onglets Traitement et Filament (les autres : objet, plaque, imprimante)
BUILDERS = {"TabPrint::build": "process", "TabFilament::build": "filament"}
SKIPPED_PAGES = {"Advanced", "Dependencies", "Notes"}   # G-code, conditions de compatibilité, notes
# Affectation des filaments aux fonctions (snapshot.FEATURE_SLOT_KEYS) : pas des réglages d'impression à vérifier
NOT_SETTINGS = {"outer_wall_filament_id", "inner_wall_filament_id", "sparse_infill_filament_id",
                "internal_solid_filament_id", "top_surface_filament_id", "bottom_surface_filament_id",
                "support_filament", "support_interface_filament", "extruder", "wall_filament",
                "sparse_infill_filament", "solid_infill_filament"}


def tab_layout(tab_cpp: str) -> list[tuple[str, str, str, str]]:
    """(cible, page, groupe, clé) des onglets Traitement et Filament, dans l'ordre d'Orca (msgid anglais).
    Une clé vue deux fois garde sa première place."""
    out: list[tuple[str, str, str, str]] = []
    seen: set[str] = set()
    parts = re.split(r"^\S[^\n]*?\b(\w+::\w+)\s*\([^)]*\)\s*$", tab_cpp, flags=re.M)
    for name, body in zip(parts[1::2], parts[2::2]):
        target = BUILDERS.get(name)
        if target is None:
            continue
        page = group = ""
        for line in body.splitlines():
            line = line.split("//", 1)[0]
            if m := re.search(r'add_options_page\(L\("((?:[^"\\]|\\.)*)"\)', line):
                page, group = m.group(1), ""
            if m := re.search(r'new_optgroup\(L\("((?:[^"\\]|\\.)*)"\)', line):
                group = m.group(1)
            if page in SKIPPED_PAGES:
                continue
            for key in re.findall(r'(?:append_single_option_line|get_option)\("(\w+)"', line):
                if key not in seen:
                    seen.add(key)
                    out.append((target, page, group, key))
    return out


def option_defs(cpp: str, keys: set[str], required: bool = True) -> dict[str, OptionDef]:
    """Définitions des réglages `keys` ; un réglage introuvable arrête le script si `required`, sinon est omis."""
    out: dict[str, OptionDef] = {}
    for key in sorted(keys):
        m = re.search(r'this->add(?:_nullable)?\("%s",\s*(\w+)\)(.*?)(?=this->add(?:_nullable)?\()' % re.escape(key),
                      cpp, re.S)
        if not m:
            if not required:
                continue
            raise SystemExit(f"réglage introuvable dans PrintConfig.cpp : {key}")
        kind, block = m.group(1), m.group(2)
        label = re.search(r'def->label\s*=\s*L\("((?:[^"\\]|\\.)*)"\)', block)
        side = re.search(r'def->sidetext\s*=\s*(?:L\()?(?:u8)?"((?:[^"\\]|\\.)*)"', block)
        vals = re.findall(r'enum_values\.(?:push_back|emplace_back)\("((?:[^"\\]|\\.)*)"\)', block)
        labs = re.findall(r'enum_labels\.(?:push_back|emplace_back)\((?:L\()?"((?:[^"\\]|\\.)*)"', block)
        values = dict(zip(vals, labs)) if len(vals) == len(labs) else {}
        if kind in ("coBool", "coBools"):
            values = dict(BOOL_VALUES)
        lo = re.search(r"def->min\s*=\s*(-?[\d.]+)", block)
        hi = re.search(r"def->max\s*=\s*(-?[\d.]+)", block)
        out[key] = {"label": _unescape(label.group(1)) if label else key,
                    "unit": _unescape(side.group(1)) if side else None,
                    "values": {v: _unescape(lab) for v, lab in values.items()},
                    "type": TYPES.get(kind, ""), "min": float(lo.group(1)) if lo else None,
                    "max": float(hi.group(1)) if hi else None}
    return out


def read_po(path: Path) -> dict[str, str]:
    """msgid → msgstr, sans contexte ni entrées « fuzzy » ; chaînes sur plusieurs lignes recollées."""
    out: dict[str, str] = {}
    for block in re.split(r"\n\s*\n", path.read_text(encoding="utf-8")):
        if re.search(r"^#,.*\bfuzzy\b", block, re.M) or re.search(r"^msgctxt", block, re.M):
            continue
        parts: dict[str, list[str]] = {}
        cur = None
        for line in block.splitlines():
            m = re.match(r'^(msgid|msgstr|msgid_plural|msgstr\[0\])\s+"(.*)"\s*$', line)
            cont = re.match(r'^\s*"(.*)"\s*$', line)
            if m:
                cur = m.group(1)
                parts[cur] = [m.group(2)]
            elif cur and cont:
                parts[cur].append(cont.group(1))

            elif not line.startswith("#"):
                cur = None
        msgid = _unescape("".join(parts.get("msgid", [])))
        msgstr = _unescape("".join(parts.get("msgstr", parts.get("msgstr[0]", []))))
        if msgid and msgstr:
            out[msgid] = msgstr
    return out


def main(src: Path) -> None:
    cpp = (src / "src" / "libslic3r" / "PrintConfig.cpp").read_text(encoding="utf-8")
    layout = tab_layout((src / "src" / "slic3r" / "GUI" / "Tab.cpp").read_text(encoding="utf-8"))
    layout_defs = option_defs(cpp, {k for *_, k in layout}, required=False)
    catalog = {key: {"target": target, "page": page, "group": group, "type": d["type"],
                     "values": list(d["values"]) if d["type"] == "enum" else [], "min": d["min"], "max": d["max"]}
               for target, page, group, key in layout
               if (d := layout_defs.get(key)) and d["type"] and d["label"] != key and key not in NOT_SETTINGS}
    CATALOG.write_text(json.dumps({"source": "OrcaSlicer v2.5.3", "settings": catalog}, ensure_ascii=False,
                                  indent=1) + "\n", encoding="utf-8")
    print("catalogue", len(catalog))
    defs = {**{k: layout_defs[k] for k in catalog}, **option_defs(cpp, used_keys())}
    pages = sorted({e["page"] for e in catalog.values()})
    groups = sorted({e["group"] for e in catalog.values() if e["group"]})
    OUT.mkdir(parents=True, exist_ok=True)
    for po in sorted((src / "localization" / "i18n").glob("*/OrcaSlicer_*.po")):
        code = po.parent.name
        tr = read_po(po)

        def t(s: str | None) -> str | None:
            return None if s is None else tr.get(s, s)

        settings = {key: {"label": t(d["label"]), "qualifier": t(QUALIFIERS.get(key)), "unit": t(d["unit"]),
                          "values": {v: t(lab) for v, lab in d["values"].items()}}
                    for key, d in sorted(defs.items())}
        text = json.dumps({"source": "OrcaSlicer v2.5.3", "settings": settings,
                           "pages": {p: t(p) for p in pages}, "groups": {g: t(g) for g in groups}},
                          ensure_ascii=False, indent=2)
        (OUT / f"{code}.json").write_text(text + "\n", encoding="utf-8")
        print(code, len(settings))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]))
