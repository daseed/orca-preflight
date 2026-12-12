"""Exécuteur d'un scénario dans Orca : pilote le vrai `Controller`, comme la page, et juge chaque cas.

Le script est un générateur qui tourne sur le thread UI (lectures du modèle et des presets) et qui « cède » :
- `Work(fn)` : `fn` part sur un worker (transactions : `filament.begin_update` est refusé sur le thread UI) ;
- `Until(pred, label)` : attendre qu'une réponse du contrôleur arrive.
Chaque tick de la pompe le fait avancer. Une étape qui dépasse `step_timeout_s` reçoit `StepTimeout`."""
from __future__ import annotations

import json
import sys
import threading
import time
import traceback
from collections.abc import Callable, Generator
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..controller import Controller
from ..rules.loader import load_ruleset
from ..types import JSONObject
from .scenario import Case, Scenario, Target
from .texts import tr
from .verdict import Outcome, Status, check, judge_apply, judge_findings, merge

if TYPE_CHECKING:
    from ..orca_api import OrcaModule
    from .pump import Pump


def log(msg: str) -> None:
    print(f"[preflight-selftest] {msg}", file=sys.stderr, flush=True)


class StepTimeout(Exception):
    pass


@dataclass
class Work:
    fn: Callable[[], object]
    label: str


@dataclass
class Until:
    pred: Callable[[], JSONObject | None]
    label: str


type Step = Work | Until
type Script = Generator[Step, Any, None]


def _spawn_thread(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="orca-preflight-selftest", daemon=True).start()


class Runner:
    def __init__(self, orca_mod: OrcaModule, scenario: Scenario, out_dir: Path, pump: Pump,
                 make_controller: Callable[[Callable[[JSONObject], None]], Controller], step_timeout_s: float = 20,
                 clock: Callable[[], float] = time.monotonic, spawn: Callable[[Callable[[], None]], None] = _spawn_thread):
        self.orca = orca_mod
        self.scenario = scenario
        self.model = Path(scenario.model).stem
        self.out_dir = out_dir
        self.pump = pump
        self.make_controller = make_controller
        self.step_timeout_s = step_timeout_s
        self.clock = clock
        self.spawn = spawn
        self.outcomes: list[Outcome] = []
        self.current_case: str | None = None
        self.restoring = False
        self._posted: list[JSONObject] = []
        self._lock = threading.Lock()
        self._script: Script | None = None
        self._step: Step | None = None
        self._step_t0 = 0.0
        self._work: tuple[bool, object] | None = None   # (réussi, valeur ou exception)
        self._step_id = 0   # un worker en retard (étape expirée) ne doit pas répondre à l'étape suivante
        self._done = False
        self.ctl: Controller | None = None
        self._applied_originals: dict[Target, dict[str, str | None]] = {}

    # ------------------------------------------------------------------ cycle
    def start(self) -> None:
        """Thread UI, dans l'événement de démarrage : `storage()` n'y est permis que là (contexte plugin)."""
        try:
            self.ctl = self.make_controller(self._post)
            if self.scenario.overlay is not None:   # dossier de données jetable : rien à restaurer
                self.ctl.prefs._write("overlay.json", self.scenario.overlay)
                self.ctl.ruleset = load_ruleset(self.scenario.overlay)
            self._script = self._main()
            self._advance(None)
        except Exception as exc:   # sans ce result.json, le lanceur conclurait à tort « Orca bloqué »
            log("erreur au démarrage : " + "".join(traceback.format_exception(exc)))
            self._abort(tr("start_error", exc=repr(exc)))
            return
        if not self._done:
            self.pump.start(self.tick)

    def tick(self) -> None:
        if self._done:
            return
        try:
            self._touch("heartbeat")
            step = self._step
            if isinstance(step, Work):
                with self._lock:
                    work, self._work = self._work, None
                if work is not None:
                    ok, value = work
                    if ok:
                        self._advance(value)
                    else:
                        self._throw(value if isinstance(value, BaseException) else RuntimeError(str(value)))
                    return
            elif isinstance(step, Until):
                got = step.pred()
                if got is not None:
                    self._advance(got)
                    return
            if step is not None and self.clock() - self._step_t0 > self.step_timeout_s:
                self._throw(StepTimeout(step.label))
        except Exception as exc:   # jamais d'exception vers Orca
            log("erreur de l'exécuteur : " + "".join(traceback.format_exception(exc)))
            self._abort(tr("runner_error", exc=repr(exc)))

    def _advance(self, value: object) -> None:
        self._resume(lambda s: s.send(value))

    def _throw(self, exc: BaseException) -> None:
        self._resume(lambda s: s.throw(exc))

    def _resume(self, go: Callable[[Script], Step]) -> None:
        assert self._script is not None
        try:
            step = go(self._script)
        except StopIteration:
            self._finish()
            return
        self._step, self._step_t0 = step, self.clock()
        self._step_id += 1
        with self._lock:
            self._work = None
        if isinstance(step, Work):
            fn, sid = step.fn, self._step_id

            def job() -> None:
                try:
                    res: tuple[bool, object] = (True, fn())
                except Exception as exc:
                    res = (False, exc)
                with self._lock:
                    if sid == self._step_id:
                        self._work = res
            self.spawn(job)
            if self._work is not None:   # worker synchrone (tests) : résultat déjà là
                self.tick()

    def _abort(self, why: str) -> None:
        done = {o.case_id for o in self.outcomes}
        for c in self.scenario.cases:
            if c.id not in done:
                self.outcomes.append(check(c.id, self.model, why, self._how(c)))
        self._finish()

    def _finish(self) -> None:
        if self._done:
            return
        self._done = True
        result = {"outcomes": [{"case_id": o.case_id, "model": o.model, "status": o.status.value,
                                "messages": o.messages} for o in self.outcomes],
                  "manual": self.scenario.manual}
        tmp = self.out_dir / "result.json.tmp"
        tmp.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.out_dir / "result.json")   # écrit en dernier, d'un coup
        log(f"terminé : {len(self.outcomes)} cas")
        try:   # après le résultat : un échec de fermeture de la fenêtre ne doit pas le perdre
            self.pump.stop()
        except Exception as exc:
            log(f"fermeture de la pompe : {exc!r}")

    def _touch(self, name: str) -> None:
        (self.out_dir / name).write_text(str(time.time()))

    def _post(self, msg: JSONObject) -> None:
        with self._lock:
            self._posted.append(msg)

    def _clear_posted(self) -> None:
        with self._lock:
            self._posted.clear()

    def _reply(self, cmds: set[str]) -> Callable[[], JSONObject | None]:
        def pred() -> JSONObject | None:
            with self._lock:
                for i, m in enumerate(self._posted):
                    if m.get("cmd") in cmds:
                        del self._posted[: i + 1]
                        return m
            return None
        return pred

    # ------------------------------------------------------------------ accès Orca
    def _read(self, target: Target, key: str) -> str | None:
        b = self.orca.host.preset_bundle()
        if target == "process":
            return b.current_process_preset().config_value(key)
        if target == "printer":
            return b.current_printer_preset().config_value(key)
        slot = int(target.removeprefix("filament"))
        presets = b.current_filament_presets()
        p = presets[slot - 1] if slot <= len(presets) else None
        return p.config_value(key) if p is not None else None

    def _write(self, values: dict[Target, dict[str, str]]) -> None:
        """Worker. Une transaction par cible."""
        editors = self.orca.host.preset
        for target, kv in values.items():
            if not kv:
                continue
            if target == "process":
                tx = editors.process.begin_update()
            elif target == "printer":
                tx = editors.printer.begin_update()
            else:
                tx = editors.filament.begin_update(slot_number=int(target.removeprefix("filament")))
            for k, v in kv.items():
                tx.set(k, v)
            tx.commit()

    def _select_presets(self) -> None:
        """Worker, avant toute modification : la sélection n'ouvre alors aucun dialogue."""
        p, editors = self.scenario.presets, self.orca.host.preset
        if p.printer:
            editors.printer.begin_update(preset_name=p.printer).commit()
        if p.process:
            editors.process.begin_update(preset_name=p.process).commit()
        for slot, name in enumerate(p.filaments, start=1):
            editors.filament.begin_update(slot_number=slot, preset_name=name).commit()

    def _check_selection(self) -> None:
        """Thread UI. Orca pourrait ignorer un nom ou choisir un preset voisin : on relit ce qui est sélectionné."""
        p, b = self.scenario.presets, self.orca.host.preset_bundle()
        got = {"printer": b.current_printer_preset().name, "process": b.current_process_preset().name}
        names = list(b.current_filament_preset_names())
        wrong = [tr("selection_item", what=k, got=got[k], want=want)
                 for k, want in (("printer", p.printer), ("process", p.process)) if want and got[k] != want]
        wrong += [tr("selection_item", what=f"filament {i}", got=names[i - 1] if i <= len(names) else "—", want=want)
                  for i, want in enumerate(p.filaments, start=1) if i > len(names) or names[i - 1] != want]
        if wrong:
            raise RuntimeError(tr("selection_wrong", wrong="; ".join(wrong)))

    def _mismatch(self, values: dict[Target, dict[str, str | None]]) -> list[str]:
        return [tr("mismatch", target=t, key=k, got=repr(got), want=repr(v)) for t, kv in values.items() for k, v in kv.items()
                if (got := self._read(t, k)) != v]

    # ------------------------------------------------------------------ script
    def _how(self, c: Case) -> str:
        sets = ", ".join(f"{t}.{k} = {v}" for t, kv in c.set.items() for k, v in kv.items()) or tr("nothing")
        return tr("how", model=Path(self.scenario.model).name, sets=sets, level=c.level.value)

    def _main(self) -> Script:
        if self.scenario.presets.printer or self.scenario.presets.process or self.scenario.presets.filaments:
            try:
                yield Work(self._select_presets, tr("step_select"))
                self._check_selection()
            except Exception as exc:
                p = self.scenario.presets
                names = ", ".join(n for n in [p.printer, p.process, *p.filaments] if n)
                for c in self.scenario.cases:
                    self.outcomes.append(check(c.id, self.model, tr("preset_missing", names=names, exc=exc),
                                               tr("preset_missing_how")))
                return
        keys: dict[Target, set[str]] = {}
        for c in self.scenario.cases:
            for t, kv in [*c.set.items(), *c.expect_written.items()]:
                keys.setdefault(t, set()).update(kv)
        originals: dict[Target, dict[str, str | None]] = {t: {k: self._read(t, k) for k in ks}
                                                         for t, ks in keys.items()}
        broken: str | None = None
        for c in self.scenario.cases:
            self.current_case = c.id
            if broken:
                self.outcomes.append(check(c.id, self.model, broken, self._how(c)))
                continue
            self._applied_originals = {}
            try:
                out = yield from self._case(c)
            except StepTimeout as exc:
                out = check(c.id, self.model, tr("step_timeout", step=exc, s=f"{self.step_timeout_s:.0f}"),
                            self._how(c))
                # une réponse ou une écriture tardive peut encore arriver : rien de ce qui suit n'est sûr
                self.outcomes.append(out)
                broken = tr("uncertain", cid=c.id, step=exc)
                continue
            except Exception as exc:
                log(f"{c.id} : " + "".join(traceback.format_exception(exc)))
                out = check(c.id, self.model, tr("orca_error", exc=repr(exc)), self._how(c))
            self.outcomes.append(out)
            broken = yield from self._restore(c, originals)
        self.current_case = None

    def _restore(self, c: Case, originals: dict[Target, dict[str, str | None]]) -> Generator[Step, Any, str | None]:
        touched = {t: {k: v for k, v in originals.get(t, {}).items()
                       if k in c.set.get(t, {}) or k in c.expect_written.get(t, {})} for t in originals}
        for t, kv in self._applied_originals.items():   # clés écrites par « Appliquer », hors scénario
            for k, v in kv.items():
                touched.setdefault(t, {}).setdefault(k, v)
        writable = {t: {k: v for k, v in kv.items() if v is not None} for t, kv in touched.items()}
        self.restoring = True
        try:
            yield Work(lambda: self._write(writable), tr("step_restore"))
            bad = self._mismatch(touched)
            return tr("restore_failed", cid=c.id, what="; ".join(bad)) if bad else None
        except Exception as exc:
            return tr("restore_failed", cid=c.id, what=repr(exc))
        finally:
            self.restoring = False

    def _case(self, c: Case) -> Generator[Step, Any, Outcome]:
        assert self.ctl is not None
        if c.set:
            yield Work(lambda: self._write(c.set), tr("step_write"))
            bad = self._mismatch({t: dict(kv) for t, kv in c.set.items()})
            if bad:
                return check(c.id, self.model, tr("reread_differs", bad="; ".join(bad)),
                             self._how(c))
        b = self.orca.host.preset_bundle()
        unmet = [tr("need_value", key=k, got=repr(got), want=repr(want)) if want is not None else tr("need_missing", key=k)
                 for k, want in c.needs.items()
                 if not (got := b.full_config_value(k)) or (want is not None and got != want)]
        if unmet:
            return check(c.id, self.model, tr("precondition", unmet="; ".join(unmet)),
                         self._how(c))
        self._clear_posted()
        self.ctl.handle({"cmd": "analyze", "level": c.level.value})
        msg = yield Until(self._reply({"analysis", "error", "stale"}), tr("step_analyze"))
        if msg.get("cmd") != "analysis":
            return check(c.id, self.model, tr("ctl_answered", cmd=msg.get("cmd"), msg=msg.get("message") or "").strip(),
                         self._how(c))
        analysis = self.ctl.last_analysis()
        if analysis is None or analysis.id != msg.get("id"):
            return check(c.id, self.model, tr("analysis_lost"), self._how(c))
        out = judge_findings(c, self.model, analysis, self.scenario.ignore)
        if not c.apply:
            return out
        ids = [f.id for f in analysis.findings if f.rule_id in c.apply and f.corrections]
        if len(ids) < len(c.apply):
            return merge(out, Outcome(c.id, self.model, Status.FAIL,
                                      [tr("apply_missing")]))
        for f in analysis.findings:
            if f.id in ids:
                for corr in f.corrections:
                    t = "process" if corr.target.value == "process" else f"filament{corr.slot}"
                    self._applied_originals.setdefault(t, {}).setdefault(corr.key, self._read(t, corr.key))
        self._clear_posted()
        self.ctl.handle({"cmd": "apply", "analysis_id": analysis.id, "finding_ids": ids})
        res = yield Until(self._reply({"apply_result", "error", "stale"}), tr("step_apply"))
        if res.get("cmd") != "apply_result":
            return merge(out, check(c.id, self.model, tr("apply_answered", cmd=res.get("cmd")),
                                    self._how(c) + tr("how_apply")))
        written = {t: {k: self._read(t, k) for k in kv} for t, kv in c.expect_written.items()}
        return merge(out, judge_apply(c, self.model, res, written))
