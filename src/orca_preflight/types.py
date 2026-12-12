"""Types partagés par tout le plugin (aucune dépendance à l'API orca)."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING, Any, TypeGuard

if TYPE_CHECKING:   # numpy n'est requis qu'à l'analyse des objets
    import numpy as np
    from numpy.typing import NDArray

    type Triangles = NDArray[np.float64]   # (n,3,3) en repère monde

type JSONObject = dict[str, Any]   # objet JSON lu sur disque ou reçu de la page


def is_object(v: object) -> TypeGuard[JSONObject]:
    """`v` est-il un objet JSON (clés chaînes) ?"""
    return isinstance(v, dict)


def as_object(v: object) -> JSONObject:
    """`v` s'il est un objet JSON, sinon un objet vide."""
    return v if is_object(v) else {}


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
    corrections: list[Correction]
    note: str | None = None
    object_name: str | None = None
    checked: bool = True
    slot: int | None = None   # slot filament visé par le constat (cible FILAMENT)
    changes: list[Change] = field(default_factory=list[Change])
    custom: bool = False   # constat d'une règle perso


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
    triangles: list[Triangles] | None = None  # un tableau par instance ; None sans numpy
    wall_slots: set[int] = field(default_factory=set[int])      # filaments des parois (la pièce elle-même)
    support_slots: set[int] = field(default_factory=set[int])   # filaments de support / d'interface dédiés


@dataclass
class Snapshot:
    process_name: str
    process: dict[str, str]
    process_system: dict[str, str] | None
    printer: dict[str, str]
    filaments: list[FilamentSlot]
    objects: list[ObjectInfo] = field(default_factory=list[ObjectInfo])
    numpy_available: bool = True
    fingerprint: str = ""
    # Filaments qui comptent pour un réglage Traitement (vides : tous les filaments, ex. snapshots de test)
    wall_slots: set[int] = field(default_factory=set[int])
    support_slots: set[int] = field(default_factory=set[int])
