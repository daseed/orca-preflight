from orca_preflight import labels, values
from orca_preflight.rules.loader import load_ruleset


def test_change_text_enum_fr():
    assert labels.change_text("brim_type", "auto_brim", "outer_only", "fr") == \
        "Type de bordure : Auto → Bordure extérieure uniquement"


def test_change_text_number_unit_en():
    assert labels.change_text("outer_wall_speed", "200", "60", "en") == "Outer wall (speed): 200 → 60 mm/s"


def test_change_text_no_current_and_no_proposal():
    assert labels.change_text("enable_support", None, "1", "fr") == "Activer les supports : → Oui"
    assert labels.change_text("layer_height", "0.28", None, "fr") == "Hauteur de couche : 0.28 mm → —"


def test_unknown_key_and_value_stay_raw():
    assert labels.change_text("foo_bar", "x", "y", "fr") == "foo_bar : x → y"
    assert labels.value_text("brim_type", "nouveau", "fr") == "nouveau"
    assert labels.label("foo_bar", "en") == "foo_bar"


def _used() -> list[tuple[str, str | None]]:
    """(clé, valeur) affichables par les règles livrées ; valeur None = la clé seule."""
    rs = load_ruleset()
    rules = [r for p in rs.profiles.values() for r in p.rules.values()] + list(rs.model_rules.values())
    out: list[tuple[str, str | None]] = []
    for r in rules:
        if r.key:
            out.append((r.key, None))
            for spec in r.levels.values():
                for v in [spec.get("propose"), *spec.get("avoid", [])]:
                    if v is not None:
                        out.append((r.key, v))
        for k, v in (r.correction or {}).items():
            out += [(k, None), (k, v)]
    return out


def test_every_rule_key_and_value_has_labels():
    used = _used()
    assert used
    for key, value in used:
        entry = labels.LABELS.get(key)
        assert entry and entry.get("fr") and entry.get("en"), key
        if value is not None and values.to_float(value) is None:
            assert value in entry.get("values", {}), (key, value)
