"""Fabriques de maillages de test (sommets, indices) et d'objets du faux orca."""
import numpy as np


def box(x0, y0, z0, x1, y1, z1):
    v = np.array([[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0],
                  [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]], dtype=float)
    # faces orientées vers l'extérieur (règle de la main droite)
    t = np.array([[0, 2, 1], [0, 3, 2],      # bas  (-z)
                  [4, 5, 6], [4, 6, 7],      # haut (+z)
                  [0, 1, 5], [0, 5, 4],      # -y
                  [2, 3, 7], [2, 7, 6],      # +y
                  [1, 2, 6], [1, 6, 5],      # +x
                  [3, 0, 4], [3, 4, 7]])     # -x
    return v, t


def cube(size=20.0, z0=0.0):
    return box(0, 0, z0, size, size, z0 + size)


def merge(*meshes):
    vs, ts, off = [], [], 0
    for v, t in meshes:
        vs.append(v)
        ts.append(t + off)
        off += len(v)
    return np.concatenate(vs), np.concatenate(ts)


def translation(dx=0.0, dy=0.0, dz=0.0):
    m = np.eye(4)
    m[:3, 3] = [dx, dy, dz]
    return m


def fake_object(name="obj", mesh=None, extruder=0, config=None, instance_matrix=None, printable=True,
                support_painted=False, extra_volumes=(), inside=True, mm_painted=False):
    import orca
    v, t = mesh if mesh is not None else cube()
    part = orca.ModelVolume(orca.TriangleMesh(v, t), extruder=extruder)
    part._mm_painted = mm_painted
    vols = [part] + list(extra_volumes)
    inst = [orca.ModelInstance(instance_matrix, printable, inside)]
    return orca.ModelObject(name, vols, inst, config=config, support_painted=support_painted)


def tris(mesh):
    """(sommets, indices) → tableau (n,3,3) float64, comme Snapshot.ObjectInfo.triangles."""
    v, t = mesh
    return np.asarray(v, dtype=float)[np.asarray(t)]


def mushroom():
    """Tige 5×5×20 centrée sous un chapeau 30×30×3 : dessous du chapeau en surplomb horizontal (900 mm², maillages superposés)."""
    return merge(box(12.5, 12.5, 0, 17.5, 17.5, 20), box(0, 0, 20, 30, 30, 23))


def bridge():
    """Deux piliers 5×5×10 reliés par un tablier 30×5×2 : dessous du tablier en surplomb entre les piliers."""
    return merge(box(0, 0, 0, 5, 5, 10), box(25, 0, 0, 30, 5, 10), box(0, 0, 10, 30, 5, 12))


def pin(d=4.0, h=40.0):
    return box(0, 0, 0, d, d, h)


def plate_top():
    return box(0, 0, 0, 80, 80, 2)


def ramp(angle_deg):
    """Prisme dont la face inférieure inclinée fait `angle_deg` avec l'horizontale (surplomb en pente)."""
    import math
    L = 20.0
    hgt = L * math.tan(math.radians(angle_deg))
    z0 = 5.0
    v = np.array([[0, 0, z0], [L, 0, z0 + hgt], [L, 10, z0 + hgt], [0, 10, z0],
                  [0, 0, z0 + hgt + 2], [L, 0, z0 + hgt + 2], [L, 10, z0 + hgt + 2], [0, 10, z0 + hgt + 2]], float)
    t = np.array([[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7], [0, 1, 5], [0, 5, 4],
                  [2, 3, 7], [2, 7, 6], [1, 2, 6], [1, 6, 5], [3, 0, 4], [3, 4, 7]])
    base = box(0, 0, 0, 2, 10, z0)
    return merge(base, (v, t))
