import os
import sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "fake_orca"))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "src"))

import json

import orca
import pytest


@pytest.fixture
def fake(tmp_path: Path) -> orca.State:
    return orca.reset(str(tmp_path))


FIX = os.path.join(HERE, "fixtures", "presets")


def load_fixture(stem: str) -> orca.PresetSpec:
    with open(os.path.join(FIX, stem + ".json"), encoding="utf-8") as f:
        d = json.load(f)
    return {"name": d["name"], "config": dict(d["config"]), "is_system": True}


@pytest.fixture
def x1c(fake: orca.State) -> orca.State:
    """Projet type : X1C, 0.20mm Standard, PLA Basic en slot 1."""
    fake.set_printer(load_fixture("Bambu_Lab_X1_Carbon_0_4_nozzle"))
    fake.set_process(load_fixture("0_20mm_Standard_BBL_X1C"))
    fake.set_filaments([load_fixture("Bambu_PLA_Basic_BBL_X1C")])
    return fake


@pytest.fixture(autouse=True)
def _selftest_lang_fr():
    """Les textes de l'auto-test suivent une langue globale au processus : français par défaut dans les tests."""
    from orca_preflight.selftest import texts
    texts.set_lang("fr")
    yield
    texts.set_lang("fr")
