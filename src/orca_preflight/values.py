"""Lecture/écriture des valeurs sérialisées d'Orca (`opt_serialize`) : "80", "100,nil,nil", "50%"."""
from __future__ import annotations


def first(v: str) -> str:
    return (v or "").split(",")[0].strip()


def to_float(v: str) -> float | None:
    s = first(v)
    if not s or s == "nil" or s.endswith("%"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def replace_first(serialized: str, new_first: str) -> str:
    parts = (serialized or "").split(",")
    parts[0] = new_first
    return ",".join(parts)


def format_number(x: float, decimals: int) -> str:
    s = f"{round(x, decimals):.{decimals}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s
