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
