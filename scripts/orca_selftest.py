"""Lanceur d'auto-test : joue des scénarios de recette dans le vrai OrcaSlicer 2.5.3, sur un dossier de données jetable.

Voir docs/superpowers/specs/2026-12-10-auto-test-orca-design.md. Ne touche jamais au dossier Orca de l'utilisateur
(lecture seule de quelques fichiers pour la copie) et ne tue que le processus Orca qu'il a lancé."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal, Protocol

ROOT = Path(__file__).resolve().parents[1]
ORCA_BIN = os.environ.get("ORCA_BIN", "/Applications/OrcaSlicer.app/Contents/MacOS/OrcaSlicer")
USER_DATADIR = Path.home() / "Library" / "Application Support" / "OrcaSlicer"
# presets, paquets Python des plugins (numpy) et plugin réseau Bambu (sinon Orca ouvre un dialogue d'installation)
COPIED = ("OrcaSlicer.conf", "user", "system", "python", "plugins")
SELFTEST_DIR = "preflight_selftest"
PLUGIN_NAME = "orca-preflight"

WaitResult = Literal["done", "idle", "total", "exited"]


class Proc(Protocol):
    def poll(self) -> int | None: ...


def orca_pids() -> list[int]:
    r = subprocess.run(["pgrep", "-x", "OrcaSlicer"], capture_output=True, text=True)
    return [int(x) for x in r.stdout.split()]


def orca_running() -> bool:
    return bool(orca_pids())


def prepare_datadir(src: Path, dest: Path) -> None:
    """Dossier de données Orca jetable, recréé à neuf (un ancien result.json ou `loaded` fausserait le passage) :
    copie de `COPIED` depuis `src` (s'ils existent) et dossier d'échange."""
    shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True)
    for name in COPIED:
        s = src / name
        if s.exists():   # cp -c : clone APFS, instantané et sans place disque (plugins/ pèse ~200 Mo)
            subprocess.run(["cp", "-cR", str(s), str(dest / name)], check=True, capture_output=True)
    (dest / SELFTEST_DIR).mkdir(exist_ok=True)


def install_wheel(wheel: Path, datadir: Path, name: str = PLUGIN_NAME, *, capabilities: list[str],
                  version: str = "0.1.0") -> None:
    """Un seul wheel par dossier de plugin (Orca refuse un dossier qui en contient plusieurs). Orca désactive un
    plugin local qu'il découvre : l'état d'installation l'active d'emblée, avec la permission threading."""
    d = datadir / "orca_plugins" / name
    d.mkdir(parents=True, exist_ok=True)
    for old in d.glob("*.whl"):
        old.unlink()
    shutil.rmtree(d / "__whl_extracted__", ignore_errors=True)
    shutil.copy2(wheel, d / wheel.name)
    state = {"capabilities": [{c: True} for c in capabilities], "enabled": True, "installed_from": "local",
             "installed_version": version, "plugin_name": name,
             "permissions": {"events": ["FsReadWrite:open"], "fs_read": [], "fs_readwrite": [], "full_access": False,
                             "network_http": [], "network_socket": [], "process": [], "threading": True}}
    (d / ".install_state.json").write_text(json.dumps(state, indent=2))


def build_wheel(outdir: Path, selftest: bool) -> Path:
    env = {k: v for k, v in os.environ.items() if k != "ORCA_PREFLIGHT_SELFTEST"}
    if selftest:
        env["ORCA_PREFLIGHT_SELFTEST"] = "1"
    shutil.rmtree(outdir, ignore_errors=True)
    subprocess.run(["uv", "run", "-q", "--python", "3.12", "--with", "build", "python", "-m", "build", "--wheel",
                    "--outdir", str(outdir), str(ROOT)], env=env, check=True, capture_output=True)
    (whl,) = outdir.glob("*.whl")
    return whl


def launch(binary: str, datadir: Path) -> subprocess.Popen[bytes]:
    """Sans modèle : Orca charge un modèle passé en argument avant les plugins, et l'événement ObjectAdded est
    perdu. Le modèle est ouvert ensuite (`open_model`), une fois le plugin chargé."""
    return subprocess.Popen([binary, "--datadir", str(datadir)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def open_model(binary: str, model: Path) -> None:
    """Ouvre le modèle dans l'Orca déjà lancé (macOS transmet le fichier à l'instance en cours de l'app)."""
    app = next((p for p in Path(binary).parents if p.suffix == ".app"), Path(binary))
    subprocess.run(["open", "-a", str(app), str(model)], check=True, capture_output=True)


def wait_file(path: Path, proc: Proc, timeout_s: float, clock: Callable[[], float] = time.monotonic,
              sleep: Callable[[float], None] = time.sleep) -> bool:
    start = clock()
    while clock() - start < timeout_s:
        if path.exists():
            return True
        if proc.poll() is not None:
            return False
        sleep(0.5)
    return path.exists()


def _mtime(p: Path) -> float | None:
    try:
        return p.stat().st_mtime_ns
    except OSError:
        return None


def wait_for(result: Path, heartbeat: Path, proc: Proc, idle_s: float = 60, total_s: float = 300,
             clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep,
             mtime: Callable[[Path], float | None] = _mtime) -> WaitResult:
    """Attend `result`. « idle » : pas de battement pendant `idle_s` (compté depuis le lancement) ;
    « total » : `total_s` écoulées ; « exited » : Orca s'est fermé sans résultat."""
    start = last_beat = clock()
    seen = mtime(heartbeat)
    while True:
        if result.exists():
            return "done"
        if proc.poll() is not None:
            return "exited"
        now = clock()
        beat = mtime(heartbeat)
        if beat is not None and beat != seen:
            seen, last_beat = beat, now
        if now - start >= total_s:
            return "total"
        if now - last_beat >= idle_s:
            return "idle"
        sleep(1.0)


def stop(proc: subprocess.Popen[bytes]) -> None:
    if proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=10)


def screenshot(dest: Path) -> Path | None:
    r = subprocess.run(["screencapture", "-x", str(dest)], capture_output=True)
    return dest if r.returncode == 0 and dest.exists() else None


def log_excerpt(datadir: Path) -> list[str]:
    out: list[str] = []
    for f in sorted((datadir / "log").glob("python_*.log")):
        out += [line for line in f.read_text(errors="replace").splitlines() if "[preflight" in line]
    return out


# --------------------------------------------------------------------------- jeu des scénarios
SCENARIOS = ROOT / "tests" / "orca_selftest" / "scenarios"
REPORTS = ROOT / "selftest-reports"   # ignoré par git
WAIT_REASONS = {
    "idle": "Orca bloqué (plus de battement), probablement sur un dialogue : voir la capture",
    "total": "durée maximale dépassée, Orca semble bloqué : voir la capture",
    "exited": "Orca s'est fermé avant la fin",
    "not_loaded": "plugin non chargé par Orca (pas de signal « loaded » en 90 s)",
}
LOAD_TIMEOUT_S = 90


def find_model(model: str) -> Path | None:
    """Chemin du modèle (relatif au dépôt) s'il existe : test-models/ n'est pas versionné."""
    p = ROOT / model
    return p if p.is_file() else None


def _package() -> None:
    """Le paquet importe `orca`, qui n'existe que dans Orca : hors Orca, le faux des tests en tient lieu."""
    for p in (ROOT / "tests" / "fake_orca", ROOT / "src"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))


def run_scenario(path: Path, out: Path, wheel: Path, binary: str, version: str,
                 work: Path | None = None) -> tuple[list[Any], list[str]]:
    """Joue un fichier de scénario dans un Orca neuf ; renvoie (outcomes, manuel). Le datadir jetable va dans
    `work` (défaut : `out`), le log et la capture dans `out`."""
    _package()
    from orca_preflight.selftest.scenario import scenario_from_file
    from orca_preflight.selftest.verdict import Outcome, Status, check

    sc = scenario_from_file(path)
    if not sc.cases:   # rien d'automatisable : seulement des vérifications manuelles
        return [], list(sc.manual)
    model = Path(sc.model).stem

    def all_check(why: str, how: str) -> list[Any]:
        return [check(c.id, model, why, how) for c in sc.cases]

    model_file = find_model(sc.model)
    if model_file is None:
        return all_check(f"modèle introuvable : {sc.model} (test-models/ n'est pas versionné) : fichier non joué",
                         f"remettre {sc.model} puis relancer {path.name}"), list(sc.manual)
    if orca_running():   # ouvert par l'utilisateur entre deux fichiers : ne rien lancer, ne rien tuer
        return all_check("OrcaSlicer a été ouvert pendant l'auto-test : fichier non joué",
                         f"fermer OrcaSlicer et relancer {path.name}"), list(sc.manual)
    datadir = (work or out) / f"data-{path.stem}"
    prepare_datadir(USER_DATADIR, datadir)
    install_wheel(wheel, datadir, capabilities=["Preflight"], version=version)
    shutil.copy2(path, datadir / SELFTEST_DIR / "scenario.json")
    proc = launch(binary, datadir)
    others: list[int] = []
    try:
        why: str
        if not wait_file(datadir / SELFTEST_DIR / "loaded", proc, LOAD_TIMEOUT_S):
            why = "not_loaded"
        elif proc.poll() is not None:   # sans l'Orca de test, `open -a` lancerait un Orca sur les vraies données
            why = "exited"
        else:
            open_model(binary, model_file)
            others = [p for p in orca_pids() if p != getattr(proc, "pid", None)]
            why = "other" if others else wait_for(datadir / SELFTEST_DIR / "result.json",
                                                  datadir / SELFTEST_DIR / "heartbeat", proc)
        shot = screenshot(out / f"{path.stem}.png") if why != "done" else None
    finally:
        stop(proc)   # seulement le processus lancé ici
    if others:
        return all_check(f"une autre instance d'OrcaSlicer tourne (pid {', '.join(map(str, others))}) : "
                         "le modèle a pu s'ouvrir ailleurs ; elle n'a pas été fermée",
                         "fermer cette instance à la main puis relancer"), list(sc.manual)
    (out / f"{path.stem}.log").write_text("\n".join(log_excerpt(datadir)) + "\n")
    if why == "done":
        res = json.loads((datadir / SELFTEST_DIR / "result.json").read_text(encoding="utf-8"))
        outcomes = [Outcome(o["case_id"], o["model"], Status(o["status"]), list(o["messages"])) for o in res["outcomes"]]
        seen = {o.case_id for o in outcomes}
        outcomes += [check(c.id, model, "cas absent du résultat d'Orca", f"rejouer {path.name}")
                     for c in sc.cases if c.id not in seen]
        return outcomes, list(res["manual"])
    hint = f" ({shot.name})" if shot else " (capture impossible : autoriser l'enregistrement de l'écran)"
    return all_check(WAIT_REASONS[why] + hint, f"rejouer {path.name} et regarder la fenêtre d'Orca"), list(sc.manual)


def run_file(path: Path, out: Path, wheel: Path, binary: str, version: str,
             work: Path | None = None) -> tuple[list[Any], list[str]]:
    """`run_scenario` sans jamais lever : une erreur du lanceur rend les cas du fichier À VÉRIFIER et la série
    continue (un scénario illisible donne une ligne À VÉRIFIER à son nom)."""
    from orca_preflight.selftest.scenario import scenario_from_file
    from orca_preflight.selftest.verdict import check
    try:
        return run_scenario(path, out, wheel, binary, version, work)
    except Exception as exc:
        try:
            sc = scenario_from_file(path)
        except Exception as bad:
            return [check("scénario", path.name, f"scénario illisible, rien n'a été joué : {bad}",
                          f"corriger {path.name}")], []
        model = Path(sc.model).stem
        return [check(c.id, model, f"erreur du lanceur : {exc!r}", f"rejouer {path.name}") for c in sc.cases], \
            list(sc.manual)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Auto-test du plugin dans OrcaSlicer 2.5.3 (dossier de données jetable).")
    ap.add_argument("scenarios", nargs="*", type=Path, help="fichiers de scénario (défaut : tous)")
    ap.add_argument("--out", type=Path, default=None, help="dossier du rapport (défaut : selftest-reports/<horodatage>)")
    args = ap.parse_args(argv)
    if orca_running():
        print("OrcaSlicer est ouvert : fermez OrcaSlicer puis relancez (l'auto-test ne touche pas à votre session).")
        return 3
    _package()
    from orca_preflight.selftest.report import exit_code, render

    files: list[Path] = args.scenarios or sorted(SCENARIOS.glob("*.json"))
    stamp = time.strftime("%Y%m%d-%H%M%S")
    out: Path = args.out or REPORTS / stamp
    # datadirs jetables (~200 Mo chacun) et wheel : hors du projet
    work = Path(tempfile.gettempdir()) / "orca-selftest" / stamp
    out.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    wheel = build_wheel(work / "wheel", selftest=True)
    version = wheel.name.split("-")[1]
    outcomes: list[Any] = []
    manual: list[str] = []
    for f in files:
        print(f"… {f.name}", flush=True)
        o, m = run_file(f, out, wheel, ORCA_BIN, version, work)
        outcomes += o
        manual += m
    text = render(outcomes, manual, "Auto-test Orca 2.5.3")
    (out / "report.md").write_text(text, encoding="utf-8")
    (out / "report.json").write_text(json.dumps(
        {"outcomes": [{"case_id": o.case_id, "model": o.model, "status": o.status.value, "messages": o.messages}
                      for o in outcomes], "manual": manual}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(text)
    print(f"Rapport : {out / 'report.md'}")
    return exit_code(outcomes, manual)


if __name__ == "__main__":
    sys.exit(main())
