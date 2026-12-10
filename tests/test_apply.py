from typing import cast

import orca

import pytest
from conftest import load_fixture
from orca_preflight.apply import apply_corrections
from orca_preflight.types import Correction, Target

P, F = Target.PROCESS, Target.FILAMENT


@pytest.fixture
def two(x1c: orca.State):
    x1c.set_filaments([load_fixture("Bambu_PLA_Basic_BBL_X1C"), load_fixture("Bambu_PETG_HF_BBL_X1C")])
    return x1c


def test_process_then_filament_transactions(two: orca.State):
    cs = [Correction(F, "fan_max_speed", "90", 1), Correction(P, "outer_wall_speed", "60"),
          Correction(P, "brim_type", "outer_only")]
    r = apply_corrections(orca, cs)
    assert [w[0] for w in two.writes] == ["process", "process", "filament:1"]
    assert set(r.applied) == set(cs) and not r.failed and not r.deferred


def test_failed_transaction_does_not_block_others(two: orca.State):
    two.fail_commit_for = {"process"}
    proc, fil1 = Correction(P, "outer_wall_speed", "60"), Correction(F, "fan_max_speed", "90", 1)
    r = apply_corrections(orca, [proc, fil1])
    assert r.failed[0][0] == proc and r.failed[0][1] and r.applied == [fil1]


def test_invalid_enum_reported_as_failure(two: orca.State):
    r = apply_corrections(orca, [Correction(P, "brim_type", "bogus")])
    assert not r.applied and "bogus" in r.failed[0][1]


def test_bad_slot_reported_as_failure(two: orca.State):
    c = Correction(F, "fan_max_speed", "90", 7)
    r = apply_corrections(orca, [c])
    assert r.failed == [(c, r.failed[0][1])] and not two.writes


def test_shared_slot_warning(x1c: orca.State):
    pla = load_fixture("Bambu_PLA_Basic_BBL_X1C")
    x1c.set_filaments([pla, load_fixture("Bambu_PETG_HF_BBL_X1C"), pla])
    r = apply_corrections(orca, [Correction(F, "fan_max_speed", "90", 1)], lang="fr")
    assert len(r.shared_warnings) == 1 and "1, 3" in r.shared_warnings[0]


def test_duplicate_key_first_wins(two: orca.State):
    a, b = Correction(P, "outer_wall_speed", "60"), Correction(P, "outer_wall_speed", "80")
    r = apply_corrections(orca, [a, b])
    assert r.applied == [a] and two.writes == [("process", "outer_wall_speed", "60")]


def test_only_one_filament_preset_per_apply(two: orca.State):
    f1, f2 = Correction(F, "fan_max_speed", "90", 1), Correction(F, "fan_max_speed", "50", 2)
    r = apply_corrections(orca, [f2, f1])
    assert r.applied == [f1] and r.deferred == [f2]
    assert [w[0] for w in two.writes] == ["filament:1"]


def test_printer_target_refused(two: orca.State):
    class Fake:
        value = "printer"
    c = Correction(cast(Target, Fake), "nozzle_diameter", "0.6")   # cible invalide, volontairement
    r = apply_corrections(orca, [c])
    assert r.failed[0][0] is c and not two.writes
