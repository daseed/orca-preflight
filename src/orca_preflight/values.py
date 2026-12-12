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


def to_percent(v: str) -> float | None:
    """Valeur d'un réglage en pourcentage (« 15% » → 15.0) ; sans « % » ou illisible : None."""
    s = first(v)
    if not s.endswith("%"):
        return None
    try:
        return float(s[:-1])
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
    return "0" if s in ("-0", "") else s


_SPECIAL = set(' \t;\\"\r\n')


def strings(v: str) -> list[str]:
    """Inverse de `escape_strings_cstyle` d'Orca (listes de chaînes, ex. filament_vendor) :
    séparateur `;`, éléments complexes entre guillemets avec `\\` et `\"` échappés."""
    s = v or ""
    out: list[str] = []
    i, n = 0, len(s)
    if n == 0:
        return out
    while True:
        if i < n and s[i] == '"':
            i += 1
            buf: list[str] = []
            while i < n and s[i] != '"':
                if s[i] == "\\" and i + 1 < n:
                    i += 1
                    buf.append({"r": "\r", "n": "\n"}.get(s[i], s[i]))
                else:
                    buf.append(s[i])
                i += 1
            i += 1  # guillemet fermant
            out.append("".join(buf))
        else:
            j = s.find(";", i)
            j = n if j < 0 else j
            out.append(s[i:j])
            i = j
        if i < n and s[i] == ";":
            i += 1
            continue
        return out


def first_string(v: str) -> str:
    lst = strings(v)
    return lst[0] if lst else ""


def escape_strings(lst: list[str]) -> str:
    parts: list[str] = []
    for x in lst:
        if (len(lst) == 1 and x == "") or any(c in _SPECIAL for c in x):
            esc = x.replace("\\", "\\\\").replace('"', '\\"').replace("\r", "\\r").replace("\n", "\\n")
            parts.append(f'"{esc}"')
        else:
            parts.append(x)
    return ";".join(parts)
