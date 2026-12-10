"""Types partagés par tout le plugin (aucune dépendance à l'API orca)."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Level(str, Enum):
    STANDARD = "standard"
    HQ = "hq"
    UHQ = "uhq"


class Severity(str, Enum):
    BLOCKING = "blocking"
    ADVISED = "advised"
    INFO = "info"

    @property
    def rank(self) -> int:
        return {"blocking": 0, "advised": 1, "info": 2}[self.value]


class Target(str, Enum):
    PROCESS = "process"
    FILAMENT = "filament"


@dataclass(frozen=True)
class Correction:
    target: Target
    key: str
    value: str
    slot: int | None = None


@dataclass(frozen=True)
class Change:
    """Un réglage que le constat propose de changer, tel qu'affiché (valeurs brutes d'Orca)."""
    key: str
    current: str | None
    proposed: str | None


@dataclass
class Finding:
    id: str
    rule_id: str
    severity: Severity
    title: str
    reason: str
    key: str | None
    current: str | None
    proposed: str | None
    corrections: list[Correction]
    note: str | None = None
    object_name: str | None = None
    checked: bool = True
    slot: int | None = None   # slot filament visé par le constat (cible FILAMENT)
    changes: list[Change] = field(default_factory=list)


@dataclass
class FilamentSlot:
    slot: int
    name: str
    filament_type: str
    vendor: str
    chain_names: list[str]
    config: dict[str, str]
    system_config: dict[str, str] | None


@dataclass
class ObjectInfo:
    name: str
    overrides: dict[str, str]
    support_painted: bool
    has_support_enforcer: bool
    slots: set[int]
    triangles: Any = None  # np.ndarray (n,3,3) en repère monde, ou None


@dataclass
class Snapshot:
    process_name: str
    process: dict[str, str]
    process_system: dict[str, str] | None
    printer: dict[str, str]
    filaments: list[FilamentSlot]
    objects: list[ObjectInfo] = field(default_factory=list)
    numpy_available: bool = True
    fingerprint: str = ""
