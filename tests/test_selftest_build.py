"""Le paquet d'auto-test n'entre que dans le wheel de test (ORCA_PREFLIGHT_SELFTEST=1)."""
from __future__ import annotations

import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MARKER = "orca_preflight/selftest/__init__.py"


def _build(out: Path, selftest: bool) -> list[str]:
    env = {k: v for k, v in os.environ.items() if k != "ORCA_PREFLIGHT_SELFTEST"}
    if selftest:
        env["ORCA_PREFLIGHT_SELFTEST"] = "1"
    subprocess.run([sys.executable, "-m", "build", "--wheel", "--outdir", str(out), str(ROOT)],
                   env=env, check=True, capture_output=True)
    (whl,) = out.glob("*.whl")
    with zipfile.ZipFile(whl) as z:
        return z.namelist()


@pytest.mark.slow
def test_release_wheel_excludes_selftest(tmp_path: Path):
    names = _build(tmp_path, selftest=False)
    assert "orca_preflight/__init__.py" in names
    assert not any(n.startswith("orca_preflight/selftest/") for n in names)


@pytest.mark.slow
def test_selftest_wheel_includes_it(tmp_path: Path):
    assert MARKER in _build(tmp_path, selftest=True)
