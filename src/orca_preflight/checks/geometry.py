"""Détecteurs géométriques vectorisés (numpy) sur des triangles (n,3,3) en repère monde, Z vers le haut."""
from __future__ import annotations

import numpy as np
from numpy.typing import ArrayLike, NDArray

DEFAULT_TREE_THRESHOLD_DEG = 30.0   # Orca : seuil 0 ⇒ 30° pour les supports arborescents

Floats = NDArray[np.float64]


def _triangles(tris: ArrayLike) -> Floats:
    return np.asarray(tris, dtype=np.float64).reshape(-1, 3, 3)


def _prep(tris: ArrayLike) -> tuple[Floats, Floats, Floats]:
    """(triangles, normales unitaires, aires)."""
    t = _triangles(tris)
    if len(t) == 0:
        return t, np.zeros((0, 3)), np.zeros(0)
    cross = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    norm = np.linalg.norm(cross, axis=1)
    ok = norm > 1e-12
    normals = np.zeros_like(cross)
    normals[ok] = cross[ok] / norm[ok, None]
    return t, normals, 0.5 * norm


def overhang(tris: ArrayLike, threshold_deg: float, bed_tol: float) -> tuple[float, float]:
    """(aire mm² en surplomb, angle de surplomb max en degrés depuis la verticale).

    Face en surplomb : orientée vers le bas, pente par rapport à l'horizontale < seuil, pas posée sur le plateau."""
    t, n, area = _prep(tris)
    if len(t) == 0:
        return 0.0, 0.0
    thr = threshold_deg if threshold_deg and threshold_deg > 0 else DEFAULT_TREE_THRESHOLD_DEG
    zmin = t[..., 2].min()
    slope = np.degrees(np.arccos(np.clip(-n[:, 2], -1.0, 1.0)))   # 0 = horizontale vers le bas
    off_bed = t[..., 2].max(axis=1) > zmin + bed_tol   # une face inclinée qui touche le plateau reste un surplomb
    mask = (n[:, 2] < 0) & (slope < thr) & off_bed & (area > 0)
    if not mask.any():
        return 0.0, 0.0
    return float(area[mask].sum()), float(90.0 - slope[mask].min())


def contact_area(tris: ArrayLike, bed_tol: float) -> float:
    t, n, area = _prep(tris)
    if len(t) == 0:
        return 0.0
    zmin = t[..., 2].min()
    mask = (n[:, 2] < -0.99) & (t[..., 2].max(axis=1) <= zmin + bed_tol)
    return float(area[mask].sum())


def slenderness(tris: ArrayLike) -> float:
    t = _triangles(tris)
    if len(t) == 0:
        return 0.0
    pts = t.reshape(-1, 3)
    size = pts.max(axis=0) - pts.min(axis=0)
    base = min(size[0], size[1])
    return float(size[2] / base) if base > 0 else 0.0


def flat_top_area(tris: ArrayLike) -> float:
    t, n, area = _prep(tris)
    if len(t) == 0:
        return 0.0
    return float(area[n[:, 2] > 0.99].sum())
