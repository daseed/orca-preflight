"""Faux module `orca` pour les tests : reproduit les signatures vérifiées de l'API OrcaSlicer 2.5.3
(cf. docs/notes/orca-2.5.3-plugin-api.md), rien de plus. Toutes les valeurs de config sont des chaînes.

Il suit les protocoles de src/orca_preflight/orca_api.py. Les attributs propres au faux (état `state`,
`Preset.config_data`, `ModelVolume.mm_painted`…) servent à préparer les cas de test."""
from __future__ import annotations

import enum
import os
from collections.abc import Callable, Iterable, Sequence
from typing import Any, NotRequired, TypedDict

import numpy as np
from numpy.typing import ArrayLike, NDArray

from . import pages, script

__all__ = ["pages", "script"]


class PresetSpec(TypedDict):
    """Preset à créer dans le faux : nom, config, preset système ou non."""
    name: str
    config: dict[str, str]
    is_system: NotRequired[bool]


# --------------------------------------------------------------------------- état
class State:
    def __init__(self, storage_dir: str = ""):
        self.process: Preset | None = None
        self.printer: Preset | None = None
        self.filaments: list[Preset | None] = []
        self.collections: dict[str, list[Preset]] = {"prints": [], "filaments": [], "printers": []}
        self.objects: list[ModelObject] = []
        # comme Orca : la copie en cours d'édition (non sauvegardée) du preset sélectionné de chaque collection
        self.edited: dict[str, Preset] = {}
        self.fail_commit_for: set[str] = set()
        self.writes: list[tuple[str, str, str]] = []  # (cible, clé, valeur)
        self.registered: list[type] = []
        self.permissions: dict[str, bool] = {}
        self.windows: list[UiWindow] = []
        self.storage_dir = storage_dir
        self.language = "fr_FR"
        # comme Orca : storage() n'est permis que dans un callback de plugin (onglet, execute) ;
        # les callbacks d'une fenêtre create_window n'ont pas ce contexte
        self.context_required = False
        self.in_context = False

    # -- aides de peuplement
    def _mk(self, d: PresetSpec, collection: str) -> Preset:
        p = Preset(d["name"], dict(d["config"]), d.get("is_system", False))
        self.collections[collection].append(p)
        return p

    def add_preset(self, collection: str, d: PresetSpec) -> Preset:
        return self._mk(d, collection)

    def set_process(self, d: PresetSpec) -> None:
        self.process = self._mk(d, "prints")

    def set_printer(self, d: PresetSpec) -> None:
        self.printer = self._mk(d, "printers")

    def set_filaments(self, ds: Iterable[PresetSpec | Preset | None]) -> None:
        out: list[Preset | None] = []
        seen: dict[str, Preset] = {}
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

    def set_objects(self, objs: Iterable[ModelObject]) -> None:
        self.objects = list(objs)

    # -- accès des faux objets Orca (en vrai : toujours un preset sélectionné)
    def selected_process(self) -> Preset:
        assert self.process is not None, "faux orca : aucun Traitement sélectionné"
        return self.process

    def selected_printer(self) -> Preset:
        assert self.printer is not None, "faux orca : aucune imprimante sélectionnée"
        return self.printer

    def filament(self, slot: int) -> Preset:
        """Preset filament du slot (1-based)."""
        p = self.filaments[slot - 1]
        assert p is not None, f"faux orca : slot {slot} vide"
        return p



state = State()


def reset(storage_dir: str = "") -> State:
    """Remet le faux à zéro et renvoie le nouvel état."""
    global state
    state = State(storage_dir)
    return state


# --------------------------------------------------------------------------- presets
class Preset:
    def __init__(self, name: str, config: dict[str, str], is_system: bool = False):
        self.name = name
        self.config_data = config   # pas `config` : le vrai Preset n'expose pas sa config en dict
        self.is_system = is_system
        self.is_dirty = False

    def is_user(self) -> bool:
        return not self.is_system

    def config_keys(self) -> list[str]:
        return list(self.config_data.keys())

    def config_value(self, key: str, /) -> str | None:
        return self.config_data.get(key)


class _Collection:
    def __init__(self, name: str):
        self._name = name

    def find_preset(self, name: str, /) -> Preset | None:
        for p in state.collections[self._name]:
            if p.name == name:
                return p
        return None

    def preset_names(self) -> list[str]:
        return [p.name for p in state.collections[self._name]]

    def get_selected_preset(self) -> Preset | None:
        if self._name == "filaments":
            return next((p for p in state.filaments if p is not None), None)
        return state.process if self._name == "prints" else state.printer

    def get_selected_preset_name(self) -> str:
        p = self.get_selected_preset()
        return p.name if p is not None else ""

    def get_edited_preset(self) -> Preset | None:
        return state.edited.get(self._name) or self.get_selected_preset()


class _Bundle:
    prints = _Collection("prints")
    filaments = _Collection("filaments")
    printers = _Collection("printers")

    def current_process_preset(self) -> Preset:
        return state.selected_process()

    def current_print_preset(self) -> Preset:
        return state.selected_process()

    def current_printer_preset(self) -> Preset:
        return state.selected_printer()

    def current_filament_presets(self) -> list[Preset | None]:
        return list(state.filaments)

    def current_filament_preset_names(self) -> list[str]:
        return [p.name if p is not None else "" for p in state.filaments]

    def full_config_value(self, key: str, /) -> str | None:
        for p in [state.process, state.printer] + state.filaments[:1]:
            if p is not None and key in p.config_data:
                return p.config_data[key]
        return None


class PresetUpdateResult:
    def __init__(self, target_name: str, keys: list[str], shared_slots: list[int], slot_number: int = -1):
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

    def set(self, key: str, value: str, /) -> None:
        if self._closed:
            raise RuntimeError("transaction closed")
        if key in self.staged:
            raise ValueError(f"duplicate key {key}")
        self.staged[key] = value

    def commit(self) -> PresetUpdateResult:
        if self._closed:
            raise RuntimeError("transaction closed")
        self._closed = True
        if self._label in state.fail_commit_for:
            raise ValueError("invalid value")
        cfg = self._preset.config_data
        for k, v in self.staged.items():   # validation comme Orca : clé connue, valeur d'énumération valide
            if k not in cfg and k not in ENUMS:   # le vrai preset porte toutes les clés
                raise ValueError(f"unknown setting {k}")
            if k in ENUMS and v not in ENUMS[k]:
                raise ValueError(f"invalid value {v!r} for {k}")
        changed = any(cfg.get(k) != v for k, v in self.staged.items())
        for k, v in self.staged.items():
            cfg[k] = v
            state.writes.append((self._label, k, v))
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


def _select(collection: str, preset_name: str) -> Preset | None:
    """Comme Orca : `preset_name` sélectionne d'abord ce preset (ValueError s'il est introuvable)."""
    if not preset_name:
        return None
    p = next((q for q in state.collections[collection] if q.name == preset_name), None)
    if p is None:
        raise ValueError(f"unknown preset {preset_name!r}")
    return p


class _ProcessEditor:
    def begin_update(self, preset_name: str = "") -> PresetTransaction:
        p = _select("prints", preset_name)
        if p is not None:
            state.process = p
        return PresetTransaction(state.selected_process(), "process", [])


class _FilamentEditor:
    def begin_update(self, slot_number: int, preset_name: str = "") -> PresetTransaction:
        slot = slot_number
        if slot < 1 or slot > len(state.filaments):
            raise IndexError("filament slot out of range")
        chosen = _select("filaments", preset_name)
        if chosen is not None:
            state.filaments[slot - 1] = chosen
        p = state.filaments[slot - 1]
        if p is None:
            raise IndexError("filament slot out of range")
        # comme Orca : éditer un autre preset filament que celui en cours d'édition, s'il a des modifications non
        # enregistrées, ouvre le dialogue « Transférer / Abandonner / Enregistrer » (bloquant, hors contrôle)
        cur = _Bundle.filaments.get_edited_preset()
        if cur is not None and cur.is_dirty and cur.name != p.name:
            raise RuntimeError(f"dialogue Orca : modifications non enregistrées dans {cur.name}")
        state.edited["filaments"] = p
        shared = [i + 1 for i, q in enumerate(state.filaments) if q is p]
        return PresetTransaction(p, f"filament:{slot}", shared, slot)


class _PrinterEditor:
    def begin_update(self, preset_name: str = "") -> PresetTransaction:
        p = _select("printers", preset_name)
        if p is not None:
            state.printer = p
        return PresetTransaction(state.selected_printer(), "printer", [])


# --------------------------------------------------------------------------- modèle
Vec3 = tuple[float, float, float]


def _vec3(xs: Iterable[float]) -> Vec3:
    a, b, c = (float(x) for x in xs)
    return a, b, c


class BoundingBox:
    def __init__(self, mn: Iterable[float], mx: Iterable[float]):
        self.min = _vec3(mn)
        self.max = _vec3(mx)
        self.size = _vec3(b - a for a, b in zip(self.min, self.max))
        self.center = _vec3((a + b) / 2 for a, b in zip(self.min, self.max))
        self.defined = True


class TriangleMesh:
    def __init__(self, vertices: ArrayLike, triangles: ArrayLike):
        self._v = np.array(vertices, dtype=np.float32)
        self._t = np.array(triangles, dtype=np.int32)
        self._v.setflags(write=False)
        self._t.setflags(write=False)

    def vertices(self) -> NDArray[np.float32]:
        return self._v

    def triangles(self) -> NDArray[np.int32]:
        return self._t

    def face_normals(self) -> NDArray[np.float32]:
        tri = self._v[self._t]
        n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        return n / np.linalg.norm(n, axis=1, keepdims=True)

    def triangle_count(self) -> int:
        return len(self._t)

    def bounding_box(self) -> BoundingBox:
        return BoundingBox(self._v.min(axis=0).tolist(), self._v.max(axis=0).tolist())


def _matrix(m: ArrayLike | None) -> NDArray[np.float64]:
    return np.eye(4) if m is None else np.asarray(m, dtype=np.float64)


class ModelVolume:
    def __init__(self, mesh: TriangleMesh, name: str = "part", kind: str = "model", extruder: int = 0,
                 matrix: ArrayLike | None = None, config: dict[str, str] | None = None):
        self.name = name
        self._mesh = mesh
        self._kind = kind
        self._extruder = extruder
        self._matrix = _matrix(matrix)
        self.config_data = dict(config or {})
        self.owner: ModelObject | None = None
        self.mm_painted = False

    def mesh(self) -> TriangleMesh:
        return self._mesh

    def matrix(self) -> NDArray[np.float64]:
        return self._matrix

    def extruder_id(self) -> int:
        # comme Model.cpp : -1 hors pièce ; 0 → extrudeur de l'objet → 1
        if self._kind != "model":
            return -1
        if self._extruder:
            return self._extruder
        obj = int((self.owner.config_data.get("extruder") if self.owner else None) or 0)
        return obj or 1

    def is_mm_painted(self) -> bool:
        return self.mm_painted

    def is_model_part(self) -> bool:
        return self._kind == "model"

    def is_modifier(self) -> bool:
        return self._kind == "modifier"

    def is_support_enforcer(self) -> bool:
        return self._kind == "enforcer"

    def is_support_blocker(self) -> bool:
        return self._kind == "blocker"

    def config_keys(self) -> list[str]:
        return list(self.config_data)

    def config_value(self, key: str, /) -> str | None:
        return self.config_data.get(key)


class ModelInstance:
    def __init__(self, matrix: ArrayLike | None = None, printable: bool = True, inside: bool = True):
        self._matrix = _matrix(matrix)
        self.printable = printable        # def_readonly : interrupteur « imprimable » de l'interface
        self._inside = inside

    def matrix(self) -> NDArray[np.float64]:
        return self._matrix

    def is_printable(self) -> bool:
        # comme Model.hpp : faux aussi quand l'instance sort du volume d'impression
        return self.printable and self._inside


class ModelObject:
    def __init__(self, name: str, volumes: list[ModelVolume], instances: list[ModelInstance] | None = None,
                 config: dict[str, str] | None = None, support_painted: bool = False):
        self.name = name
        self._volumes = volumes
        self._instances = instances if instances is not None else [ModelInstance()]
        self.config_data = dict(config or {})
        self._painted = support_painted
        for v in volumes:
            v.owner = self

    def volumes(self) -> list[ModelVolume]:
        return list(self._volumes)

    def instances(self) -> list[ModelInstance]:
        return list(self._instances)

    def config_keys(self) -> list[str]:
        return list(self.config_data)

    def config_value(self, key: str, /) -> str | None:
        return self.config_data.get(key)

    def is_fdm_support_painted(self) -> bool:
        return self._painted

    def bounding_box(self) -> BoundingBox:
        pts: list[NDArray[np.float64]] = []
        for inst in self._instances:
            for v in self._volumes:
                m = inst.matrix() @ v.matrix()
                vv = v.mesh().vertices().astype(np.float64)
                pts.append(vv @ m[:3, :3].T + m[:3, 3])
        allp = np.concatenate(pts)
        return BoundingBox(allp.min(axis=0).tolist(), allp.max(axis=0).tolist())


class _Model:
    def objects(self) -> list[ModelObject]:
        return list(state.objects)

    def current_plate_index(self) -> int:
        return 0


# --------------------------------------------------------------------------- UI
class UiWindow:
    def __init__(self, html: str, title: str, on_message: Callable[[str], None] | None,
                 on_close: Callable[[], None] | None, on_submit: Callable[[str], None] | None):
        self.html, self.title = html, title
        self.on_message, self.on_close, self.on_submit = on_message, on_close, on_submit
        self.posted: list[Any] = []
        self._open = True

    def post(self, data: Any) -> None:
        self.posted.append(data)

    def close(self) -> None:
        self._open = False
        if self.on_close:
            self.on_close()

    def is_open(self) -> bool:
        return self._open


class _Ui:
    WINDOW_MODELESS = 0
    WINDOW_MODAL = 1

    def create_window(self, html: str, title: str = "OrcaSlicer", width: int = 820, height: int = 600,
                      on_message: Callable[[str], None] | None = None, on_close: Callable[[], None] | None = None,
                      style: int = 0, on_submit: Callable[[str], None] | None = None) -> UiWindow:
        w = UiWindow(html, title, on_message, on_close, on_submit)
        state.windows.append(w)
        return w

    def message(self, *args: Any, **kwargs: Any) -> str:
        return "ok"


class _Bundles:
    def list_ids(self) -> list[str]:
        return []

    def reload_local(self, bundle_id: str) -> None:
        return None


class _PresetEditors:
    def __init__(self) -> None:
        self.process = _ProcessEditor()
        self.filament = _FilamentEditor()
        self.printer = _PrinterEditor()
        self.bundles = _Bundles()


class _PluginHost:
    def storage(self) -> str:
        if state.context_required and not state.in_context:
            raise RuntimeError("plugin.storage() must be called from a plugin callback")
        os.makedirs(state.storage_dir, exist_ok=True)
        return state.storage_dir


class _Host:
    def __init__(self) -> None:
        self.preset = _PresetEditors()
        self.ui = _Ui()
        self.plugin = _PluginHost()

    def preset_bundle(self) -> _Bundle:
        return _Bundle()

    def model(self) -> _Model:
        return _Model()

    def app_info(self) -> dict[str, str]:
        return {"language": state.language, "version": "2.5.3"}


host = _Host()


# --------------------------------------------------------------------------- registre
class PluginResult(enum.Enum):
    Success = 0
    RecoverableError = 1
    FatalError = 2


class ExecutionResult:
    def __init__(self, kind: str, message: str = "", data: str = ""):
        self.kind, self.message, self.data = kind, message, data

    @staticmethod
    def success(message: str = "", data: str = "") -> ExecutionResult:
        return ExecutionResult("success", message, data)

    @staticmethod
    def skipped(message: str = "") -> ExecutionResult:
        return ExecutionResult("skipped", message)

    @staticmethod
    def failure(status: PluginResult, message: str, data: str = "") -> ExecutionResult:
        if not isinstance(status, PluginResult):  # pyright: ignore[reportUnnecessaryIsInstance] (comme pybind11)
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


def plugin[C: type](cls: C) -> C:
    return cls


def register_capability(cls: type) -> None:
    state.registered.append(cls)


def request_permissions(fs_read: Sequence[str] = (), fs_readwrite: Sequence[str] = (),
                        network_http: Sequence[str] = (), network_socket: Sequence[str] = (),
                        process: Sequence[str] = (), threading: bool = False) -> None:
    state.permissions = {"threading": threading}
