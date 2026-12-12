"""Protocole de messages entre la page HTML et Python (voir plan, Tâche 10)."""
from __future__ import annotations

import copy
import sys
import threading
import traceback
from collections.abc import Callable
from typing import TYPE_CHECKING

from . import catalog, i18n, labels
from .apply import apply_corrections
from .engine import Analysis, Header, analyze
from .prefs import Prefs
from .profiles import select_profile
from .rules.loader import (
    CUSTOM_PREFIX,
    LEVEL_IDS,
    Profile,
    Rule,
    RuleSet,
    base_ruleset,
    deep_merge,
    load_ruleset,
    validate_custom,
)
from .snapshot import presets_fingerprint, take_snapshot
from .values import to_float
from .types import (
    Correction,
    Finding,
    JSONObject,
    Level,
    Snapshot,
    Target,
    as_object,
    is_object,
)

if TYPE_CHECKING:
    from .orca_api import OrcaModule

MODEL = "model"


def _label(d: dict[str, str], lang: str, default: str) -> str:
    return d.get(lang) or d.get("en") or default


class Controller:
    def __init__(self, orca_mod: OrcaModule, post: Callable[[JSONObject], None],
                 run_async: Callable[[Callable[[], None]], None], lang: str | Callable[[], str]):
        self.orca = orca_mod
        self.post = post
        self.run_async = run_async
        # str fixe, ou fonction relue à chaque init de la page : Orca 2.5.3 change de langue sans redémarrer
        self._lang_source = lang if callable(lang) else None
        self.lang = lang() if callable(lang) else lang
        self.prefs = Prefs(orca_mod.host.plugin.storage())
        self.ruleset = load_ruleset(self.prefs.overlay())
        self._lock = threading.Lock()
        self._last: Analysis | None = None
        self._last_slot1_profile: str | None = None
        self._stale = False
        self._presets_fp: str | None = None

    # ------------------------------------------------------------------ entrée
    def handle(self, msg: JSONObject) -> None:
        try:
            cmd = msg.get("cmd")
            fn = getattr(self, f"_cmd_{cmd}", None) if isinstance(cmd, str) else None
            if fn is None:
                raise ValueError(f"commande inconnue : {cmd!r}")
            fn(msg)
        except Exception as exc:
            self.report_error(exc)

    def last_analysis(self) -> Analysis | None:
        """Dernière analyse (objets du domaine, valeurs brutes) : sert à l'auto-test."""
        with self._lock:
            return self._last

    def mark_stale(self) -> None:
        with self._lock:
            if self._last is None or self._stale:
                return
            self._stale = True
        self.post({"cmd": "stale"})

    def report_error(self, exc: Exception) -> None:
        """Journalise l'erreur et l'affiche dans la page."""
        print("[preflight] " + "".join(traceback.format_exception(exc)), file=sys.stderr, flush=True)
        self.post({"cmd": "error", "message": i18n.t(self.lang, "error", message=str(exc) or type(exc).__name__)})

    def _async(self, job: Callable[[], None]) -> None:
        def run() -> None:
            try:
                job()
            except Exception as exc:
                self.report_error(exc)
        self.run_async(run)

    # ------------------------------------------------------------------ vérification
    def _cmd_init(self, msg: JSONObject) -> None:
        if self._lang_source is not None:
            self.lang = self._lang_source()
        profiles = [{"id": p.id, "label": _label(p.label, self.lang, p.id)}
                    for p in sorted(self.ruleset.profiles.values(), key=lambda p: (p.id != "default", p.id))]
        profiles.append({"id": MODEL, "label": i18n.t(self.lang, "model_profile")})
        self.post({"cmd": "state", "lang": self.lang, "level": self.prefs.level().value,
                   "ui": i18n.ui(self.lang), "profiles": profiles, "standby": self._standby()})

    def _cmd_set_level(self, msg: JSONObject) -> None:
        self.prefs.set_level(Level(msg["level"]))

    # Le modèle et les presets d'Orca ne sont lus que sur le thread appelant (thread UI : on_message) ;
    # seuls le calcul et les transactions (qu'Orca ramène lui-même sur le thread UI) partent en arrière-plan.
    def _cmd_analyze(self, msg: JSONObject) -> None:
        level = Level(msg.get("level") or self.prefs.level().value)
        ruleset = self.ruleset
        snap = take_snapshot(self.orca, ruleset)
        fp = presets_fingerprint(self.orca, ruleset)
        self._async(lambda: self._analyze(snap, ruleset, level, fp))

    def _analyze(self, snap: Snapshot, ruleset: RuleSet, level: Level, presets_fp: str | None = None) -> None:
        a = analyze(snap, ruleset, level, self.lang)
        with self._lock:
            self._last, self._stale, self._presets_fp = a, False, presets_fp
            self._last_slot1_profile = (select_profile(snap.filaments[0], ruleset).id
                                        if snap.filaments else None)
        self.post({"cmd": "analysis", "id": a.id, "level": a.level.value, "header": a.header,
                   "findings": [self._finding(f, a.header) for f in a.findings], "standby": self._standby()})

    def _cmd_check_fresh(self, msg: JSONObject) -> None:
        """Sondé par la page (thread UI) : une valeur de preset modifiée depuis l'analyse la rend périmée."""
        with self._lock:
            ref, stale = (None if self._last is None else self._presets_fp), self._stale
        if stale or ref is None:
            return
        if presets_fingerprint(self.orca, self.ruleset) != ref:
            self.mark_stale()

    def _finding(self, f: Finding, header: Header) -> JSONObject:
        names = {s["slot"]: s["name"] for s in header["slots"]}
        filament = None
        if f.slot is not None:   # sans le slot, on ne sait pas quel preset filament la correction modifie
            filament = i18n.t(self.lang, "finding_slot", slot=f.slot, name=names.get(f.slot, "?"))
        return {"id": f.id, "rule_id": f.rule_id, "severity": f.severity.value, "title": f.title, "reason": f.reason,
                "key": f.key, "note": f.note,
                "changes": [{"key": c.key, "text": labels.change_text(c.key, c.current, c.proposed, self.lang)}
                            for c in f.changes],
                "object_name": f.object_name, "filament": filament, "checked": f.checked,
                "checkable": bool(f.corrections), "custom": f.custom}

    def _cmd_apply(self, msg: JSONObject) -> None:
        with self._lock:
            a, stale = self._last, self._stale
        if a is None or stale or msg.get("analysis_id") != a.id or \
                take_snapshot(self.orca, self.ruleset).fingerprint != a.fingerprint:
            self.post({"cmd": "stale"})
            return
        wanted = set(msg.get("finding_ids") or [])
        corrections = [c for f in a.findings if f.id in wanted and f.corrections for c in f.corrections]
        dirty, names = _filament_edit_state(self.orca)   # thread UI
        self._async(lambda: self._apply(corrections, dirty, names))

    def _apply(self, corrections: list[Correction], dirty_filament: str | None = None,
               slot_names: list[str] | None = None) -> None:
        """Hors thread UI (filament.begin_update y est refusé). La page relance ensuite l'analyse."""
        with self._lock:
            self._stale = True   # le projet vient de changer : la dernière analyse n'est plus applicable
        rep = apply_corrections(self.orca, corrections, lang=self.lang, dirty_filament=dirty_filament,
                                slot_names=slot_names)
        warnings = list(rep.shared_warnings)
        pending = _slots_label(sorted({c.slot for c in rep.deferred if c.slot is not None}), slot_names, self.lang)
        if rep.save_first:
            warnings.append(i18n.t(self.lang, "filament_save_first", name=rep.save_first, pending=pending))
        elif rep.deferred:
            done = _slots_label(sorted({c.slot for c in rep.applied if c.target is Target.FILAMENT and c.slot is not None}),
                                slot_names, self.lang)
            warnings.append(i18n.t(self.lang, "filament_deferred", done=done, pending=pending))
        self.post({"cmd": "apply_result",
                   "applied": [{"key": c.key, "value": c.value} for c in rep.applied],
                   "failed": [{"key": c.key, "text": labels.label(c.key, self.lang) + labels.sep(self.lang) + err}
                              for c, err in rep.failed],
                   "warnings": warnings})

    # ------------------------------------------------------------------ règles
    def _rules_of(self, ruleset: RuleSet, pid: str) -> dict[str, Rule]:
        return ruleset.model_rules if pid == MODEL else ruleset.profiles[pid].rules

    def _cmd_rules_get(self, msg: JSONObject) -> None:
        pid = msg.get("profile_id") or self._last_slot1_profile or "pla"
        self._post_rules(pid)

    def _post_rules(self, pid: str) -> None:
        if pid != MODEL and pid not in self.ruleset.profiles:
            raise ValueError(f"profil inconnu : {pid!r}")
        base = self._rules_of(self._custom_base(self.prefs.overlay()), pid)
        prof: Profile | None = None
        if pid == MODEL:
            chain = [i18n.t(self.lang, "model_profile")]
        else:
            prof = self.ruleset.profiles[pid]
            chain = [_label(self.ruleset.profiles[c].label, self.lang, c) for c in prof.chain]
        rows: list[JSONObject] = []
        for rid, r in self._rules_of(self.ruleset, pid).items():
            inherited = None
            if prof and rid not in prof.own_rule_ids:
                inherited = next((c for c in prof.chain[1:] if rid in self.ruleset.profiles[c].own_rule_ids), None)
            b = base.get(rid)
            modified = b is None or (r.levels, r.severity, r.enabled, r.params) != \
                (b.levels, b.severity, b.enabled, b.params)
            # Libellé exact d'Orca pour toutes les règles, livrées comme perso : le même réglage porte le même nom
            label = catalog.display_label(r.key, self.lang) if r.key else _label(r.label, self.lang, rid)
            rows.append({"rule_id": rid, "label": label, "kind": r.kind, "key": r.key,
                         "levels": copy.deepcopy(r.levels), "severity": r.severity.value, "enabled": r.enabled,
                         "params": copy.deepcopy(r.params), "inherited_from": inherited, "modified": modified,
                         "unit": self._unit(r), "custom": r.custom,
                         "standby": r.custom and r.key in self.ruleset.standby, "values": self._values(r)})
        self.post({"cmd": "rules", "profile_id": pid, "chain": chain, "rows": rows, "nozzle": self._nozzle(),
                   "standby": self._standby()})

    def _unit(self, r: Rule) -> str | None:
        """Unité des bornes affichées dans l'onglet Règles : celle du réglage, sauf pour les kinds qui comparent
        autre chose que sa valeur (multiple du diamètre de buse, épaisseur de coque en mm)."""
        if r.kind == "nozzle_ratio":
            return i18n.t(self.lang, "unit_nozzle_ratio")
        if r.kind == "shell_thickness":
            return "mm"
        return labels.unit(r.key, self.lang) if r.key else None

    def _nozzle(self) -> float | None:
        """Diamètre de la buse en cours (thread UI), pour traduire les multiples de buse en mm."""
        try:
            raw = self.orca.host.preset_bundle().current_printer_preset().config_value("nozzle_diameter")
        except Exception:
            return None
        return to_float(raw) if raw else None

    def _overlay_slot(self, overlay: JSONObject, pid: str) -> JSONObject:
        """Partie du calque qui porte les règles du profil `pid` (créée au besoin)."""
        if pid == MODEL:
            return _child(overlay, MODEL)
        return _child(_child(_child(overlay, "profiles"), pid), "rules")

    def _store(self, overlay: JSONObject) -> dict[str, str]:
        errors = self.prefs.save_overlay(overlay, self._custom_base(overlay))
        if not errors:
            self.ruleset = load_ruleset(self.prefs.overlay())
        return errors

    def _cmd_rules_save(self, msg: JSONObject) -> None:
        pid = str(msg["profile_id"])
        if pid != MODEL and pid not in self.ruleset.profiles:
            raise ValueError(f"profil inconnu : {pid!r}")
        overlay = self.prefs.overlay()
        slot = self._overlay_slot(overlay, pid)
        for rid, change in as_object(msg.get("changes")).items():
            slot[rid] = deep_merge(as_object(slot.get(rid)), as_object(change))
        errors = self._store(overlay)
        if errors:
            self.post({"cmd": "rules_error", "errors": i18n.validation(self.lang, errors)})
            return
        self.post({"cmd": "rules_saved"})
        self._post_rules(pid)

    def _cmd_rules_reset(self, msg: JSONObject) -> None:
        pid, rid = str(msg["profile_id"]), msg.get("rule_id")
        overlay = self.prefs.overlay()
        if rid:
            slot = self._overlay_slot(overlay, pid)
            slot.pop(rid, None)
        elif pid == MODEL:
            overlay.pop(MODEL, None)
        else:
            as_object(overlay.get("profiles")).pop(pid, None)
        self._store(_prune(overlay))
        self._post_rules(pid)

    # ------------------------------------------------------------------ règles perso
    @staticmethod
    def _custom_base(overlay: JSONObject) -> RuleSet:
        """Règles livrées + règles perso du calque, sans les ajustements par profil : référence des « modifié » et de
        la validation des ajustements (une règle perso ajustée se valide contre sa propre base)."""
        custom = overlay.get("custom")
        return load_ruleset({"custom": custom}) if custom else base_ruleset()

    def _standby(self) -> list[JSONObject]:
        return [{"key": k, "label": catalog.display_label(k, self.lang)} for k in self.ruleset.unacknowledged]

    def _values(self, r: Rule) -> list[JSONObject] | None:
        """Valeurs proposées par Orca pour une règle perso de liste (menus de l'onglet Règles)."""
        e = catalog.entry(r.key) if r.custom and r.key else None
        if e is None or e.type not in ("enum", "bool"):
            return None
        return [{"value": v, "label": labels.value_text(e.key, v, self.lang)} for v in (e.values or ("0", "1"))]

    def _checked_keys(self) -> set[str]:
        """Réglages déjà vérifiés : par une règle livrée ou une règle perso."""
        keys = {r.key for p in base_ruleset().profiles.values() for r in p.rules.values() if r.key}
        return keys | set(as_object(self.prefs.overlay().get("custom")))

    def _cmd_catalog_get(self, msg: JSONObject) -> None:
        checked = self._checked_keys()
        pages: dict[tuple[str, str], JSONObject] = {}
        for e in sorted(catalog.entries(), key=lambda e: e.target != Target.PROCESS):   # tri stable : ordre d'Orca
            if e.key in checked:
                continue
            page = pages.setdefault((e.target.value, e.page), {
                "target": e.target.value, "page": e.page, "label": catalog.page_label(e.page, self.lang),
                "settings": []})
            values = e.values if e.type == "enum" else ("0", "1") if e.type == "bool" else ()
            page["settings"].append({
                "key": e.key, "label": catalog.display_label(e.key, self.lang),
                "group": catalog.group_label(e.group, self.lang), "type": e.type, "unit": labels.unit(e.key, self.lang),
                "values": [{"value": v, "label": labels.value_text(e.key, v, self.lang)} for v in values],
                "min": e.min, "max": e.max})
        profs = self.ruleset.profiles
        groups = [{"id": p.id, "label": _label(p.label, self.lang, p.id),
                   # « Défaut » vaut pour les filaments non reconnus seulement : cocher ne coche pas ses enfants
                   "children": [] if p.id == "default" else sorted(c.id for c in profs.values() if c.extends == p.id)}
                  for p in sorted(profs.values(), key=lambda p: (p.id == "default", p.id))]
        self.post({"cmd": "catalog", "pages": list(pages.values()), "groups": groups})

    def _cmd_custom_add(self, msg: JSONObject) -> None:
        key = str(msg.get("key") or "")
        bounds = as_object(msg.get("bounds"))
        entry: JSONObject = {"kind": msg.get("kind"), "groups": msg.get("groups"), "severity": msg.get("severity"),
                             "levels": {lv: copy.deepcopy(bounds) for lv in LEVEL_IDS}}
        errors = validate_custom(key, entry, list(self.ruleset.profiles), checked_keys=self._checked_keys())
        if errors:
            codes = {cell.rsplit("/", 1)[-1]: code for cell, code in errors.items()}
            self.post({"cmd": "custom_error", "errors": i18n.validation(self.lang, codes)})
            return
        overlay = self.prefs.overlay()
        _child(overlay, "custom")[key] = entry
        if self._store_or_report(overlay):
            self._post_rules(str(as_object(entry)["groups"][0]))

    def _store_or_report(self, overlay: JSONObject) -> bool:
        """Enregistre le calque ; en cas de refus, le signale à la page au lieu de faire comme si c'était fait."""
        errors = self._store(overlay)
        if errors:
            self.post({"cmd": "custom_error", "errors": i18n.validation(self.lang, errors)})
        return not errors

    def _custom_entry(self, overlay: JSONObject, msg: JSONObject) -> JSONObject:
        key = str(msg.get("key") or "")
        entry = as_object(overlay.get("custom")).get(key)
        if not is_object(entry):
            raise ValueError(f"règle perso inconnue : {key!r}")
        return entry

    def _custom_flag(self, msg: JSONObject, flag: str) -> None:
        overlay = self.prefs.overlay()
        self._custom_entry(overlay, msg)[flag] = True
        if self._store_or_report(overlay):
            self._post_rules(str(msg.get("profile_id") or self._shown_profile()))

    def _cmd_custom_ack(self, msg: JSONObject) -> None:
        self._custom_flag(msg, "acknowledged")

    def _cmd_custom_reactivate(self, msg: JSONObject) -> None:
        self._custom_flag(msg, "reactivated")

    def _cmd_custom_delete(self, msg: JSONObject) -> None:
        overlay = self.prefs.overlay()
        entry = self._custom_entry(overlay, msg)
        key = str(msg["key"])
        as_object(overlay.get("custom")).pop(key, None)
        for pov in as_object(overlay.get("profiles")).values():   # ajustements par profil : partent avec la règle
            as_object(as_object(pov).get("rules")).pop(CUSTOM_PREFIX + key, None)
        if self._store_or_report(_prune(overlay)):
            groups = as_object(entry).get("groups")
            first = groups[0] if isinstance(groups, list) and groups else self._shown_profile()
            self._post_rules(str(msg.get("profile_id") or first))

    def _shown_profile(self) -> str:
        return self._last_slot1_profile or "pla"


def _child(d: JSONObject, key: str) -> JSONObject:
    """Objet `d[key]`, créé vide s'il manque ou n'est pas un objet."""
    v = d.get(key)
    if not is_object(v):
        v = d[key] = {}
    return v


def _prune(d: JSONObject) -> JSONObject:
    """Retire récursivement les objets vides."""
    out = {k: _prune(v) if is_object(v) else v for k, v in d.items()}
    return {k: v for k, v in out.items() if v != {}}


def _filament_edit_state(orca_mod: OrcaModule) -> tuple[str | None, list[str]]:

    """(nom du preset filament en cours d'édition s'il a des modifications non enregistrées, noms des slots)."""
    try:
        bundle = orca_mod.host.preset_bundle()
        edited = bundle.filaments.get_edited_preset()
        dirty = edited.name if edited is not None and edited.is_dirty else None
        return dirty, list(bundle.current_filament_preset_names())
    except Exception:   # API absente : on laisse Orca gérer, comme avant
        return None, []


def _slots_label(slots: list[int], names: list[str] | None, lang: str) -> str:
    """« slot 2 (Bambu PETG HF @BBL X1C) » ; plusieurs slots séparés par des virgules."""
    names = names or []
    return ", ".join(i18n.t(lang, "slot_label", slot=s, name=names[s - 1]) if 0 < s <= len(names)
                     else i18n.t(lang, "slot_only", slot=s) for s in slots)

