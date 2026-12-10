import numpy as np
import pytest

from meshes import box, bridge, cube, mushroom, pin, plate_top, ramp, tris
from orca_preflight.checks.geometry import contact_area, flat_top_area, overhang, slenderness


def test_cube_has_no_overhang():
    assert overhang(tris(cube(20, 0)), 30, 0.1)[0] == 0


def test_mushroom_overhang():
    area, ang = overhang(tris(mushroom()), 30, 0.1)
    assert area == pytest.approx(900, abs=1) and ang == pytest.approx(90, abs=1)


def test_bridge_overhang_detected():
    assert overhang(tris(bridge()), 30, 0.1)[0] > 90


def test_gentle_slope_is_not_overhang():
    # pente de 45° sous l'horizontale : au-dessus du seuil de 30° → imprimable sans support
    assert overhang(tris(ramp(45)), 30, 0.1)[0] == 0
    area, ang = overhang(tris(ramp(20)), 30, 0.1)
    assert area > 0 and ang == pytest.approx(70, abs=1)


def test_threshold_zero_means_30():
    assert overhang(tris(ramp(20)), 0, 0.1)[0] == overhang(tris(ramp(20)), 30, 0.1)[0]


def test_bed_faces_are_not_overhangs():
    assert overhang(tris(cube(20, 5)), 30, 0.1)[0] == 0   # cube posé à z=5 : sa base est le « plateau »


def test_contact_area_cube():
    assert contact_area(tris(cube(20, 0)), 0.1) == pytest.approx(400)


def test_contact_area_mushroom_is_stem_only():
    assert contact_area(tris(mushroom()), 0.1) == pytest.approx(25)


def test_pin_is_slender():
    assert slenderness(tris(pin())) == pytest.approx(10)
    assert slenderness(tris(cube())) == pytest.approx(1)


def test_flat_top():
    assert flat_top_area(tris(plate_top())) == pytest.approx(6400)


def test_float32_input_ok():
    t = tris(cube()).astype(np.float32)
    assert contact_area(t, 0.1) == pytest.approx(400, rel=1e-4)


def test_empty_mesh():
    e = np.zeros((0, 3, 3))
    assert overhang(e, 30, 0.1) == (0.0, 0.0) and contact_area(e, 0.1) == 0 and slenderness(e) == 0 and flat_top_area(e) == 0


def test_tilted_plate_touching_bed_is_overhang():
    import math
    a = math.radians(10)
    rot = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
    t = tris(box(0, 0, 0, 40, 40, 2)) @ rot.T
    t[..., 2] -= t[..., 2].min()
    area, angle = overhang(t, 30, 0.1)
    assert area > 1000 and angle == pytest.approx(80, abs=0.5)
