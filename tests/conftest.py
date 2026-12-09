import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "fake_orca"))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "src"))

import pytest  # noqa: E402


@pytest.fixture
def fake(tmp_path):
    import orca
    orca._reset(str(tmp_path))
    return orca._state


import json  # noqa: E402

FIX = os.path.join(HERE, "fixtures", "presets")


def load_fixture(stem: str) -> dict:
    d = json.load(open(os.path.join(FIX, stem + ".json"), encoding="utf-8"))
    return {"name": d["name"], "config": dict(d["config"]), "is_system": True}


@pytest.fixture
def x1c(fake):
    """Projet type : X1C, 0.20mm Standard, PLA Basic en slot 1."""
    fake.set_printer(load_fixture("Bambu_Lab_X1_Carbon_0_4_nozzle"))
    fake.set_process(load_fixture("0_20mm_Standard_BBL_X1C"))
    fake.set_filaments([load_fixture("Bambu_PLA_Basic_BBL_X1C")])
    return fake
