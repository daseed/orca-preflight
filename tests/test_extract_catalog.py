"""Extraction du catalogue des réglages depuis les sources d'Orca (scripts/extract_orca_labels.py)."""
from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "extract_orca_labels.py"


def _script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("extract_orca_labels", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


EX = _script()

TAB = '''
void TabPrint::build()
{
    auto page = add_options_page(L("Quality"), "custom-gcode_quality");
        auto optgroup = page->new_optgroup(L("Layer height"), L"param_layer_height");
        optgroup->append_single_option_line("layer_height","quality_settings_layer_height");
        // optgroup->append_single_option_line("commented_out");
        Line line = { L("Bridge"), L("tooltip") };
        line.append_option(optgroup->get_option("bridge_speed", 0));
        optgroup->append_line(line);
    page = add_options_page(L("Others"), "custom-gcode_other");
        optgroup = page->new_optgroup(L("G-code output"), L"param_gcode");
        optgroup->append_single_option_line("reduce_infill_retraction");
        optgroup->append_single_option_line("layer_height");
    page = add_options_page(L("Notes"), "note");
        optgroup = page->new_optgroup(L("Notes"), L"note");
        optgroup->append_single_option_line("notes");
}

void TabPrintModel::build()
{
    auto page = add_options_page(L("Frequent"), "empty");
        auto optgroup = page->new_optgroup(L("Frequent"), L"x");
        optgroup->append_single_option_line("model_only");
}

void TabFilament::add_filament_overrides_page()
{
    PageShp page = add_options_page(L("Setting Overrides"), "x");
        auto optgroup = page->new_optgroup(L("Retraction"), L"x");
        optgroup->append_single_option_line("filament_retraction_length");
}

void TabFilament::build()
{
    auto page = add_options_page(L("Cooling"), "custom-gcode_cooling_fan");
        auto optgroup = page->new_optgroup(L("Part cooling fan"), L"param_cooling_part_fan");
        optgroup->append_single_option_line("fan_max_speed");
    page = add_options_page(L("Advanced"), "custom-gcode_advanced");
        optgroup = page->new_optgroup(L("Filament start G-code"), L"x");
        optgroup->append_single_option_line("filament_start_gcode");
}

void TabPrinter::build()
{
}
'''


def test_tab_layout_pages_groups_keys():
    got = EX.tab_layout(TAB)
    assert got == [("process", "Quality", "Layer height", "layer_height"),
                   ("process", "Quality", "Layer height", "bridge_speed"),
                   ("process", "Others", "G-code output", "reduce_infill_retraction"),
                   ("filament", "Cooling", "Part cooling fan", "fan_max_speed")]


def test_tab_layout_skips_other_builders():
    keys = [k for *_, k in EX.tab_layout(TAB)]
    for k in ("commented_out", "model_only", "filament_retraction_length", "notes", "filament_start_gcode"):
        assert k not in keys


CPP = '''
    def = this->add("a_float", coFloat);
    def->label = L("A float");
    def->sidetext = L("mm");
    def->min = 0;
    def->max = 100;
    def = this->add("a_floats", coFloats);
    def->label = L("Floats");
    def = this->add("an_int", coInt);
    def->label = L("Int");
    def->min = -2;
    def = this->add("ints", coInts);
    def->label = L("Ints");
    def = this->add("pct", coPercent);
    def->label = L("Pct");
    def = this->add("pcts", coPercents);
    def->label = L("Pcts");
    def = this->add("flag", coBool);
    def->label = L("Flag");
    def = this->add_nullable("flags", coBools);
    def->label = L("Flags");
    def = this->add("choice", coEnum);
    def->label = L("Choice");
    def->enum_values.push_back("aligned");
    def->enum_values.push_back("random");
    def->enum_labels.push_back(L("Aligned"));
    def->enum_labels.push_back(L("Random"));
    def = this->add("choices", coEnums);
    def->label = L("Choices");
    def = this->add("fop", coFloatOrPercent);
    def->label = L("FOP");
    def = this->add("fops", coFloatsOrPercents);
    def->label = L("FOPs");
    def = this->add("txt", coString);
    def->label = L("Txt");
    def = this->add("txts", coStrings);
    def->label = L("Txts");
    def = this->add("pts", coPoints);
    def->label = L("Pts");
    def = this->add("end", coBool);
'''


def test_option_types():
    keys = {"a_float", "a_floats", "an_int", "ints", "pct", "pcts", "flag", "flags", "choice", "choices", "fop",
            "fops", "txt", "txts", "pts"}
    d = EX.option_defs(CPP, keys)
    types = {k: d[k]["type"] for k in keys}
    assert types == {"a_float": "float", "a_floats": "float", "an_int": "int", "ints": "int", "pct": "percent",
                     "pcts": "percent", "flag": "bool", "flags": "bool", "choice": "enum", "choices": "enum",
                     "fop": "", "fops": "", "txt": "", "txts": "", "pts": ""}
    assert d["a_float"]["min"] == 0.0 and d["a_float"]["max"] == 100.0
    assert d["an_int"]["min"] == -2.0 and d["an_int"]["max"] is None
    assert d["choice"]["values"] == {"aligned": "Aligned", "random": "Random"}
