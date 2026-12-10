"""SEUL module qui lit l'API orca : transforme l'état d'Orca en `Snapshot` (dataclasses pures).

Toutes les valeurs lues sont des chaînes sérialisées (`opt_serialize`)."""
from __future__ import annotations

import hashlib
import json

from . import values
from .rules.loader import RuleSet
from .types import FilamentSlot, ObjectInfo, Snapshot

# Réglages « filament par fonction » : 0 = filament de l'objet, sinon slot 1-based (PrintConfig.cpp v2.5.3)
FEATURE_SLOT_KEYS = (
    "outer_wall_filament_id", "inner_wall_filament_id", "sparse_infill_filament_id", "internal_solid_filament_id",
    "top_surface_filament_id", "bottom_surface_filament_id", "support_filament", "support_interface_filament",
)
_EXTRA_KEYS = {
    "nozzle_diameter", "machine_max_speed_x", "machine_max_speed_y", "machine_max_acceleration_extruding",
    "support_threshold_angle", "filament_type", "filament_vendor", "inherits", "extruder", *FEATURE_SLOT_KEYS,
}
_NOT_OVERRIDES = {"extruder", "inherits", *FEATURE_SLOT_KEYS}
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
    """Tous les noms de la chaîne `inherits` jusqu'à la racine (preset compris) et config du premier
    ancêtre système. Preset sélectionné lui-même système → None (la couche 1 ne produit rien)."""
    names = [preset.name]
    system = None
    cur = preset
    for _ in range(_MAX_CHAIN):
        parent = cur.config_value("inherits") or ""
        if not parent or parent in names:
            break
        names.append(parent)
        nxt = collection.find_preset(parent)
        if nxt is None:
            break
        if nxt.is_system and system is None and not preset.is_system:
            system = _read(nxt, keys)
        cur = nxt
    return names, system


def _positive_int(v) -> int:
    try:
        return int(float(values.first(str(v)))) if v is not None else 0
    except ValueError:
        return 0


def _feature_slots(cfg_reader) -> set[int]:
    return {n for n in (_positive_int(cfg_reader(k)) for k in FEATURE_SLOT_KEYS) if n > 0}


def _object_info(obj, keys, np, n_slots: int) -> ObjectInfo | None:
    # `printable` (interrupteur de l'interface) et non is_printable(), qui est faux aussi pour une instance
    # sortant du plateau : une telle pièce doit justement être analysée.
    instances = [i for i in obj.instances() if getattr(i, "printable", True)]
    if not instances:
        return None
    overrides = _read(obj, keys)
    obj_extruder = _positive_int(obj.config_value("extruder"))
    slots: set[int] = _feature_slots(obj.config_value)
    has_enforcer = False
    parts = []
    for vol in obj.volumes():
        if vol.is_support_enforcer():
            has_enforcer = True
        if vol.is_modifier():
            for k, v in _read(vol, keys).items():
                overrides.setdefault(k, v)
            slots |= _feature_slots(vol.config_value)
        if not vol.is_model_part():
            continue
        for k, v in _read(vol, keys).items():
            overrides.setdefault(k, v)
        slots |= _feature_slots(vol.config_value)
        ext = vol.extruder_id()
        slots.add(ext if ext and ext > 0 else (obj_extruder or 1))
        if getattr(vol, "is_mm_painted", lambda: False)():
            slots |= set(range(1, n_slots + 1))   # l'API ne dit pas quels slots sont peints
        parts.append(vol)
    for k in _NOT_OVERRIDES:
        overrides.pop(k, None)
    tris = None
    if np is not None and parts:
        tris = []
        for inst in instances:   # une instance = un tableau : les détecteurs prennent le pire cas
            chunks = []
            for vol in parts:
                m = inst.matrix() @ vol.matrix()
                mesh = vol.mesh()
                v = mesh.vertices().astype(np.float64) @ m[:3, :3].T + m[:3, 3]
                idx = np.asarray(mesh.triangles())
                if np.linalg.det(m[:3, :3]) < 0:   # miroir : rétablir des normales sortantes
                    idx = idx[:, [0, 2, 1]]
                chunks.append(v[idx])
            tris.append(np.concatenate(chunks) if chunks else np.zeros((0, 3, 3)))
    return ObjectInfo(name=obj.name, overrides=overrides, support_painted=bool(obj.is_fdm_support_painted()),
                      has_support_enforcer=has_enforcer, slots=slots, triangles=tris)


def _fingerprint(process_name, process, printer, filaments, objects, model) -> str:
    objs = []
    for obj in model.objects():
        bb = obj.bounding_box()
        mats = []
        for inst in obj.instances():
            try:
                mats.append([round(float(x), 3) for x in inst.matrix().ravel()])
            except Exception:   # numpy absent : la boîte englobante suffit
                pass
        objs.append([obj.name, len(obj.instances()), [round(x, 1) for x in tuple(bb.min) + tuple(bb.max)], mats])
    payload = {
        "process": [process_name, sorted(process.items())],
        "printer": sorted(printer.items()),
        "filaments": [[f.slot, f.name, sorted(f.config.items())] for f in filaments],
        "objects": objs,
        "infos": [[o.name, sorted(o.overrides.items()), sorted(o.slots), o.support_painted, o.has_support_enforcer]
                  for o in objects],
    }
    return hashlib.sha1(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def _with_edited(presets: list, collection) -> list:
    """current_filament_presets() relit chaque slot par nom, donc la version sauvegardée (v2.5.3) : on y
    substitue la copie en cours d'édition, qui porte le même nom que le preset sélectionné."""
    try:
        edited = collection.get_edited_preset()
    except Exception:
        return list(presets)
    if edited is None:
        return list(presets)
    return [edited if p is not None and p.name == edited.name else p for p in presets]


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

    presets = _with_edited(bundle.current_filament_presets(), bundle.filaments)
    model = orca_mod.host.model()
    objects = [o for o in (_object_info(obj, keys, np, len(presets)) for obj in model.objects()) if o is not None]
    used = set().union(*(o.slots for o in objects)) if objects else {1}
    used |= _feature_slots(process.get)
    for k in FEATURE_SLOT_KEYS:
        process.pop(k, None)

    filaments = []
    for slot in sorted(used):
        if slot < 1 or slot > len(presets) or presets[slot - 1] is None:
            continue
        p = presets[slot - 1]
        cfg = _read(p, keys)
        chain, system = _chain(p, bundle.filaments, keys)
        filaments.append(FilamentSlot(slot=slot, name=p.name,
                                      filament_type=values.first_string(cfg.get("filament_type", "")),
                                      vendor=values.first_string(cfg.get("filament_vendor", "")),
                                      chain_names=chain, config=cfg, system_config=system))

    return Snapshot(process_name=proc.name, process=process, process_system=process_system, printer=printer,
                    filaments=filaments, objects=objects, numpy_available=np is not None,
                    fingerprint=_fingerprint(proc.name, process, printer, filaments, objects, model))


def presets_fingerprint(orca_mod, ruleset: RuleSet) -> str:
    """Empreinte légère des presets (Traitement, imprimante, tous les slots filament, copies éditées comprises),
    sans lire le modèle : sondée par la page pour signaler une valeur modifiée, dont Orca 2.5.3 ne prévient pas."""
    keys = sorted(useful_keys(ruleset))
    bundle = orca_mod.host.preset_bundle()
    proc = bundle.current_process_preset()
    process = [[k, str(v)] for k in keys if (v := bundle.full_config_value(k)) is not None]
    printer = sorted(_read(bundle.current_printer_preset(), keys).items())
    filaments = [None if p is None else [p.name, sorted(_read(p, keys).items())]
                 for p in _with_edited(bundle.current_filament_presets(), bundle.filaments)]
    payload = [proc.name, process, printer, filaments]
    return hashlib.sha1(json.dumps(payload, sort_keys=True).encode()).hexdigest()
