"""Lanceur d'auto-test : joue des scénarios de recette dans le vrai OrcaSlicer 2.5.3, sur un dossier de données jetable.

Voir docs/superpowers/specs/2026-12-10-auto-test-orca-design.md. Ne touche jamais au dossier Orca de l'utilisateur
(lecture seule de quelques fichiers pour la copie) et ne tue que le processus Orca qu'il a lancé."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import Literal, Protocol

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


def orca_running() -> bool:
    return subprocess.run(["pgrep", "-x", "OrcaSlicer"], capture_output=True).returncode == 0


def prepare_datadir(src: Path, dest: Path) -> None:
    """Dossier de données Orca jetable : copie de `COPIED` depuis `src` (s'ils existent) et dossier d'échange."""
    dest.mkdir(parents=True, exist_ok=True)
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


def launch(binary: str, datadir: Path, model: Path) -> subprocess.Popen[bytes]:
    return subprocess.Popen([binary, "--datadir", str(datadir), str(model)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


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
