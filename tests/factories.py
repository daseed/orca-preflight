"""Construction directe de Snapshot (sans orca) pour les tests des contrôles."""
from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING

from orca_preflight.types import FilamentSlot, Finding, ObjectInfo, Snapshot

if TYPE_CHECKING:
    from orca_preflight.types import Triangles

PROCESS = {"layer_height": "0.12", "outer_wall_speed": "60", "inner_wall_speed": "100",
           "outer_wall_acceleration": "1000", "ironing_type": "no ironing", "enable_support": "0",
           "support_type": "tree(auto)", "support_threshold_angle": "30", "brim_type": "auto_brim",
           "brim_width": "5"}
PRINTER = {"nozzle_diameter": "0.4", "machine_max_speed_x": "500,200", "machine_max_speed_y": "500,200",
           "machine_max_acceleration_extruding": "20000,20000"}
NAMES = {"PLA": "Bambu PLA Basic @BBL X1C", "PETG": "Bambu PETG HF @BBL X1C", "TPU": "Bambu TPU 95A @BBL X1C",
         "ABS": "Bambu ABS @BBL X1C", "SILK": "Bambu PLA Silk @BBL X1C"}


def fil(slot: int = 1, kind: str = "PLA", fan: str = "100", system: dict[str, str] | None = None,
        **cfg: str) -> FilamentSlot:
    ftype = "PLA" if kind == "SILK" else kind
    config = {"filament_type": ftype, "filament_vendor": "Bambu Lab", "fan_max_speed": fan, **cfg}
    return FilamentSlot(slot=slot, name=NAMES[kind], filament_type=ftype, vendor="Bambu Lab",
                        chain_names=[NAMES[kind]], config=config, system_config=system)


def obj(name: str = "o", triangles: list[Triangles] | Triangles | None = None,
        overrides: dict[str, str] | None = None, painted: bool = False, enforcer: bool = False,
        slots: Iterable[int] = (1,)) -> ObjectInfo:
    """`triangles` : un tableau (une seule instance) ou un tableau par instance."""
    per_instance = triangles if triangles is None or isinstance(triangles, list) else [triangles]
    return ObjectInfo(name=name, overrides=dict(overrides or {}), support_painted=painted,
                      has_support_enforcer=enforcer, slots=set(slots), triangles=per_instance)



def snap(process: dict[str, str] | None = None, printer: dict[str, str] | None = None,
         filaments: list[FilamentSlot] | None = None, objects: list[ObjectInfo] | None = None,
         process_system: dict[str, str] | None = None, numpy_available: bool = True,
         wall_slots: Iterable[int] = (), support_slots: Iterable[int] = ()) -> Snapshot:
    """`wall_slots` vide : tous les filaments comptent pour le Traitement."""
    return Snapshot(process_name="P", process={**PROCESS, **(process or {})}, process_system=process_system,
                    printer={**PRINTER, **(printer or {})}, filaments=filaments or [fil()],
                    objects=objects or [], numpy_available=numpy_available, fingerprint="fp",
                    wall_slots=set(wall_slots), support_slots=set(support_slots))


def one(findings: list[Finding], rule_id: str) -> Finding:
    got = [f for f in findings if f.rule_id == rule_id]
    assert len(got) == 1, [f.rule_id for f in findings]
    return got[0]
