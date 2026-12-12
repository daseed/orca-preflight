import json
from importlib import resources
from pathlib import Path

import jsonschema
import pytest

from orca_preflight import catalog
from orca_preflight.rules.loader import load_ruleset

DATA = resources.files("orca_preflight.rules") / "data"
SCHEMA = json.loads((resources.files("orca_preflight.rules") / "schema.json").read_text())


def _filament_files():
    return sorted((DATA / "filaments").iterdir(), key=lambda p: p.name)


@pytest.mark.parametrize("path", _filament_files(), ids=lambda p: p.name)
def test_filament_profile_matches_schema(path: Path):
    jsonschema.validate(json.loads(path.read_text()), {**SCHEMA, "$ref": "#/$defs/profile"})


def test_model_rules_match_schema():
    jsonschema.validate(json.loads((DATA / "model.json").read_text()), {**SCHEMA, "$ref": "#/$defs/model"})


def test_expected_profiles_present():
    assert set(load_ruleset().profiles) == {"default", "pla", "pla-silk", "petg", "abs-asa", "tpu"}


def test_every_rule_has_fr_and_en():
    rs = load_ruleset()
    rules = [r for p in rs.profiles.values() for r in p.rules.values()] + list(rs.model_rules.values())
    for r in rules:
        for lang in ("fr", "en"):
            assert r.text[lang]["title"] and r.text[lang]["reason"], (r.id, lang)
            # règle liée à un réglage : libellé exact d'Orca ; règle modèle : libellé écrit à la main
            assert (catalog.display_label(r.key, lang) != r.key) if r.key else r.label[lang], (r.id, lang)


def test_extends_targets_exist_and_default_is_root():
    rs = load_ruleset()
    for p in rs.profiles.values():
        assert p.chain[-1] == "default"


WEIGHTS = {"name_contains": 4, "vendor": 2, "filament_type": 1}


def _spec(m: dict[str, list[str]]) -> int:
    return sum(w for k, w in WEIGHTS.items() if m.get(k))


def test_no_overlapping_profiles_with_same_specificity():
    profs = list(load_ruleset().profiles.values())
    for i, a in enumerate(profs):
        for b in profs[i + 1:]:
            if _spec(a.match) != _spec(b.match) or _spec(a.match) == 0:
                continue
            keys = [k for k in WEIGHTS if a.match.get(k)]
            if keys != [k for k in WEIGHTS if b.match.get(k)]:
                continue
            overlap = all({x.lower() for x in a.match[k]} & {x.lower() for x in b.match[k]} for k in keys)
            assert not overlap, (a.id, b.id)


def test_no_rule_silently_dropped():
    raw = {p.name: json.loads(p.read_text()) for p in _filament_files()}
    by_id = {d["id"]: d for d in raw.values()}
    rs = load_ruleset()
    for pid, prof in rs.profiles.items():
        expected: set[str] = set()

        for anc in prof.chain:
            expected |= set(by_id[anc]["rules"])
        assert set(prof.rules) == expected, pid
    model = json.loads((DATA / "model.json").read_text())["rules"]
    assert set(rs.model_rules) == set(model)


def test_profile_ids_unique_and_match_file_names():
    ids = [json.loads(p.read_text())["id"] for p in _filament_files()]
    assert len(ids) == len(set(ids))
    for p in _filament_files():
        assert json.loads(p.read_text())["id"] == p.name[:-5]


def test_root_rules_have_required_fields():
    d = json.loads((DATA / "filaments" / "default.json").read_text())
    for rid, r in d["rules"].items():
        assert {"target", "key", "kind", "levels", "severity"} <= set(r), rid


def test_rule_files_hold_no_text():
    # les textes vivent dans languages/<code>.json
    for path in [*_filament_files(), DATA / "model.json"]:
        d = json.loads(path.read_text())
        assert "label" not in d, path.name
        for rid, r in d.get("rules", {}).items():
            assert not {"label", "text"} & set(r), (path.name, rid)


def test_texts_follow_profile_chain():
    rs = load_ruleset()
    silk = rs.profiles["pla-silk"].rules["outer_wall_speed"]
    assert "Silk" in silk.text["fr"]["title"] and "Silk" in silk.text["en"]["title"]
    assert rs.profiles["petg"].rules["outer_wall_speed"].text == rs.profiles["default"].rules["outer_wall_speed"].text
    assert rs.model_rules["tall_thin"].label["en"]
    assert rs.profiles["pla"].label["fr"] == "PLA"
