"""Faux module `orca` pour les tests : reproduit les signatures vérifiées de l'API OrcaSlicer 2.5.3
(cf. docs/notes/orca-2.5.3-plugin-api.md), rien de plus. Toutes les valeurs de config sont des chaînes."""
from __future__ import annotations

import enum
import os
import types as _types

import numpy as np


# --------------------------------------------------------------------------- état
class _State:
    def __init__(self, storage_dir: str = ""):
        self.process = None
        self.printer = None
        self.filaments: list = []
        self.collections = {"prints": [], "filaments": [], "printers": []}
        self.objects: list = []
        # comme Orca : la copie en cours d'édition (non sauvegardée) du preset sélectionné de chaque collection
        self.edited: dict = {}
        self.fail_commit_for: set[str] = set()
        self.writes: list[tuple[str, str, str]] = []  # (cible, clé, valeur)
        self.registered: list = []
        self.permissions: dict = {}
        self.windows: list = []
        self.storage_dir = storage_dir
        self.language = "fr_FR"
        # comme Orca : storage() n'est permis que dans un callback de plugin (onglet, execute) ;
        # les callbacks d'une fenêtre create_window n'ont pas ce contexte
        self.context_required = False
        self.in_context = False

    # -- aides de peuplement
    def _mk(self, d: dict, collection: str) -> "Preset":
        p = Preset(d["name"], dict(d.get("config", {})), d.get("is_system", False))
        self.collections[collection].append(p)
        return p

    def add_preset(self, collection: str, d: dict) -> "Preset":
        return self._mk(d, collection)

    def set_process(self, d: dict):
        self.process = self._mk(d, "prints")

    def set_printer(self, d: dict):
        self.printer = self._mk(d, "printers")

    def set_filaments(self, ds: list):
        out, seen = [], {}
        for d in ds:
            if d is None:
                out.append(None)
            elif isinstance(d, Preset):
                out.append(d)
            elif d["name"] in seen:
                out.append(seen[d["name"]])
            else:
                seen[d["name"]] = self._mk(d, "filaments")
                out.append(seen[d["name"]])
        self.filaments = out

    def set_objects(self, objs: list):
        self.objects = list(objs)


_state = _State()


def _reset(storage_dir: str = "") -> None:
    global _state
    _state = _State(storage_dir)
    globals()["_state"] = _state


# --------------------------------------------------------------------------- presets
class Preset:
    def __init__(self, name: str, config: dict, is_system: bool = False):
        self.name = name
        self._config = config
        self.is_system = is_system
        self.is_dirty = False

    def is_user(self) -> bool:
        return not self.is_system

    def config_keys(self):
        return list(self._config.keys())

    def config_value(self, key: str):
        return self._config.get(key)


class _Collection:
    def __init__(self, name: str):
        self._name = name

    def find_preset(self, name: str):
        for p in _state.collections[self._name]:
            if p.name == name:
                return p
        return None

    def preset_names(self):
        return [p.name for p in _state.collections[self._name]]

    def get_selected_preset(self):
        if self._name == "filaments":
            return next((p for p in _state.filaments if p is not None), None)
        return _state.process if self._name == "prints" else _state.printer

    def get_selected_preset_name(self):
        p = self.get_selected_preset()
        return p.name if p is not None else ""

    def get_edited_preset(self):
        return _state.edited.get(self._name) or self.get_selected_preset()


class _Bundle:
    prints = _Collection("prints")
    filaments = _Collection("filaments")
    printers = _Collection("printers")

    def current_process_preset(self):
        return _state.process

    current_print_preset = current_process_preset

    def current_printer_preset(self):
        return _state.printer

    def current_filament_presets(self):
        return list(_state.filaments)

    def current_filament_preset_names(self):
        return [p.name for p in _state.filaments]

    def full_config_value(self, key: str):
        for p in [_state.process, _state.printer] + _state.filaments[:1]:
            if p is not None and key in p._config:
                return p._config[key]
        return None


class PresetUpdateResult:
    def __init__(self, target_name, keys, shared_slots, slot_number=-1):
        self.target_name = target_name
        self.keys = keys
        self.dirty = True
        self.selection_changed = False
        self.shared_slots = shared_slots
        self.slot_number = slot_number


class PresetTransaction:
    def __init__(self, preset: Preset, label: str, shared_slots: list[int], slot: int = -1):
        self._preset = preset
        self._label = label
        self._shared = shared_slots
        self._slot = slot
        self.staged: dict[str, str] = {}
        self.target_name = preset.name
        self._closed = False

    def set(self, key: str, value: str):
        if self._closed:
            raise RuntimeError("transaction closed")
        if key in self.staged:
            raise ValueError(f"duplicate key {key}")
        self.staged[key] = value

    def commit(self) -> PresetUpdateResult:
        if self._closed:
            raise RuntimeError("transaction closed")
        self._closed = True
        if self._label in _state.fail_commit_for:
            raise ValueError("invalid value")
        for k, v in self.staged.items():   # validation comme Orca : clé connue, valeur d'énumération valide
            if k not in self._preset._config and k not in ENUMS:   # le vrai preset porte toutes les clés
                raise ValueError(f"unknown setting {k}")
            if k in ENUMS and v not in ENUMS[k]:
                raise ValueError(f"invalid value {v!r} for {k}")
        changed = any(self._preset._config.get(k) != v for k, v in self.staged.items())
        for k, v in self.staged.items():
            self._preset._config[k] = v
            _state.writes.append((self._label, k, v))
        self._preset.is_dirty = self._preset.is_dirty or changed
        res = PresetUpdateResult(self._preset.name, list(self.staged), self._shared, self._slot)
        res.dirty = self._preset.is_dirty
        return res


ENUMS = {
    "ironing_type": {"no ironing", "top", "topmost", "solid"},
    "brim_type": {"auto_brim", "brim_ears", "painted", "outer_only", "inner_only", "outer_and_inner", "no_brim",
                  "leading_edge_only"},
    "support_type": {"normal(auto)", "tree(auto)", "normal(manual)", "tree(manual)"},
    "enable_support": {"0", "1"},
}


class _Editor:
    def __init__(self, kind: str):
        self._kind = kind

    def begin_update(self, *args, **kwargs):
        if self._kind == "process":
            return PresetTransaction(_state.process, "process", [])
        if self._kind == "filament":
            slot = kwargs.get("slot_number", args[0] if args else None)
            if not slot or slot < 1 or slot > len(_state.filaments) or _state.filaments[slot - 1] is None:
                raise IndexError("filament slot out of range")
            p = _state.filaments[slot - 1]
            # comme Orca : éditer un autre preset filament que celui en cours d'édition, s'il a des modifications non
            # enregistrées, ouvre le dialogue « Transférer / Abandonner / Enregistrer » (bloquant, hors contrôle)
            cur = _Bundle.filaments.get_edited_preset()
            if cur is not None and cur.is_dirty and cur.name != p.name:
                raise RuntimeError(f"dialogue Orca : modifications non enregistrées dans {cur.name}")
            _state.edited["filaments"] = p
            shared = [i + 1 for i, q in enumerate(_state.filaments) if q is p and q is not None]
            return PresetTransaction(p, f"filament:{slot}", shared, slot)
        raise ValueError("printer edits are not used by Preflight")


# --------------------------------------------------------------------------- modèle
class BoundingBox:
    def __init__(self, mn, mx):
        self.min = tuple(float(x) for x in mn)
        self.max = tuple(float(x) for x in mx)
        self.size = tuple(b - a for a, b in zip(self.min, self.max))
        self.center = tuple((a + b) / 2 for a, b in zip(self.min, self.max))
        self.defined = True


class TriangleMesh:
    def __init__(self, vertices, triangles):
        self._v = np.array(vertices, dtype=np.float32)
        self._t = np.array(triangles, dtype=np.int32)
        self._v.setflags(write=False)
        self._t.setflags(write=False)

    def vertices(self):
        return self._v

    def triangles(self):
        return self._t

    def face_normals(self):
        tri = self._v[self._t]
        n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        return n / np.linalg.norm(n, axis=1, keepdims=True)

    def triangle_count(self):
        return len(self._t)

    def bounding_box(self):
        return BoundingBox(self._v.min(axis=0), self._v.max(axis=0))


class ModelVolume:
    def __init__(self, mesh: TriangleMesh, name="part", kind="model", extruder=0, matrix=None, config=None):
        self.name = name
        self._mesh = mesh
        self._kind = kind
        self._extruder = extruder
        self._matrix = np.eye(4) if matrix is None else np.asarray(matrix, dtype=np.float64)
        self._config = dict(config or {})
        self._owner = None
        self._mm_painted = False

    def mesh(self):
        return self._mesh

    def matrix(self):
        return self._matrix

    def extruder_id(self):
        # comme Model.cpp : -1 hors pièce ; 0 → extrudeur de l'objet → 1
        if self._kind != "model":
            return -1
        if self._extruder:
            return self._extruder
        obj = int((self._owner._config.get("extruder") if self._owner else None) or 0)
        return obj or 1

    def is_mm_painted(self):
        return self._mm_painted

    def is_model_part(self):
        return self._kind == "model"

    def is_modifier(self):
        return self._kind == "modifier"

    def is_support_enforcer(self):
        return self._kind == "enforcer"

    def is_support_blocker(self):
        return self._kind == "blocker"

    def config_keys(self):
        return list(self._config)

    def config_value(self, key):
        return self._config.get(key)


class ModelInstance:
    def __init__(self, matrix=None, printable=True, inside=True):
        self._matrix = np.eye(4) if matrix is None else np.asarray(matrix, dtype=np.float64)
        self.printable = printable        # def_readonly : interrupteur « imprimable » de l'interface
        self._inside = inside

    def matrix(self):
        return self._matrix

    def is_printable(self):
        # comme Model.hpp : faux aussi quand l'instance sort du volume d'impression
        return self.printable and self._inside


class ModelObject:
    def __init__(self, name, volumes, instances=None, config=None, support_painted=False):
        self.name = name
        self._volumes = volumes
        self._instances = instances if instances is not None else [ModelInstance()]
        self._config = dict(config or {})
        self._painted = support_painted
        for v in volumes:
            v._owner = self

    def volumes(self):
        return list(self._volumes)

    def instances(self):
        return list(self._instances)

    def config_keys(self):
        return list(self._config)

    def config_value(self, key):
        return self._config.get(key)

    def is_fdm_support_painted(self):
        return self._painted

    def bounding_box(self):
        pts = []
        for inst in self._instances:
            for v in self._volumes:
                m = inst.matrix() @ v.matrix()
                vv = v.mesh().vertices().astype(np.float64)
                pts.append(vv @ m[:3, :3].T + m[:3, 3])
        allp = np.concatenate(pts)
        return BoundingBox(allp.min(axis=0), allp.max(axis=0))


class _Model:
    def objects(self):
        return list(_state.objects)

    def current_plate_index(self):
        return 0


# --------------------------------------------------------------------------- UI
class UiWindow:
    def __init__(self, html, title, on_message, on_close, on_submit):
        self.html, self.title = html, title
        self.on_message, self.on_close, self.on_submit = on_message, on_close, on_submit
        self.posted: list = []
        self._open = True

    def post(self, data):
        self.posted.append(data)

    def close(self):
        self._open = False
        if self.on_close:
            self.on_close()

    def is_open(self):
        return self._open


def _create_window(html, title="OrcaSlicer", width=820, height=600, on_message=None, on_close=None,
                   style=0, on_submit=None):
    w = UiWindow(html, title, on_message, on_close, on_submit)
    _state.windows.append(w)
    return w


def _storage():
    if _state.context_required and not _state.in_context:
        raise RuntimeError("plugin.storage() must be called from a plugin callback")
    os.makedirs(_state.storage_dir, exist_ok=True)
    return _state.storage_dir


host = _types.SimpleNamespace(
    preset_bundle=lambda: _Bundle(),
    model=lambda: _Model(),
    app_info=lambda: {"language": _state.language, "version": "2.5.3"},
    preset=_types.SimpleNamespace(
        process=_Editor("process"), filament=_Editor("filament"), printer=_Editor("printer"),
        bundles=_types.SimpleNamespace(list_ids=lambda: [], reload_local=lambda bundle_id: None),
    ),
    ui=_types.SimpleNamespace(create_window=_create_window, message=lambda *a, **k: "ok",
                              WINDOW_MODELESS=0, WINDOW_MODAL=1),
    plugin=_types.SimpleNamespace(storage=_storage),
)


# --------------------------------------------------------------------------- registre
class PluginResult(enum.Enum):
    Success = 0
    RecoverableError = 1
    FatalError = 2


class ExecutionResult:
    def __init__(self, kind, message="", data=""):
        self.kind, self.message, self.data = kind, message, data

    @staticmethod
    def success(message="", data=""):
        return ExecutionResult("success", message, data)

    @staticmethod
    def skipped(message=""):
        return ExecutionResult("skipped", message)

    @staticmethod
    def failure(status, message, data=""):
        if not isinstance(status, PluginResult):
            raise TypeError("failure(): incompatible function arguments")
        return ExecutionResult("failure", message, data)


class LifecycleEvent(enum.Enum):
    NewProject = 20
    PlateSelected = 21
    ProjectOpened = 1
    ObjectAdded = 2
    ObjectDeleted = 3
    ObjectTransformed = 4
    ObjectChanged = 5
    ObjectRenamed = 6
    PresetSelected = 7
    PresetSaved = 8
    SliceStarted = 9


class base:
    pass


def plugin(cls):
    return cls


def register_capability(cls):
    _state.registered.append(cls)


def request_permissions(fs_read=(), fs_readwrite=(), network_http=(), network_socket=(), process=(),
                        threading=False):
    _state.permissions = {"threading": threading}


class _PagesBase:
    def __init__(self):
        self.posted: list = []

    def post_message(self, data):
        self.posted.append(data)


class _ScriptBase:
    pass


pages = _types.SimpleNamespace(PagesPluginCapabilityBase=_PagesBase)
script = _types.SimpleNamespace(ScriptPluginCapabilityBase=_ScriptBase)
