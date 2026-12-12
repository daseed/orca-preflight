from orca_preflight import values, i18n


def test_first_and_float():
    assert values.first("100,nil,nil") == "100"
    assert values.to_float("0.4") == 0.4


def test_unparsable_values_are_skipped():
    for v in ["nil", "50%", "", "abc", "nil,100"]:
        assert values.to_float(v) is None


def test_replace_first_keeps_variants():
    assert values.replace_first("100,nil,nil", "60") == "60,nil,nil"
    assert values.replace_first("80", "60") == "60"


def test_lang_from():
    assert i18n.lang_from("fr_FR") == "fr" and i18n.lang_from("de_DE") == "de"
    assert i18n.lang_from("hu_HU") == "hu"   # non traduite : interface en anglais, réglages en hongrois
    assert i18n.lang_from("xx_XX") == "en"
    assert i18n.lang_from("") == "en"


def test_t_formats_and_falls_back_to_en():
    assert "3" in i18n.t("fr", "limited_by", profile="TPU", slot=3)
    assert i18n.t("xx", "model_unavailable") == i18n.t("en", "model_unavailable")


def test_format_number():
    assert values.format_number(60.0, 0) == "60"
    assert values.format_number(0.1234, 2) == "0.12"
    assert values.format_number(0.1, 2) == "0.1"


def test_format_number_no_negative_zero():
    assert values.format_number(-0.001, 2) == "0"


def test_strings_unescape_orca_cstyle():
    assert values.strings('"Bambu Lab"') == ["Bambu Lab"]
    assert values.strings("PLA;PETG") == ["PLA", "PETG"]
    assert values.strings('"a;b";"say \\"hi\\"";plain') == ["a;b", 'say "hi"', "plain"]
    assert values.strings('""') == [""] and values.strings("") == []
    assert values.first_string('"Bambu Lab";Polymaker') == "Bambu Lab"


def test_escape_strings_roundtrip():
    for lst in [["Bambu Lab"], ["PLA", "PETG"], ['x "y"', "a;b"], [""]]:
        assert values.strings(values.escape_strings(lst)) == lst


def test_to_percent():
    from orca_preflight.values import to_percent
    assert to_percent("15%") == 15.0
    assert to_percent("20%,nil") == 20.0
    assert to_percent("15") is None and to_percent("nil") is None and to_percent("") is None
