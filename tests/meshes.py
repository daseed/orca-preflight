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
