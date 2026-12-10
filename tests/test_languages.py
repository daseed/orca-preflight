import json
import re
import string
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from orca_preflight import i18n, languages
from orca_preflight.rules.loader import load_ruleset, validate_overlay
from orca_preflight.types import JSONObject, is_object


VAR = re.compile(r"\{(\w+)\}")


@pytest.fixture
def fake_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    for code, ui in (("en", {"a": "A {x}", "b": "B"}), ("fr", {"a": "Afr {x}"}), ("de", {"a": "Ade {x}", "b": "Bde"}),
                     ("pt_BR", {"a": "Apt {x}", "b": "Bpt"})):
        (tmp_path / f"{code}.json").write_text(json.dumps({"meta": {"name": code}, "ui": ui}), encoding="utf-8")
    monkeypatch.setattr(languages, "DIR", tmp_path)
    languages.clear_cache()
    yield tmp_path
    languages.clear_cache()


@pytest.mark.parametrize("orca_lang, code", [("fr_FR", "fr"), ("de_DE", "de"), ("pt_BR", "pt_BR"), ("pt_PT", "en"),
                                             ("zh_HK", "en"), ("", "en"), (None, "en"), ("de", "de")])
def test_resolve(fake_dir: Path, orca_lang: str | None, code: str):
    assert languages.resolve(orca_lang) == code


def test_fallback_to_english_per_text(fake_dir: Path):
    assert languages.text("fr", "ui", "a") == "Afr {x}"
    assert languages.text("fr", "ui", "b") == "B"          # absent en fr : anglais
    assert languages.text("xx", "ui", "b") == "B"          # langue inconnue : anglais
    assert languages.text("fr", "ui", "zz") is None
    assert languages.section("fr", "ui") == {"a": "Afr {x}", "b": "B"}


def _flat(d: JSONObject, prefix: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in d.items():
        if is_object(v):
            out.update(_flat(v, f"{prefix}{k}."))
        else:
            out[f"{prefix}{k}"] = v
    return out


TRANSLATED = ["cs", "de", "en", "es", "fr", "it", "ja", "ko", "nl", "pl", "pt_BR", "ru", "sv", "tr", "uk", "zh_CN",
              "zh_TW"]


def test_translated_languages_shipped():
    assert languages.available() == TRANSLATED


def test_shipped_languages_have_english_keys_and_variables():
    en = _flat({k: v for k, v in languages.raw("en").items() if k != "meta"})
    assert any(k.startswith("ui.") for k in en) and any(k.startswith("rules.model.") for k in en)
    for code in languages.available():
        data = languages.raw(code)
        assert data["meta"]["name"] and data["meta"]["label_separator"], code
        flat = _flat({k: v for k, v in data.items() if k != "meta"})
        assert set(flat) == set(en), (code, set(flat) ^ set(en))
        for k, v in flat.items():
            assert isinstance(v, str) and v.strip(), (code, k)
            assert sorted(VAR.findall(v)) == sorted(VAR.findall(en[k])), (code, k)
            list(string.Formatter().parse(v))   # accolade isolée : ValueError, comme au formatage


def test_resolve_accepts_orca_only_languages():
    assert languages.resolve("hu_HU") == "hu" and languages.resolve("th_TH") == "th"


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
