import json
import re

import pytest
from orca_preflight import i18n, languages
from orca_preflight.rules.loader import load_ruleset, validate_overlay

VAR = re.compile(r"\{(\w+)\}")
HAND = ("ui", "validation")


@pytest.fixture
def fake_dir(tmp_path, monkeypatch):
    for code, ui in (("en", {"a": "A {x}", "b": "B"}), ("fr", {"a": "Afr {x}"}), ("de", {"a": "Ade {x}", "b": "Bde"}),
                     ("pt_BR", {"a": "Apt {x}", "b": "Bpt"})):
        (tmp_path / f"{code}.json").write_text(json.dumps({"meta": {"name": code}, "ui": ui}), encoding="utf-8")
    monkeypatch.setattr(languages, "DIR", tmp_path)
    languages.clear_cache()
    yield tmp_path
    languages.clear_cache()


@pytest.mark.parametrize("orca_lang, code", [("fr_FR", "fr"), ("de_DE", "de"), ("pt_BR", "pt_BR"), ("pt_PT", "en"),
                                             ("zh_HK", "en"), ("", "en"), (None, "en"), ("de", "de")])
def test_resolve(fake_dir, orca_lang, code):
    assert languages.resolve(orca_lang) == code


def test_fallback_to_english_per_text(fake_dir):
    assert languages.text("fr", "ui", "a") == "Afr {x}"
    assert languages.text("fr", "ui", "b") == "B"          # absent en fr : anglais
    assert languages.text("xx", "ui", "b") == "B"          # langue inconnue : anglais
    assert languages.text("fr", "ui", "zz") is None
    assert languages.section("fr", "ui") == {"a": "Afr {x}", "b": "B"}


def test_shipped_languages_have_english_keys_and_variables():
    en = {s: languages.raw("en").get(s, {}) for s in HAND}
    assert en["ui"] and en["validation"]
    for code in languages.available():
        data = languages.raw(code)
        assert data["meta"]["name"], code
        for s in HAND:
            assert set(data.get(s, {})) == set(en[s]), (code, s)
            for k, v in data[s].items():
                assert v.strip(), (code, s, k)
                assert sorted(VAR.findall(v)) == sorted(VAR.findall(en[s][k])), (code, s, k)


def test_i18n_reads_language_files():
    assert i18n.t("fr", "tab_rules") == "Règles"
    assert i18n.t("en", "tab_rules") == "Rules"
    assert i18n.lang_from("fr_FR") == "fr" and i18n.lang_from("de_DE") in ("de", "en")


def test_validation_codes_translated_by_language():
    errs = validate_overlay({"profiles": {"petg": {"rules": {"fan_max_speed": {"levels": {"hq": {"min": 90, "max": 20}}}}}}},
                            load_ruleset())
    assert errs == {"petg/fan_max_speed/hq": "min_gt_max"}
    assert languages.text("fr", "validation", "min_gt_max") == "min supérieur à max"
    assert languages.text("en", "validation", "min_gt_max") == "min greater than max"
