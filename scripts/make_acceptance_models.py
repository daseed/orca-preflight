"""Génère les modèles STL de recette (chacun déclenche une règle précise) dans le dossier donné.

Usage : uv run --python 3.12 --with numpy python scripts/make_acceptance_models.py DOSSIER
"""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tests"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tests", "fake_orca"))
from meshes import Mesh, box, cube, merge, mushroom, pin, plate_top  # noqa: E402


def write_stl(path: str, mesh: Mesh, name: str) -> None:
    v, t = mesh
    tri = np.asarray(v, dtype=float)[np.asarray(t)]
    tri[..., 2] -= tri[..., 2].min()   # posé sur le plateau
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.linalg.norm(n, axis=1)[:, None]
    with open(path, "w") as f:
        f.write(f"solid {name}\n")
        for nn, tt in zip(n, tri):
            f.write(f"facet normal {nn[0]:e} {nn[1]:e} {nn[2]:e}\nouter loop\n")
            for p in tt:
                f.write(f"vertex {p[0]:e} {p[1]:e} {p[2]:e}\n")
            f.write("endloop\nendfacet\n")
        f.write(f"endsolid {name}\n")


def tilted(mesh: Mesh, deg: float) -> Mesh:

    v, t = mesh
    a = math.radians(deg)
    rot = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
    return np.asarray(v, dtype=float) @ rot.T, t


MODELS = {
    "1_champignon_surplomb": mushroom(),                     # BLOQUANT : surplombs sans supports
    "2_tige_fine": pin(),                                    # CONSEILLÉ : pièce élancée / petit contact sans bordure
    "3_plaque_dessus_plat": plate_top(),                     # INFO (UHQ) : grand dessus plat sans lissage
    "4_plaque_inclinee_10deg": tilted(box(0, 0, 0, 40, 40, 2), 10),  # BLOQUANT : dessous incliné touchant le plateau
    "5_cube_temoin": cube(20),                               # aucune règle modèle
    "6_pont": merge(box(0, 0, 0, 5, 5, 10), box(25, 0, 0, 30, 5, 10), box(0, 0, 10, 30, 5, 12)),
}

out = sys.argv[1]
os.makedirs(out, exist_ok=True)
for name, mesh in MODELS.items():
    write_stl(os.path.join(out, name + ".stl"), mesh, name)
    print(name + ".stl")
