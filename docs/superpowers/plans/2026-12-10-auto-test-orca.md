# Mode auto-test dans Orca — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal :** Claude lance le vrai Orca 2.5.3 sur un dossier de données jetable. Le plugin y joue un scénario de recette
par le `Controller` et le lanceur produit un rapport OK / ÉCHEC / À VÉRIFIER.

**Architecture :** Deux moitiés.
- Côté Mac, un lanceur (`scripts/orca_selftest.py`) prépare le dossier, installe un wheel de test, lance Orca,
  le surveille par battement, le ferme puis écrit le rapport.
- Côté Orca, un paquet `orca_preflight/selftest/` présent seulement dans le wheel de test. Il se déclenche au
  chargement du modèle si un `scenario.json` existe, avance par « ticks » sur le thread UI et pilote le
  `Controller`. Les jugements (`verdict.py`) et le rapport (`report.py`) sont des fonctions pures, testées hors
  Orca.

**Tech Stack :** Python 3.12, hatchling (hook de build), pytest + `tests/fake_orca`, pyright strict, uv.

**Spec :** `docs/superpowers/specs/2026-12-10-auto-test-orca-design.md`

## Contraintes globales

- Orca **2.5.3** uniquement, macOS. Binaire : `/Applications/OrcaSlicer.app/Contents/MacOS/OrcaSlicer`
  (surcharge : variable `ORCA_BIN`).
- Le wheel publié (build sans variable) **ne contient pas** `orca_preflight/selftest/`. Wheel de test : build avec
  `ORCA_PREFLIGHT_SELFTEST=1`.
- Jamais d'écriture dans `~/Library/Application Support/OrcaSlicer`. Lecture seule de `OrcaSlicer.conf`, `user/` et
  `system/` pour la copie.
- Le lanceur refuse de démarrer si un processus `OrcaSlicer` tourne. Il ne tue que le processus qu'il a lancé.
- Délais : 60 s sans battement → bloqué ; 300 s au total par fichier de scénario ; 20 s par étape côté Orca.
- Codes de sortie : 0 = tout OK ; 1 = au moins un ÉCHEC ; 2 = seulement des À VÉRIFIER.
- Tout doute = **À VÉRIFIER**, jamais OK. Chaque À VÉRIFIER dit quoi regarder dans Orca.
- Logs côté Orca : `print(..., file=sys.stderr, flush=True)` préfixé `[preflight-selftest]`.
- Tests : `uv run --python 3.12 --with-requirements requirements-dev.txt pytest -q`. Typage :
  `uv run --python 3.12 --with-requirements requirements-dev.txt pyright` (strict, 0 erreur).
- Textes du rapport en français. Commits en français, au format `type(portée): …`.

## Points de vigilance pour la revue

1. **Orca déjà ouvert** (session de l'utilisateur) → refus net, rien n’est lancé ni tué. Test : Tâche 7.
2. **Preset du scénario absent** chez l'utilisateur → tout le fichier en À VÉRIFIER (« preset absent »), aucun ÉCHEC.
   Test : Tâche 6.
3. **Orca bloqué sur un dialogue** (plus de battement) → cas restants en À VÉRIFIER, capture d'écran jointe, Orca
   tué. Test : Tâche 2 (`wait_for` → `"idle"`) et Tâche 7 (cas passés en À VÉRIFIER).
4. **Remise en état ratée entre deux cas** → cas suivants en À VÉRIFIER, pas jugés sur un état faux. Test : Tâche 6.
5. **Wheel publié contaminé** par le paquet de test, ou **déclenchement sans scénario** → absence vérifiée par
   test. Tests : Tâche 1 et Tâche 6.

## Structure des fichiers

| Fichier | Rôle |
|---|---|
| `hatch_build.py` (créé) | hook hatch : inclut `selftest/` si `ORCA_PREFLIGHT_SELFTEST=1` |
| `pyproject.toml` (modifié) | exclut `selftest/` par défaut, déclare le hook |
| `src/orca_preflight/selftest/__init__.py` | `maybe_start()` : point d'entrée depuis l'onglet |
| `src/orca_preflight/selftest/scenario.py` | format des scénarios et chargement validé |
| `src/orca_preflight/selftest/verdict.py` | `Status`, `Outcome`, jugements purs |
| `src/orca_preflight/selftest/report.py` | rendu Markdown et code de sortie |
| `src/orca_preflight/selftest/pump.py` | pompe UI (mécanisme choisi par l'essai, Tâche 2) |
| `src/orca_preflight/selftest/runner.py` | machine à états qui pilote le `Controller` |
| `src/orca_preflight/capabilities.py` (modifié) | appel à `maybe_start` sur `ObjectAdded` / `ProjectOpened` |
| `src/orca_preflight/controller.py` (modifié) | accesseur public `last_analysis()` |
| `scripts/orca_selftest.py` | lanceur |
| `tests/orca_selftest/scenarios/*.json` | scénarios jouables |
| `tests/test_selftest_*.py` | tests unitaires |

---

### Tâche 1 : Séparation wheel publié / wheel de test

**Files :**
- Create : `hatch_build.py`, `src/orca_preflight/selftest/__init__.py` (vide pour l'instant, docstring seule)
- Modify : `pyproject.toml` (`[tool.hatch.build.targets.wheel]`)
- Test : `tests/test_selftest_build.py`

**Interfaces :**
- Produces : `ORCA_PREFLIGHT_SELFTEST=1` → wheel avec `orca_preflight/selftest/*` ; sans la variable → sans.

- [ ] **Step 1 : test qui échoue.** `test_release_wheel_excludes_selftest(tmp_path)` et
  `test_selftest_wheel_includes_it(tmp_path)`. Chacun lance
  `subprocess.run([sys.executable, "-m", "build", "--wheel", "--outdir", tmp_path], env=…)` (marqueur
  `@pytest.mark.slow`, à déclarer dans `pyproject`), ouvre le `.whl` avec `zipfile` et vérifie si
  `orca_preflight/selftest/__init__.py` est dans `namelist()`.
- [ ] **Step 2 :** lancer `pytest tests/test_selftest_build.py -q` (avec `--with build`) → le premier test échoue.
- [ ] **Step 3 :**
  - Dans `pyproject.toml`, ajouter `exclude = ["src/orca_preflight/selftest"]` et
    `[tool.hatch.build.targets.wheel.hooks.custom]` (path par défaut `hatch_build.py`).
  - Dans `hatch_build.py`, `class SelftestHook(BuildHookInterface)` : sa méthode `initialize(version, build_data)`
    ajoute `build_data["force_include"]["src/orca_preflight/selftest"] = "orca_preflight/selftest"` quand
    `os.environ.get("ORCA_PREFLIGHT_SELFTEST") == "1"`.
- [ ] **Step 4 :** relancer → 2 PASS. Vérifier aussi que `echo n | bash scripts/dev_install.sh` produit un wheel sans
  `selftest`.
- [ ] **Step 5 :** commit `build(selftest): paquet de test exclu du wheel publié`.

### Tâche 2 : Lanceur, partie Orca (dossier jetable, lancement, attente, arrêt)

**Files :**
- Create : `scripts/orca_selftest.py`
- Test : `tests/test_selftest_launcher.py`

**Interfaces :**
- Produces (module `orca_selftest`, importable en test via `sys.path` sur `scripts/`) :
  - `orca_running() -> bool` (via `pgrep -x OrcaSlicer`)
  - `prepare_datadir(src: Path, dest: Path) -> None` : copie `OrcaSlicer.conf`, `user/` et `system/` s'ils
    existent, et rien d'autre ; crée `dest/preflight_selftest/`
  - `install_wheel(wheel: Path, datadir: Path, name: str = "orca-preflight") -> None` : place le wheel dans
    `datadir/orca_plugins/<name>/`
  - `build_wheel(outdir: Path, selftest: bool) -> Path`
  - `launch(binary: str, datadir: Path, model: Path) -> subprocess.Popen[bytes]` :
    `[binary, "--datadir", str(datadir), str(model)]`
  - `wait_for(result: Path, heartbeat: Path, proc, idle_s: float = 60, total_s: float = 300, clock=time.monotonic, sleep=time.sleep) -> Literal["done", "idle", "total", "exited"]`
  - `stop(proc) -> None` : `terminate`, attendre 10 s, puis `kill`
  - `screenshot(dest: Path) -> Path | None` (`screencapture -x`)
  - `log_excerpt(datadir: Path) -> list[str]` : lignes contenant `[preflight` des `log/python_*.log`

- [ ] **Step 1 : tests qui échouent.**
  - `test_prepare_datadir_copies_only_whitelist` : source avec `OrcaSlicer.conf`, `user/a.json`, `system/b.json`,
    `log/x.log` et `orca_plugins/old/` → la destination a les trois premiers, ni `log/` ni `orca_plugins/old`, plus
    `preflight_selftest/`.
  - `test_install_wheel_places_single_wheel`.
  - `test_wait_for_done` / `_idle` / `_total` / `_exited` : faux `proc` (`poll()` renvoie `None`, ou `0` pour
    `exited`), horloge simulée, fichiers créés ou non.
  - `test_log_excerpt_keeps_preflight_lines`.
- [ ] **Step 2 :** lancer → échecs (`ModuleNotFoundError`).
- [ ] **Step 3 :** implémenter ces fonctions. `wait_for` considère le battement par sa date de modification.
  L'absence de battement compte depuis le lancement.
- [ ] **Step 4 :** relancer → PASS ; pyright 0 erreur.
- [ ] **Step 5 :** commit `feat(selftest): lanceur — dossier Orca jetable, lancement et surveillance`.

### Tâche 3 : ESSAI (jetable) — pompe UI, contexte plugin, type de plaque

But : lever le risque n° 1 avant d'écrire l'exécuteur. Code jetable dans le scratchpad, **non commité**. Seule la
note de résultats l'est. Si aucune pompe ne marche, **s'arrêter et revenir vers l'utilisateur** (le design change).

- [ ] **Step 1 :** écrire un plugin de sonde (`preflight_probe`, wheel minimal : `pyproject` + un module).
  - Il déclare `request_permissions(threading=True)` et un onglet Pages.
  - Dans `on_lifecycle_event(ObjectAdded|ProjectOpened)`, il note `threading.current_thread()` et si
    `orca.host.plugin.storage()` marche. Il ouvre une fenêtre `create_window` non modale dont le JS envoie
    `tick` toutes les 200 ms (même API JS que `ui/page.js` pour poster). Variante : `create_dock_panel`.
  - Dans le premier `on_message(tick)`, il note le thread et si `storage()` marche. Il lit
    `preset_bundle().current_process_preset().config_value("wall_loops")` et `model().objects()`.
  - Puis il lance un worker qui fait `process.begin_update()`, `set("wall_loops", "5")`, `commit()`, puis
    `filament.begin_update(slot_number=1)` sur une clé de température. Au tick suivant, il relit les deux valeurs.
  - Il essaie `full_config_value("curr_bed_type")`, puis `printer.begin_update().set("curr_bed_type", "Textured PEI Plate")` et relit.
  - Il essaie `process.begin_update(preset_name=<autre preset système>)` **sans** modification en cours :
    dialogue ou non ?
  - Il écrit tout en JSON dans `<datadir>/preflight_selftest/probe.json`.
- [ ] **Step 2 :** jouer la sonde avec les fonctions de la Tâche 2 (`prepare_datadir`, `install_wheel(…, "preflight_probe")`, `launch` sur `test-models/7_bloc_coques.stl`, `wait_for` sur `probe.json`, `stop`).
  Vérifier aussi qu'il n'y a pas d'assistant de premier démarrage ni de dialogue (capture d'écran).
- [ ] **Step 3 :** consigner les réponses dans `docs/notes/orca-2.5.3-plugin-api.md`, section « Auto-test (essai
  2026-12) » :
  - les événements arrivent-ils à l'onglet sans qu'il soit ouvert ?
  - sur quel thread ?
  - `storage()` est-il disponible dans l'événement, dans le tick ?
  - la pompe retenue ;
  - où lire et écrire `curr_bed_type` ;
  - la sélection de preset ouvre-t-elle un dialogue ?
- [ ] **Step 4 :** commit `docs(notes): résultats de l'essai d'auto-test dans Orca 2.5.3`.

### Tâche 4 : Scénarios — format et chargement

**Files :**
- Create : `src/orca_preflight/selftest/scenario.py`
- Test : `tests/test_selftest_scenario.py`

**Interfaces :**
- Produces :
  - `Target = str` ; valeurs valides : `"process"`, `"printer"`, `"filament1"` … `"filament9"`
  - `@dataclass(frozen=True) Expected(rule_id: str, changes: dict[str, tuple[str, str]] | None)` : clé →
    (valeur actuelle, proposée)
  - `@dataclass(frozen=True) Case(id: str, level: Level, set: dict[Target, dict[str, str]], present: list[Expected], absent: list[str], apply: list[str], expect_written: dict[Target, dict[str, str]], needs: list[str])`.
    `needs` : clés de config qui doivent être non vides, sinon le cas passe en À VÉRIFIER.
  - `@dataclass(frozen=True) Presets(printer: str | None, process: str | None, filaments: list[str])`
  - `@dataclass(frozen=True) Scenario(model: str, presets: Presets, cases: list[Case], manual: list[str])`
  - `class ScenarioError(ValueError)`
  - `load_scenario(data: JSONObject) -> Scenario` ; `scenario_from_file(path: Path) -> Scenario`
- Format JSON : celui de la spec §2, avec `"needs"` optionnel et `"apply"` = liste de `rule_id`.

- [ ] **Step 1 : tests qui échouent.**
  - `test_load_minimal` : le cas B1 de la spec donne `Case(id="B1", level=Level.STANDARD, set={"process": {"wall_loops": "1"}}, present=[Expected("wall_loops", {"wall_loops": ("1", "2")})], …)`.
  - `test_unknown_target_rejected` (`"filament0"`, `"buse"`) → `ScenarioError` qui cite le cas.
  - `test_unknown_level_rejected`.
  - `test_duplicate_case_id_rejected`.
  - `test_apply_must_reference_present_rule`.
  - `test_defaults` : `absent`, `apply`, `expect_written`, `needs` et `manual` vides par défaut.
- [ ] **Step 2 :** lancer → échecs.
- [ ] **Step 3 :** implémenter `load_scenario` (validation manuelle, messages en français qui nomment le cas).
- [ ] **Step 4 :** PASS ; pyright.
- [ ] **Step 5 :** commit `feat(selftest): format des scénarios`.

### Tâche 5 : Jugements et rapport

**Files :**
- Create : `src/orca_preflight/selftest/verdict.py`, `src/orca_preflight/selftest/report.py`
- Modify : `src/orca_preflight/controller.py` (ajout de `def last_analysis(self) -> Analysis | None`, sous verrou)
- Test : `tests/test_selftest_verdict.py`, `tests/test_selftest_report.py`, `tests/test_controller.py` (accesseur)

**Interfaces :**
- Consumes : `Case`, `Expected` (Tâche 4) ; `Analysis` / `Finding` (`engine.py`, `types.py` : `f.rule_id`,
  `f.changes[i].key/current/proposed`).
- Produces :
  - `class Status(Enum): OK = "OK"; FAIL = "ÉCHEC"; CHECK = "À VÉRIFIER"`
  - `@dataclass Outcome(case_id: str, model: str, status: Status, messages: list[str])`
  - `judge_findings(case: Case, analysis: Analysis) -> Outcome` :
    - constat attendu absent → FAIL ;
    - constat interdit présent → FAIL ;
    - `changes` différents → FAIL, sauf égalité numérique (`"2"` contre `"2.0"`) → CHECK « forme différente » ;
    - constats en plus → CHECK, avec la liste des `rule_id` ;
    - sinon OK.
  - `judge_apply(case: Case, apply_result: JSONObject, written: dict[Target, dict[str, str | None]]) -> Outcome` :
    - `failed` non vide, ou valeur relue différente → FAIL (forme différente → CHECK) ;
    - `warnings` non vides → CHECK, warnings recopiés ;
    - sinon OK.
  - `merge(a: Outcome, b: Outcome) -> Outcome` : le pire statut l'emporte (FAIL > CHECK > OK), messages concaténés.
  - `check(case_id: str, model: str, why: str, how: str) -> Outcome` : CHECK avec « quoi regarder dans Orca ».
  - `report.render(outcomes: list[Outcome], manual: list[str], title: str) -> str` (format de la spec §5 : en-tête
    avec les compteurs, puis sections ÉCHEC, À VÉRIFIER, Manuel ; les OK en une ligne de compteur)
  - `report.exit_code(outcomes: list[Outcome], manual: list[str]) -> int` (0, 1 ou 2 ; `manual` non vide → au moins 2)

- [ ] **Step 1 : tests qui échouent**, un par règle de jugement ci-dessus, avec des `Analysis` construites par
  `tests/factories.py`. Plus :
  - `test_render_counts_and_sections` ;
  - `test_exit_code_fail_beats_check` ;
  - `test_exit_code_manual_only_is_2` ;
  - `test_last_analysis_none_then_set`.
- [ ] **Step 2 :** lancer → échecs.
- [ ] **Step 3 :** implémenter.
- [ ] **Step 4 :** PASS ; pyright.
- [ ] **Step 5 :** commit `feat(selftest): jugements OK / ÉCHEC / À VÉRIFIER et rapport`.

### Tâche 6 : Exécuteur côté Orca

**Files :**
- Create : `src/orca_preflight/selftest/pump.py`, `src/orca_preflight/selftest/runner.py`, contenu de
  `src/orca_preflight/selftest/__init__.py`
- Modify : `src/orca_preflight/capabilities.py` (`on_lifecycle_event`)
- Test : `tests/test_selftest_runner.py`

**Interfaces :**
- Consumes : la pompe retenue par la Tâche 3 ; `Controller` (`handle`, `last_analysis`) ; Tâches 4 et 5.
- Produces :
  - `class Pump(Protocol): def start(self, tick: Callable[[], None]) -> None; def stop(self) -> None`
  - `pump.make_pump(orca_mod: OrcaModule) -> Pump` : implémentation retenue par l'essai
  - `class Runner`, `__init__(self, orca_mod, scenario: Scenario, out_dir: Path, pump: Pump, make_controller: Callable[[Callable[[JSONObject], None]], Controller], step_timeout_s: float = 20, clock=time.monotonic, spawn=_thread)`
    - `start() -> None` : appelé sur le thread UI, dans l'événement (le `Controller` y est créé, `storage()` est
      disponible)
    - `tick() -> None` : thread UI, fait avancer d'au plus une étape
  - fichiers écrits : `out_dir/heartbeat` (touché à chaque tick qui avance) et `out_dir/result.json` =
    `{"outcomes": [...], "manual": [...]}`, écrit **en dernier**
  - `selftest.scenario_dir(module_file: str) -> Path` : remonte jusqu'au dossier `orca_plugins`, puis
    `<parent>/preflight_selftest`
  - `selftest.maybe_start(orca_mod) -> Runner | None` : `None` si `scenario.json` est absent, ou si un runner tourne déjà
  - `capabilities.py` : sur `ObjectAdded` / `ProjectOpened`, faire
    `try: from . import selftest` (ImportError → rien), puis `selftest.maybe_start(orca)`, une seule fois par
    session
- Étapes par cas, dans l'ordre :
  1. `set` (worker) ;
  2. relecture de `set` (UI) ;
  3. vérification de `needs` (UI) ;
  4. `handle({"cmd": "analyze", "level": …})` (UI) ;
  5. attente du message `analysis` → `judge_findings` ;
  6. si `apply` : `handle({"cmd": "apply", "analysis_id", "finding_ids"})` puis attente d'`apply_result`, relecture
     des valeurs (UI) → `judge_apply` → `merge` ;
  7. remise aux valeurs d'origine (worker) ;
  8. relecture de contrôle (UI).

  Avant le premier cas : sélection des `presets` (worker), puis lecture des valeurs d'origine de toutes les clés
  touchées par le fichier.
- Règles À VÉRIFIER, via `check()` avec un « comment reproduire » :
  - étape > `step_timeout_s` ;
  - message `error` ou `stale` reçu du `Controller` ;
  - exception venue de l'API d'Orca ;
  - preset introuvable → **tous** les cas ;
  - relecture de `set` différente ;
  - `needs` vide ;
  - remise en état ratée → **tous les cas suivants**.
- Toute exception du runner est attrapée et journalisée en `[preflight-selftest]`. Elle donne un CHECK, jamais une
  exception vers Orca.

- [ ] **Step 1 : tests qui échouent** (faux `orca`, `FakePump` dont `tick` est appelé par le test en boucle,
  `spawn` synchrone, horloge simulée) :
  - `test_no_scenario_no_start(tmp_path)` : `maybe_start` → `None`, aucune fenêtre créée ;
  - `test_case_ok_end_to_end` : fixture `x1c`, cas `wall_loops` 1 → 2 avec `apply` ; à la fin, `result.json` vaut OK et
    `wall_loops` est revenu à sa valeur d'origine ;
  - `test_missing_preset_marks_all_check` ;
  - `test_restore_failure_marks_following_check` (le faux refuse le commit de remise : `state.fail_commit_for`) ;
  - `test_step_timeout_marks_check` (le `Controller` ne répond jamais : `make_controller` en renvoie un dont
    `handle` ne poste rien) ;
  - `test_needs_empty_marks_check` ;
  - `test_result_written_last_and_heartbeat_touched` ;
  - `test_lifecycle_without_selftest_module_is_noop` (`capabilities`, import masqué).
- [ ] **Step 2 :** lancer → échecs.
- [ ] **Step 3 :** implémenter (machine à états : liste d'étapes `(nom, thread, action, attente)` ; le runner garde
  l'index et la date de début de l'étape).
- [ ] **Step 4 :** PASS sur toute la suite ; pyright.
- [ ] **Step 5 :** commit `feat(selftest): exécuteur de scénarios dans Orca`.

### Tâche 7 : Lanceur complet et premiers scénarios réels

**Files :**
- Modify : `scripts/orca_selftest.py` (`main`)
- Create : `tests/orca_selftest/scenarios/7_bloc_coques.json`, `8_cylindre_vase.json`
- Test : `tests/test_selftest_launcher.py` (ajouts)

**Interfaces :**
- Consumes : Tâches 2, 4 et 5.
- Produces : `python scripts/orca_selftest.py [fichiers…]`. Par défaut, tous les fichiers du dossier de scénarios.
  - Sortie : le rapport sur stdout, plus `report.md` et `report.json` dans
    `--out` (par défaut `$TMPDIR/orca-selftest/<horodatage>/`), avec captures et extraits de log.
  - Code de sortie : celui de `report.exit_code`.
  - Statuts selon l'issue de `wait_for` :
    - `"idle"` ou `"total"` → les cas sans résultat deviennent CHECK « Orca bloqué, probablement sur un dialogue :
      voir capture » ;
    - `"exited"` → CHECK « Orca s'est fermé ».

- [ ] **Step 1 : tests qui échouent.**
  - `test_main_refuses_when_orca_running` (`orca_running` simulé à `True` → code 3, message « fermez OrcaSlicer »,
    `launch` jamais appelé) ;
  - `test_main_idle_turns_cases_into_check` (`launch` et `wait_for` simulés → `"idle"`) ;
  - `test_all_scenarios_files_load` : chaque JSON du dossier passe par `scenario_from_file`.
- [ ] **Step 2 :** lancer → échecs.
- [ ] **Step 3 :** écrire `main`.
  - Traduire dans les scénarios les tableaux A, B, C et D de `test-models/RECETTE_nouveaux_parametres.md` :
    `rule_id` de `rules/data/default.json` et `pla.json` (`wall_loops`, `top_shell`, `bottom_shell`,
    `initial_layer_speed`, `seam_random`, `nozzle_temperature`, `bed_temp_textured_pei`, `bed_temp_smooth_pei`).
  - Utiliser les noms des presets système de l'utilisateur (lus dans `system/`).
  - D2 à D4 : `needs: ["curr_bed_type"]` + réglage par le moyen trouvé à la Tâche 3, sinon `manual`.
  - D6 (PLA Silk) : un 3e fichier ou un `manual`, selon la Tâche 3 (sélection de preset sans dialogue).
  - E1 et tout F : `manual`.
- [ ] **Step 4 :** PASS ; pyright. Puis **jouer pour de vrai** (Orca fermé) :
  `uv run --python 3.12 --with build python scripts/orca_selftest.py`. Attendu : aucun ÉCHEC dû à l'outil.
  Chaque À VÉRIFIER doit avoir une raison lisible. Corriger l'outil tant que des doutes viennent de lui et non du
  plugin.
- [ ] **Step 5 :** commit `feat(selftest): lanceur complet et scénarios de new_parameters`.

### Tâche 8 : Documentation

**Files :**
- Modify : `README.md` et `README.fr.md` (section développeurs, 5 lignes : prérequis, commande, statuts, codes de
  sortie), `test-models/RECETTE_nouveaux_parametres.md` (en tête : « automatisé par
  `tests/orca_selftest/scenarios/…` ; reste manuel : E1, F »).

- [ ] **Step 1 :** écrire ces sections.
- [ ] **Step 2 :** toute la suite + pyright → verts.
- [ ] **Step 3 :** commit `docs: mode auto-test`.
