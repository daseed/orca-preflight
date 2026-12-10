"""Extrait d'Orca les libellés des réglages visés par les règles, pour chaque langue d'Orca.

Usage : python scripts/extract_orca_labels.py ORCA_SRC
  ORCA_SRC : clone d'OrcaSlicer au tag de la version visée (v2.5.3), avec au moins
  src/libslic3r/PrintConfig.cpp et localization/i18n/*/OrcaSlicer_*.po

Écrit src/orca_preflight/languages/orca/<code>.json :
  {"settings": {clé: {"label", "qualifier", "unit", "values": {valeur: libellé}}}}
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


def option_defs(cpp: str, keys: set[str]) -> dict[str, OptionDef]:
    out: dict[str, OptionDef] = {}
    for key in sorted(keys):
        m = re.search(r'this->add(?:_nullable)?\("%s",\s*(\w+)\)(.*?)(?=this->add(?:_nullable)?\()' % re.escape(key),
                      cpp, re.S)
        if not m:
            raise SystemExit(f"réglage introuvable dans PrintConfig.cpp : {key}")
        kind, block = m.group(1), m.group(2)
        label = re.search(r'def->label\s*=\s*L\("((?:[^"\\]|\\.)*)"\)', block)
        side = re.search(r'def->sidetext\s*=\s*(?:L\()?(?:u8)?"((?:[^"\\]|\\.)*)"', block)
        vals = re.findall(r'enum_values\.(?:push_back|emplace_back)\("((?:[^"\\]|\\.)*)"\)', block)
        labs = re.findall(r'enum_labels\.(?:push_back|emplace_back)\((?:L\()?"((?:[^"\\]|\\.)*)"', block)
        values = dict(zip(vals, labs)) if len(vals) == len(labs) else {}
        if kind == "coBool":
            values = dict(BOOL_VALUES)
        out[key] = {"label": _unescape(label.group(1)) if label else key,
                    "unit": _unescape(side.group(1)) if side else None,
                    "values": {v: _unescape(lab) for v, lab in values.items()}}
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
    defs = option_defs((src / "src" / "libslic3r" / "PrintConfig.cpp").read_text(encoding="utf-8"), used_keys())
    OUT.mkdir(parents=True, exist_ok=True)
    for po in sorted((src / "localization" / "i18n").glob("*/OrcaSlicer_*.po")):
        code = po.parent.name
        tr = read_po(po)

        def t(s: str | None) -> str | None:
            return None if s is None else tr.get(s, s)

        settings = {key: {"label": t(d["label"]), "qualifier": t(QUALIFIERS.get(key)), "unit": t(d["unit"]),
                          "values": {v: t(lab) for v, lab in d["values"].items()}}
                    for key, d in defs.items()}
        text = json.dumps({"source": "OrcaSlicer v2.5.3", "settings": settings}, ensure_ascii=False, indent=2)
        (OUT / f"{code}.json").write_text(text + "\n", encoding="utf-8")
        print(code, len(settings))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]))
