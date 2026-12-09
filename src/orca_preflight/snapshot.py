"""SEUL module qui lit l'API orca : transforme l'état d'Orca en `Snapshot` (dataclasses pures).

Toutes les valeurs lues sont des chaînes sérialisées (`opt_serialize`)."""
from __future__ import annotations

import hashlib
import json

from . import values
from .rules.loader import RuleSet
from .types import FilamentSlot, ObjectInfo, Snapshot

_EXTRA_KEYS = {
    "nozzle_diameter", "machine_max_speed_x", "machine_max_speed_y", "machine_max_acceleration_extruding",
    "support_threshold_angle", "filament_type", "filament_vendor", "inherits", "extruder",
}
_MAX_CHAIN = 32


def useful_keys(ruleset: RuleSet) -> frozenset[str]:
    keys = set(_EXTRA_KEYS)
    for p in ruleset.profiles.values():
        keys.update(r.key for r in p.rules.values() if r.key)
    for r in ruleset.model_rules.values():
        keys.update(r.condition)
        keys.update(r.correction or {})
    return frozenset(keys)


def _read(preset, keys) -> dict[str, str]:
    out = {}
    for k in keys:
        v = preset.config_value(k)
        if v is not None:
            out[k] = str(v)
    return out


def _chain(preset, collection, keys) -> tuple[list[str], dict[str, str] | None]:
    """Noms de la chaîne `inherits` (preset compris) et config du premier ancêtre système.
    Le preset sélectionné lui-même système → None (la couche 1 ne produit rien)."""
    names = [preset.name]
    if preset.is_system:
        return names, None
    cur = preset
    for _ in range(_MAX_CHAIN):
        parent = cur.config_value("inherits") or ""
        if not parent or parent in names:
            return names, None
        names.append(parent)
        nxt = collection.find_preset(parent)
        if nxt is None:
            return names, None
        if nxt.is_system:
            return names, _read(nxt, keys)
        cur = nxt
    return names, None


def _positive_int(v) -> int:
    try:
        return int(float(values.first(str(v)))) if v is not None else 0
    except ValueError:
        return 0


def _object_info(obj, keys, np) -> ObjectInfo | None:
    instances = [i for i in obj.instances() if i.is_printable()]
    if not instances:
        return None
    overrides = _read(obj, keys)
    obj_extruder = _positive_int(obj.config_value("extruder"))
    slots: set[int] = set()
    has_enforcer = False
    parts = []
    for vol in obj.volumes():
        if vol.is_support_enforcer():
            has_enforcer = True
        if not vol.is_model_part():
            continue
        for k, v in _read(vol, keys).items():
            overrides.setdefault(k, v)
        slots.add(vol.extruder_id() or obj_extruder or 1)
        parts.append(vol)
    overrides.pop("extruder", None)
    tris = None
    if np is not None and parts:
        chunks = []
        for inst in instances:
            for vol in parts:
                m = inst.matrix() @ vol.matrix()
                mesh = vol.mesh()
                v = mesh.vertices() @ m[:3, :3].T + m[:3, 3]
                chunks.append(v[mesh.triangles()])
        tris = np.concatenate(chunks) if chunks else np.zeros((0, 3, 3))
    return ObjectInfo(name=obj.name, overrides=overrides, support_painted=bool(obj.is_fdm_support_painted()),
                      has_support_enforcer=has_enforcer, slots=slots, triangles=tris)


def _fingerprint(process_name, process, filaments, model) -> str:
    objs = []
    for obj in model.objects():
        bb = obj.bounding_box()
        objs.append([obj.name, len(obj.instances()), [round(x, 1) for x in tuple(bb.min) + tuple(bb.max)]])
    payload = {
        "process": [process_name, sorted(process.items())],
        "filaments": [[f.slot, f.name, sorted(f.config.items())] for f in filaments],
        "objects": objs,
    }
    return hashlib.sha1(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def take_snapshot(orca_mod, ruleset: RuleSet) -> Snapshot:
    try:
        import numpy as np
    except ImportError:
        np = None
    keys = useful_keys(ruleset)
    bundle = orca_mod.host.preset_bundle()

    proc = bundle.current_process_preset()
    process = {}
    for k in keys:
        v = bundle.full_config_value(k)
        if v is not None:
            process[k] = str(v)
    _, process_system = _chain(proc, bundle.prints, keys)
    printer = _read(bundle.current_printer_preset(), keys)

    model = orca_mod.host.model()
    objects = [o for o in (_object_info(obj, keys, np) for obj in model.objects()) if o is not None]
    used = sorted(set().union(*(o.slots for o in objects))) if objects else [1]

    presets = bundle.current_filament_presets()
    filaments = []
    for slot in used:
        if slot < 1 or slot > len(presets):
            continue
        p = presets[slot - 1]
        cfg = _read(p, keys)
        chain, system = _chain(p, bundle.filaments, keys)
        filaments.append(FilamentSlot(slot=slot, name=p.name,
                                      filament_type=values.first(cfg.get("filament_type", "")),
                                      vendor=values.first(cfg.get("filament_vendor", "")),
                                      chain_names=chain, config=cfg, system_config=system))

    return Snapshot(process_name=proc.name, process=process, process_system=process_system, printer=printer,
                    filaments=filaments, objects=objects, numpy_available=np is not None,
                    fingerprint=_fingerprint(proc.name, process, filaments, model))
