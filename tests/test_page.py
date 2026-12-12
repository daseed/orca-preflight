import os
import re

from orca_preflight import i18n
from orca_preflight.ui import render_page

UI = os.path.join(os.path.dirname(__file__), "..", "src", "orca_preflight", "ui")


def test_page_is_self_contained():
    html = render_page()
    assert "<script>" in html and "<style>" in html and "window.orca.postMessage" in html
    assert not re.search(r"https?://", html)
    assert "/*__CSS__*/" not in html and "/*__JS__*/" not in html


def test_no_hard_coded_ui_text_in_js():
    js = open(os.path.join(UI, "page.js"), encoding="utf-8").read()
    for lang in ("fr", "en"):
        for key, text in i18n.ui(lang).items():
            literal = text.split("{")[0].strip()
            if not literal or re.fullmatch(r"[a-z_]+", literal):   # "min"/"max" sont aussi des clés du protocole
                continue
            assert f'"{literal}"' not in js and f"'{literal}'" not in js, (lang, key)
            if len(literal) >= 8:
                assert literal not in js, (lang, key)


def test_no_language_specific_separator_in_js():
    js = open(os.path.join(UI, "page.js"), encoding="utf-8").read()
    # le séparateur dépend de la langue (« : » espacé en français) : il vit dans les textes traduits
    assert not re.search(r'\+ *" ?: "', js)


def test_colors_only_from_orca_variables():
    css = open(os.path.join(UI, "page.css"), encoding="utf-8").read()
    # seules exceptions : les trois couleurs de gravité, déclarées une fois en variables --sev-*
    rest = re.sub(r"--sev-[a-z]+\s*:[^;]+;", "", re.sub(r"var\([^)]*\)", "", css))
    assert not re.search(r"#[0-9a-fA-F]{3,6}\b|rgba?\(", rest)


def test_page_polls_freshness_only_when_idle():
    # Orca ne signale pas une valeur modifiée dans Traitement : la page sonde, mais seulement avec une
    # analyse affichée, ni périmée, ni en cours, et page visible.
    js = open(os.path.join(UI, "page.js"), encoding="utf-8").read()
    m = re.search(r"function pollFresh\(\) \{(.*?)\n  \}", js, re.S)
    assert m, "pollFresh absent"
    body = m.group(1)
    for cond in ("S.analysis", "!S.stale", "!S.busy", "document.hidden"):
        assert cond in body
    assert 'cmd: "check_fresh"' in body
    assert re.search(r"setInterval\(pollFresh, \d+\)", js)
    assert 'addEventListener("focus", pollFresh)' in js


def test_rules_table_has_min_max_subheader():
    # recette : les cases de bornes n'étaient repérables que par leur placeholder ≥ / ≤
    html = render_page()
    assert 'id="rules-subhead"' in html
    js = open(os.path.join(UI, "page.js"), encoding="utf-8").read()
    assert 't("col_min")' in js and 't("col_max")' in js


def test_finding_title_prefixed_with_filament():
    js = open(os.path.join(UI, "page.js"), encoding="utf-8").read()
    assert "f.filament" in js


def test_bound_steppers_move_by_hundredths():
    # recette 0.1.5 : les flèches natives avançaient d'une unité (step "any") et étaient trop petites
    js = open(os.path.join(UI, "page.js"), encoding="utf-8").read()
    m = re.search(r"function boundInputs\(.*?\n  \}", js, re.S)
    assert m, "boundInputs absent"
    body = m.group(0)
    assert 'step: "any"' not in body and 'step: "0.01"' in body
    assert "STEP" in body and re.search(r"var STEP = 0\.01;", js)
    assert 'cls: "step"' in body
    css = open(os.path.join(UI, "page.css"), encoding="utf-8").read()
    assert "::-webkit-inner-spin-button" in css and ".step" in css


def test_nozzle_ratio_hints_sit_on_their_own_input_line():
    # recette 0.1.5 : « en multiple… ou en mm sur la 2e ligne » formait un seul bloc, pas en face des bonnes lignes
    js = open(os.path.join(UI, "page.js"), encoding="utf-8").read()
    assert 'cls: "muted hint"' in js and 't("unit_of", { unit: "mm" })' in js
    assert 'rowspan: "2"' in js
    css = open(os.path.join(UI, "page.css"), encoding="utf-8").read()
    assert re.search(r"\.hint \{[^}]*min-height: 30px", css)
    for lang in ("fr", "en"):
        assert "{nozzle}" in i18n.ui(lang)["unit_nozzle_ratio_now"]
    assert "ligne" not in i18n.ui("fr")["unit_nozzle_ratio_now"]
    assert "line" not in i18n.ui("en")["unit_nozzle_ratio_now"]
