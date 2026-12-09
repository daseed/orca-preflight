# Orca Preflight v1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Construire le plugin OrcaSlicer 2.5.3 « Preflight » : onglet qui vérifie les réglages actifs selon un niveau (Standard/HQ/UHQ), le filament et le modèle, propose des corrections expliquées et applique celles cochées ; sous-onglet « Règles » éditable.

**Architecture:** Paquet Python pur `orca_preflight` livré en `.whl`. Un seul module lit Orca (`snapshot.py`) et un seul y écrit (`apply.py`) ; tout le reste (règles, profils, contrôles, géométrie, moteur) travaille sur des dataclasses et se teste hors Orca avec un faux module `orca`. L'UI est une page HTML unique servie à l'onglet et à la fenêtre de l'Accès rapide, pilotée par un `Controller` Python commun.

**Tech Stack:** Python 3.12 (CPython embarqué d'Orca), numpy, hatchling (build), pytest + jsonschema (dev), `uv` pour l'environnement de dev. HTML/CSS/JS vanilla.

**Spec:** `docs/superpowers/specs/2026-12-09-orca-preflight-design.md` · API vérifiée : `docs/notes/orca-2.5.3-plugin-api.md` · Spike de référence (fonctionne dans Orca) : `~/Library/Application Support/OrcaSlicer/orca_plugins/preflight_spike/preflight_spike.py` · Source Orca v2.5.3 : `git clone --depth 1 --branch v2.5.3 https://github.com/OrcaSlicer/OrcaSlicer.git` (sparse : `src/slic3r/plugin/`, `src/libslic3r/PrintConfig.cpp`, `resources/profiles/`).

## Global Constraints

- OrcaSlicer ≥ 2.5.3 ; `requires-python = ">=3.12"` ; wheel `py3-none-any`, projet `orca-preflight`, paquet importable `orca_preflight` dont `__init__.py` expose la classe `@orca.plugin`.
- Dépendance runtime unique : `numpy>=1.26` (déclarée, installée par le `uv` d'Orca). Aucun import Qt/wx/tk.
- **Toutes les valeurs de réglage lues via l'API sont des chaînes sérialisées** (`opt_serialize`) : `"80"`, `"0.4"`, `"100,nil,nil"`, `"no ironing"`, `"1"`. On écrit aussi des chaînes.
- Valeurs par variante d'extrudeur : ne modifier que la 1re valeur, recopier les autres telles quelles (`"100,nil,nil"` → `"60,nil,nil"`).
- Jamais de `tx` depuis le thread UI (`on_message` d'une page) : lancer un `threading.Thread`. Jamais d'appel `orca.host.ui.*` depuis un hook de slicing. `orca.host.app_info()` seulement sur le thread UI.
- Jamais d'écriture sur le preset Imprimante ; jamais de sauvegarde de preset.
- Logs : `print(..., file=sys.stderr)` préfixé `[preflight]`.
- Niveaux : ids `standard`, `hq`, `uhq`. Gravités : `blocking`, `advised`, `info` (affichées BLOQUANT / CONSEILLÉ / INFO ; BLOCKING / ADVISED / INFO).
- Textes UI et règles en `fr` et `en` ; langue = `app_info()["language"]` commençant par `fr` → `fr`, sinon `en`.
- Seuil d'écart couche 1 par défaut : `0.4` (±40 %).
- Dev : `uv run --python 3.12 --with-requirements requirements-dev.txt pytest` (la machine a Python 3.9 par défaut).

## Review Focus

1. **Valeurs non numériques ou spéciales** (`"nil"` en 1re position, pourcentages `"50%"`, chaîne vide) → la règle est ignorée pour cette clé, sans exception ni constat. Test : `tests/test_values.py::test_unparsable_values_are_skipped` (Tâche 1) et `tests/test_settings_checks.py::test_percent_value_skips_rule` (Tâche 5).
2. **Plateau vide** (aucun objet ou aucune instance imprimable) → les contrôles de réglages tournent, aucune règle modèle, pas d'erreur. Test : `tests/test_engine.py::test_empty_plate_runs_settings_only` (Tâche 7).
3. **Preset/modèle changé entre analyse et application** → application refusée, message « Relancez l'analyse », rien n'est écrit. Test : `tests/test_controller.py::test_apply_refused_when_stale` (Tâche 10).
4. **Calque utilisateur orphelin** après mise à jour du plugin (règle ou profil supprimé, champ renommé) → entrée ignorée et journalisée, le reste du calque s'applique. Test : `tests/test_rules_loader.py::test_overlay_orphans_are_ignored` (Tâche 2).
5. **Type de filament inconnu ou composite** (`"PLA-CF"`, `""`, `"Unknown"`) → profil `default`, l'en-tête l'indique. Test : `tests/test_profiles.py::test_unknown_type_falls_back_to_default` (Tâche 3).

---

## Arborescence

```
pyproject.toml                 build hatchling, deps, metadata
requirements-dev.txt           pytest, jsonschema, numpy, build
scripts/make_fixtures.py       résout les presets système d'Orca (inherits) → tests/fixtures/presets/*.json
scripts/dev_install.sh         build du .whl + installation dans orca_plugins/orca-preflight/
src/orca_preflight/
  __init__.py                  classe @orca.plugin, enregistrement des capabilities, permissions
  types.py                     dataclasses et enums partagés
  values.py                    parse/format des valeurs sérialisées
  i18n.py                      textes UI fr/en + choix de langue
  rules/loader.py              chargement profils JSON, extends, calque utilisateur, validation schéma
  rules/schema.json            schéma JSON des fichiers de profils et de model.json
  rules/data/filaments/*.json  default, pla, pla-silk, petg, abs-asa, tpu
  rules/data/model.json        règles liées au modèle
  profiles.py                  choix du profil pour un filament (match + spécificité)
  snapshot.py                  SEUL lecteur de l'API orca → Snapshot
  checks/settings.py           couche 2 (plages par niveau, plus restrictif, plafonds machine, surcharges objet)
  checks/baseline.py           couche 1 (écart au preset système)
  checks/geometry.py           détecteurs numpy (surplombs, contact, élancement, dessus plat)
  checks/model_rules.py        couche 3 : model.json × détecteurs
  engine.py                    analyze() : orchestration, déduplication, tri, empreinte
  apply.py                     SEUL écrivain : transactions, rapport
  prefs.py                     niveau mémorisé + calque utilisateur (stockage plugin)
  controller.py                protocole de messages page ⇄ Python
  capabilities.py              onglet Pages, script Accès rapide, événements de cycle de vie
  ui/page.html ui/page.css ui/page.js
  assets/preflight_tab.svg     (déplacé depuis assets/)
tests/
  conftest.py                  met tests/fake_orca en tête de sys.path, fabriques de Snapshot/maillages
  fake_orca/orca/__init__.py   faux module orca (signatures v2.5.3)
  fixtures/presets/*.json      presets résolus (générés par make_fixtures.py, commités)
  test_*.py
```

## Types partagés (Tâche 1, `types.py`) — référence pour toutes les tâches

```python
class Level(str, Enum): STANDARD="standard"; HQ="hq"; UHQ="uhq"
class Severity(str, Enum): BLOCKING="blocking"; ADVISED="advised"; INFO="info"   # ordre de tri : BLOCKING < ADVISED < INFO
class Target(str, Enum): PROCESS="process"; FILAMENT="filament"

@dataclass(frozen=True)
class Correction:
    target: Target
    key: str
    value: str                 # valeur sérialisée complète à écrire (variantes recopiées)
    slot: int | None = None    # 1-based, requis si target == FILAMENT

@dataclass
class Finding:
    id: str                    # f"{rule_id}|{target}|{slot or ''}|{object or ''}"
    rule_id: str
    severity: Severity
    title: str                 # déjà traduit
    reason: str                # déjà traduit
    key: str | None
    current: str | None        # valeur affichée (1re variante)
    proposed: str | None
    corrections: list[Correction]   # vide ⇒ pas de case à cocher
    note: str | None = None    # ex. « à corriger dans les réglages de l'objet », « limité par le TPU du slot 3 »
    object_name: str | None = None
    checked: bool = True       # défaut : True sauf INFO

@dataclass
class FilamentSlot:
    slot: int; name: str; filament_type: str; vendor: str
    chain_names: list[str]     # nom du preset + noms de sa chaîne inherits
    config: dict[str, str]     # valeurs sérialisées des clés utiles
    system_config: dict[str, str] | None   # preset système ancêtre, None si chaîne rompue

@dataclass
class ObjectInfo:
    name: str
    overrides: dict[str, str]          # réglages propres de l'objet (clés utiles seulement)
    support_painted: bool; has_support_enforcer: bool
    slots: set[int]                    # slots utilisés par ses volumes
    triangles: "np.ndarray | None"     # (n,3,3) float64 en repère monde, parties modèle seulement ; None si numpy absent

@dataclass
class Snapshot:
    process_name: str
    process: dict[str, str]            # config effective (full_config_value) des clés utiles
    process_system: dict[str, str] | None
    printer: dict[str, str]
    filaments: list[FilamentSlot]      # slots UTILISÉS uniquement (slot 1 si aucun objet)
    objects: list[ObjectInfo]
    numpy_available: bool
    fingerprint: str                   # cf. Tâche 4
```

---

### Task 1: Squelette du paquet, faux module `orca`, valeurs sérialisées

**Files:**
- Create: `pyproject.toml`, `requirements-dev.txt`, `src/orca_preflight/__init__.py` (vide pour l'instant), `src/orca_preflight/types.py`, `src/orca_preflight/values.py`, `src/orca_preflight/i18n.py`, `tests/conftest.py`, `tests/fake_orca/orca/__init__.py`, `tests/test_values.py`, `tests/test_fake_orca.py`
- Move: `assets/preflight_tab.svg` → `src/orca_preflight/assets/preflight_tab.svg`

**Interfaces:**
- Produces: `i18n.lang_from(app_language: str) -> str` (`"fr…"`→`"fr"`, sinon `"en"`) et `i18n.t(lang, key, **fmt) -> str` sur un dictionnaire `UI_TEXT` fr/en, amorcé ici avec les clés utilisées par les contrôles : `object_override_note`, `limited_by` (`{profile}`, `{slot}`), `same_fix_as` (`{title}`), `filament_conflict`, `model_unavailable` ; la Tâche 10 ajoute les clés d'interface.
- Produces: les types ci-dessus ; `values.first(v: str) -> str` ; `values.to_float(v: str) -> float | None` (1re variante ; `None` si `nil`, `%`, vide, non numérique) ; `values.replace_first(serialized: str, new_first: str) -> str` ; `values.format_number(x: float, decimals: int) -> str` (pas de zéros inutiles : `60.0`→`"60"`, `0.12`→`"0.12"`).
- Produces (fake `orca`) : `host.preset_bundle()` → objet avec `current_process_preset()`, `current_printer_preset()`, `current_filament_presets()`, `full_config_value(key)`, `prints/filaments.find_preset(name)` ; `Preset(name, config: dict, is_system: bool)` avec `config_value(key)` (None si absent) ; `host.model()` avec `objects()`, `current_plate_index()` ; `host.preset.process.begin_update()` et `host.preset.filament.begin_update(slot_number)` renvoyant une transaction qui enregistre les `set` et dont `commit()` met à jour la config du faux preset et renvoie `PresetUpdateResult(target_name, keys, dirty=True, shared_slots=[...])` ; `host.ui.create_window`, `host.plugin.storage()` (dossier tmp), `host.app_info()` ; `ExecutionResult.success/skipped/failure`, `PluginResult.RecoverableError`, `LifecycleEvent` (PresetSelected, PresetSaved, ProjectOpened, ObjectAdded, ObjectDeleted, ObjectChanged, ObjectTransformed), `pages.PagesPluginCapabilityBase` (avec `post_message` qui enregistre dans `self.posted`), `script.ScriptPluginCapabilityBase`, `plugin`, `base`, `register_capability`, `request_permissions`. Un drapeau `fake.fail_commit_for = {"process"|"filament:2"}` fait lever `ValueError("invalid value")` au commit. Le fake reproduit les signatures de `docs/notes/orca-2.5.3-plugin-api.md`, rien de plus.

- [ ] **Step 1: Écrire `pyproject.toml`** — `[project] name="orca-preflight"`, `version="0.1.0"`, `requires-python=">=3.12"`, `dependencies=["numpy>=1.26"]`, build `hatchling`, `[tool.hatch.build.targets.wheel] packages=["src/orca_preflight"]` (inclut JSON/HTML/SVG). `requirements-dev.txt` : `pytest`, `jsonschema`, `numpy`, `build`. `[tool.pytest.ini_options] testpaths=["tests"]`.
- [ ] **Step 2: Tests qui échouent** (`tests/test_values.py`)

```python
def test_first_and_float():
    assert values.first("100,nil,nil") == "100"
    assert values.to_float("0.4") == 0.4
def test_unparsable_values_are_skipped():
    for v in ["nil", "50%", "", "abc", "nil,100"]:
        assert values.to_float(v) is None
def test_replace_first_keeps_variants():
    assert values.replace_first("100,nil,nil", "60") == "60,nil,nil"
    assert values.replace_first("80", "60") == "60"
def test_lang_from():
    assert i18n.lang_from("fr_FR") == "fr" and i18n.lang_from("de_DE") == "en"
def test_format_number():
    assert values.format_number(60.0, 0) == "60"
    assert values.format_number(0.1234, 2) == "0.12"
```
`tests/test_fake_orca.py::test_transaction_commit_updates_config` : `begin_update().set("outer_wall_speed","60"); commit()` → `full_config_value("outer_wall_speed") == "60"` et `result.keys == ["outer_wall_speed"]`.

- [ ] **Step 3: Lancer** `uv run --python 3.12 --with-requirements requirements-dev.txt pytest -q` → FAIL (modules absents).
- [ ] **Step 4: Implémenter** `types.py`, `values.py`, le fake et `conftest.py` (insère `tests/fake_orca` en `sys.path[0]` ; fixture `fake` qui réinitialise l'état du fake entre tests).
- [ ] **Step 5: Relancer** → PASS.
- [ ] **Step 6: Commit** `git add -A && git commit -m "feat: squelette du paquet, types, valeurs sérialisées, faux module orca"`

---

### Task 2: Chargeur de règles, schéma, données v1, calque utilisateur

**Files:**
- Create: `src/orca_preflight/rules/__init__.py`, `rules/loader.py`, `rules/schema.json`, `rules/data/filaments/{default,pla,pla-silk,petg,abs-asa,tpu}.json`, `rules/data/model.json`, `tests/test_rules_loader.py`, `tests/test_rules_data.py`

**Interfaces:**
- Produces:
  - `Rule` (dataclass) : `id, target: Target, key: str | None, kind: str` (`"range"`, `"nozzle_ratio"`, `"enum_avoid"`, `"model"`), `levels: dict[str, dict]` (par id de niveau ; absent = règle inactive à ce niveau), `severity: Severity`, `enabled: bool`, `baseline: bool`, `baseline_tolerance: float` (défaut 0.4), `decimals: int`, `label: dict[lang,str]`, `text: dict[lang, {"title","reason"}]`, `detector: str | None`, `params: dict`, `correction: dict[str,str] | None` (clé→valeur à écrire, règles modèle).
  - `Profile` : `id, label: dict, extends: str | None, match: dict, rules: dict[str, Rule]` (**résolues** : héritage fusionné), `chain: list[str]` (ids du plus spécifique à `default`), `own_rule_ids: set[str]`.
  - `RuleSet` : `profiles: dict[str, Profile]`, `model_rules: dict[str, Rule]`.
  - `load_ruleset(overlay: dict | None = None) -> RuleSet` ; `validate_overlay(overlay: dict, ruleset: RuleSet) -> dict[str, str]` (cellule → message d'erreur, vide si OK) ; `base_rule(profile_id, rule_id) -> Rule` (valeur avant calque, pour ↺).
- Format JSON (le schéma l'impose) :

```json
{ "id": "pla", "extends": "default", "label": {"fr": "PLA", "en": "PLA"},
  "match": { "filament_type": ["PLA"], "vendor": [], "name_contains": [] },
  "rules": {
    "outer_wall_speed": { "target": "process", "key": "outer_wall_speed", "kind": "range",
      "levels": { "standard": {"max": 200}, "hq": {"max": 120}, "uhq": {"max": 60} },
      "severity": "advised", "baseline": true, "decimals": 0,
      "label": {"fr": "Vitesse paroi externe", "en": "Outer wall speed"},
      "text": { "fr": {"title": "...", "reason": "..."}, "en": {"title": "...", "reason": "..."} } } } }
```
  Un profil enfant ne redéclare qu'une partie d'une règle (fusion profonde champ par champ ; `levels` fusionné par niveau). `kind: "enum_avoid"` : `levels.<niveau> = {"avoid": [...], "propose": "..."}`. `kind: "nozzle_ratio"` : `min/max` en fraction de `nozzle_diameter`. `model.json` : `{"rules": {id: {detector, params, severity, levels: [ids], correction: {clé: valeur}, condition: {clé: [valeurs déclenchantes]}, label, text}}}`.
  Calque : `{"profiles": {profile_id: {"rules": {rule_id: {"levels"?, "severity"?, "enabled"?}}}}, "model": {rule_id: {"severity"?, "enabled"?, "params"?}}}` appliqué **après** résolution de l'héritage, uniquement sur le profil nommé.
- Valeurs v1 (spec §6, valeurs de départ) :

| règle (`target`) | default | pla | pla-silk | petg | abs-asa | tpu |
|---|---|---|---|---|---|---|
| `layer_height` nozzle_ratio (process) | std 0.5–0.7 · hq 0.3–0.5 · uhq 0.2–0.3 | = | = | = | = | = |
| `outer_wall_speed` max (process) | 200/120/60 | = | 120/80/50 | 150/90/50 | = | 40/30/25 |
| `inner_wall_speed` max (process) | 300/200/120 | = | 200/150/100 | 200/150/100 | = | 50/40/30 |
| `outer_wall_acceleration` max (process) | 5000/3000/2000 | = | = | 4000/2500/1500 | = | 2000/1500/1000 |
| `fan_max_speed` % (filament) | — | min 80 | min 80 | 20–70 | max 40 | min 50 |
| `ironing_standard` enum_avoid `ironing_type` (process) | standard : avoid `top, topmost, solid` → `no ironing`, `info` | = | = | = | = | = |

  `match` : pla `["PLA"]` ; pla-silk `["PLA"]` + `name_contains ["silk"]` (extends pla) ; petg `["PETG","PCTG"]` ; abs-asa `["ABS","ASA"]` ; tpu `["TPU","TPU-AMS"]` ; default `{}`. Gravités : `advised` partout sauf ironing (`info`). `baseline: true` sur les trois vitesses/accélérations, `false` ailleurs. `decimals` : 0 sauf `layer_height` (2).
  `model.json` : `overhang_without_support` (detector `overhang`, params `{min_area_mm2: 25, bed_tolerance_mm: 0.1, default_threshold_deg: 30}`, `blocking`, tous niveaux, condition `{"enable_support": ["0"]}`, correction `{"enable_support": "1", "support_type": "tree(auto)"}`) ; `small_contact_no_brim` (`contact_area`, `{max_contact_mm2: 150, bed_tolerance_mm: 0.1}`, `advised`, condition `{"brim_type": ["no_brim"]}`, correction `{"brim_type": "outer_only", "brim_width": "5"}`) ; `tall_thin` (`slenderness`, `{ratio: 5}`, `advised`, même condition/correction) ; `flat_top_no_ironing` (`flat_top`, `{min_area_mm2: 400}`, `info`, niveaux `["uhq"]`, condition `{"ironing_type": ["no ironing"]}`, correction `{"ironing_type": "top"}`). Textes fr/en : une phrase de raison compréhensible par un débutant.

- [ ] **Step 1: Tests qui échouent** (`tests/test_rules_loader.py`)

```python
def test_extends_merges_levels():
    rs = load_ruleset()
    r = rs.profiles["pla-silk"].rules["outer_wall_speed"]
    assert r.levels["uhq"]["max"] == 50 and r.severity == Severity.ADVISED   # hérité de default
    assert rs.profiles["pla-silk"].chain == ["pla-silk", "pla", "default"]
def test_overlay_applies_on_named_profile_only():
    rs = load_ruleset({"profiles": {"pla": {"rules": {"outer_wall_speed": {"levels": {"uhq": {"max": 70}}}}}}})
    assert rs.profiles["pla"].rules["outer_wall_speed"].levels["uhq"]["max"] == 70
    assert rs.profiles["pla-silk"].rules["outer_wall_speed"].levels["uhq"]["max"] == 50
def test_overlay_orphans_are_ignored(capsys):
    rs = load_ruleset({"profiles": {"nylon": {"rules": {}}, "pla": {"rules": {"gone": {"enabled": False},
                       "outer_wall_speed": {"enabled": False}}}}})
    assert rs.profiles["pla"].rules["outer_wall_speed"].enabled is False   # le reste s'applique
def test_validate_overlay_rejects_min_gt_max_and_negative():
    errs = validate_overlay({"profiles": {"petg": {"rules": {"fan_max_speed": {"levels": {"hq": {"min": 90, "max": 20}}}}}}}, load_ruleset())
    assert "petg/fan_max_speed/hq" in errs
    errs = validate_overlay({"profiles": {"pla": {"rules": {"outer_wall_speed": {"levels": {"hq": {"max": -5}}}}}}}, load_ruleset())
    assert "pla/outer_wall_speed/hq" in errs
```
`tests/test_rules_data.py` : tous les fichiers valident `schema.json` ; pas de cycle `extends` ; tout `extends` existe ; chaque règle a `fr` et `en` ; **aucun couple de profils de même spécificité dont les `match` se recouvrent** (même ensemble de critères non vides et intersection non vide sur chacun) ; `test_cycle_detected` charge un jeu temporaire `a→b→a` et attend `ValueError`.
- [ ] **Step 2: Lancer** → FAIL.
- [ ] **Step 3: Implémenter** `loader.py` (lecture via `importlib.resources`, validation `jsonschema` **uniquement en test** — à l'exécution, chargement tolérant : une règle invalide est ignorée et journalisée), `schema.json`, les 7 fichiers de données.
- [ ] **Step 4: Relancer** → PASS.
- [ ] **Step 5: Commit** `feat: règles JSON v1, héritage de profils, calque utilisateur`

---

### Task 3: Choix du profil de vérification

**Files:** Create `src/orca_preflight/profiles.py`, `tests/test_profiles.py`

**Interfaces:**
- Consumes: `RuleSet`, `Profile` (Tâche 2), `FilamentSlot` (Tâche 1).
- Produces: `select_profile(slot: FilamentSlot, ruleset: RuleSet) -> Profile`. Critère satisfait = `filament_type` (égalité insensible à la casse), `vendor` (égalité insensible à la casse), `name_contains` (sous-chaîne insensible à la casse dans **un** des `chain_names`). Un profil correspond si tous ses critères non vides sont satisfaits. Spécificité (plus grand gagne) : poids `name_contains`=4, `vendor`=2, `filament_type`=1 (donne marque+variante > variante > marque > type > default). Égalité : `id` alphabétique.

- [ ] **Step 1: Tests qui échouent**

```python
def test_silk_by_inherited_name(): # "Mon Sunlu brillant" hérite de "Generic PLA Silk @base"
    assert select_profile(slot(type="PLA", chain=["Mon Sunlu brillant", "Generic PLA Silk @base", "fdm_filament_pla"]), rs).id == "pla-silk"
def test_plain_pla(): assert select_profile(slot(type="pla", chain=["Bambu PLA Basic"]), rs).id == "pla"
def test_unknown_type_falls_back_to_default():
    for t in ["PLA-CF", "", "Unknown"]:
        assert select_profile(slot(type=t, chain=["x"]), rs).id == "default"
def test_vendor_variant_beats_variant(): # profil temporaire bambu-pla-silk injecté dans rs
    assert select_profile(slot(type="PLA", vendor="Bambu Lab", chain=["Bambu PLA Silk @base"]), rs2).id == "bambu-pla-silk"
```
- [ ] **Step 2: Lancer** → FAIL. **Step 3: Implémenter.** **Step 4: Relancer** → PASS.
- [ ] **Step 5: Commit** `feat: sélection du profil de vérification par type, marque et nom`

---

### Task 4: Snapshot — lecture d'Orca

**Files:** Create `src/orca_preflight/snapshot.py`, `scripts/make_fixtures.py`, `tests/fixtures/presets/*.json`, `tests/test_snapshot.py`

**Interfaces:**
- Consumes: fake `orca` (Tâche 1), `RuleSet` (pour la liste des clés utiles).
- Produces: `USEFUL_KEYS: frozenset[str]` = toutes les `key` des règles + clés de `condition`/`correction` de `model.json` + `nozzle_diameter, machine_max_speed_x, machine_max_speed_y, machine_max_acceleration_extruding, support_threshold_angle, filament_type, filament_vendor, inherits, extruder` ; `take_snapshot(orca_mod, ruleset) -> Snapshot`.
- Règles de lecture :
  - process : `bundle.full_config_value(k)` pour chaque clé utile non `None` ; printer : `current_printer_preset().config_value(k)`.
  - chaîne système : à partir du preset, suivre `config_value("inherits")` via `collection.find_preset(nom)` jusqu'au premier `is_system` ; chaîne rompue (nom vide avant un système, preset introuvable, boucle) → `None`.
  - slots utilisés : pour chaque objet, chaque volume `is_model_part()` : `volume.extruder_id()` si > 0, sinon `object.config_value("extruder")` si > 0, sinon 1. Aucun objet → `{1}`. `FilamentSlot` lu sur `current_filament_presets()[slot-1]` ; slot hors liste → ignoré.
  - triangles monde : pour chaque instance `is_printable()`, chaque volume `is_model_part()` : `T = instance.matrix() @ volume.matrix()`, sommets `mesh.vertices()`, indices `mesh.triangles()` → tableau `(n,3,3)` concaténé par objet. Si `import numpy` échoue → `numpy_available=False`, `triangles=None`.
  - `has_support_enforcer` : un volume `is_support_enforcer()`. `support_painted` : `object.is_fdm_support_painted()`.
  - `fingerprint` : sha1 de `process_name` + valeurs `process` triées + noms/valeurs des filaments + (nom, nb instances, `bounding_box()` arrondi 0.1 mm) des objets.
- `scripts/make_fixtures.py ORCA_SRC OUT_DIR` : pour une liste fixe (`BBL/process/0.20mm Standard @BBL X1C.json`, `BBL/filament/Bambu PLA Basic @BBL X1C.json`, `Bambu PLA Silk @BBL X1C.json`, `Bambu PETG HF @BBL X1C.json`, `Bambu TPU 95A @BBL X1C.json`, `Bambu ABS @BBL X1C.json`, `BBL/machine/Bambu Lab X1 Carbon 0.4 nozzle.json`), fusionne la chaîne `inherits` (fichiers du même vendor, puis bases `fdm_*`) et écrit un JSON plat `{name, is_system:true, inherits_chain:[...], config:{k: valeur sérialisée}}` (listes jointes par `,`). Si un nom de fichier n'existe pas au tag, prendre l'équivalent le plus proche et le noter en tête du script.

- [ ] **Step 1: Générer les fixtures** `uv run --python 3.12 python scripts/make_fixtures.py <orca-src> tests/fixtures/presets` → 7 fichiers, chacun avec `filament_type` ou `layer_height` non vide.
- [ ] **Step 2: Tests qui échouent** (`tests/test_snapshot.py`, fake peuplé depuis les fixtures + un preset utilisateur `"Mon PLA"` héritant de `Bambu PLA Basic @BBL X1C`)

```python
def test_reads_process_values_as_strings(fake): assert snap.process["layer_height"] == "0.2"
def test_system_chain_resolved(fake): assert snap.filaments[0].system_config["fan_max_speed"] == fixture_value
def test_broken_chain_gives_none(fake): assert snap_with_orphan.filaments[0].system_config is None
def test_used_slots_from_volumes(fake): # volume extruder_id 0, objet extruder "2" ⇒ slot 2 seulement
    assert [f.slot for f in snap.filaments] == [2]
def test_world_triangles_apply_instance_matrix(fake): # cube 10 mm translaté de z=+5
    assert snap.objects[0].triangles[..., 2].min() == pytest.approx(5.0)
def test_fingerprint_changes_when_value_changes(fake): ...
```
- [ ] **Step 3: Lancer** → FAIL. **Step 4: Implémenter.** **Step 5: Relancer** → PASS.
- [ ] **Step 6: Commit** `feat: snapshot de l'état Orca (presets, chaînes système, objets en repère monde)`

---

### Task 5: Contrôles de réglages (couches 1 et 2)

**Files:** Create `src/orca_preflight/checks/__init__.py`, `checks/settings.py`, `checks/baseline.py`, `tests/test_settings_checks.py`, `tests/test_baseline.py`

**Interfaces:**
- Consumes: `Snapshot`, `RuleSet`, `Profile`, `select_profile`, `values.*`, `i18n.t` (Tâche 1). Titres/raisons : `rule.text[lang]` ; notes : `i18n.t`.
- Produces: `check_settings(snap: Snapshot, ruleset: RuleSet, level: Level, lang: str) -> list[Finding]` ; `check_baseline(snap, ruleset, level, lang) -> list[Finding]`.
- Comportement `check_settings` :
  - Règles `target=filament` : évaluées par slot avec le profil du slot ; correction `Correction(FILAMENT, key, value, slot)`.
  - Règles `target=process` : plage **la plus restrictive** parmi les profils des slots utilisés (min = max des min, max = min des max) ; `note` = « limité par le {label profil} du slot {n} » quand un autre profil que celui du slot 1 impose la borne retenue. Intersection vide → finding `INFO` sans correction (« conflit entre filaments »).
  - `range` : hors plage → proposition = borne la plus proche, `format_number(…, rule.decimals)`. `nozzle_ratio` : bornes × `to_float(printer["nozzle_diameter"])`. `enum_avoid` : valeur dans `avoid` → `propose`.
  - Plafonds machine : proposition de `*_speed` ≤ min(`machine_max_speed_x`, `machine_max_speed_y`) ; de `*_acceleration` ≤ `machine_max_acceleration_extruding` (valeurs absentes ou non numériques → pas de plafond).
  - Valeur actuelle non numérique (`to_float` None) → règle ignorée.
  - Règle `enabled=False` ou niveau absent de `levels` → ignorée.
  - Surcharges objet : pour chaque objet dont `overrides` contient la clé d'une règle process et dont la valeur viole la plage → finding distinct `object_name=…`, `corrections=[]`, `note` = texte « à corriger dans les réglages de l'objet ».
  - `checked` = `severity != INFO`.
- Comportement `check_baseline` : règles `baseline=True` uniquement, process contre `snap.process_system`, filament contre `slot.system_config` ; écart relatif `|v-ref|/ref > rule.baseline_tolerance` → `ADVISED`, proposition = valeur de référence ; `None` → rien. **Ne produit rien pour une clé déjà signalée par `check_settings`** (le moteur déduplique aussi, Tâche 7).

- [ ] **Step 1: Tests qui échouent**

```python
def test_uhq_outer_wall_too_fast(): # PLA, uhq, outer_wall_speed "200"
    f = one(check_settings(snap(process={"outer_wall_speed": "200"}), rs, Level.UHQ, "fr"), "outer_wall_speed")
    assert f.proposed == "60" and f.corrections == [Correction(Target.PROCESS, "outer_wall_speed", "60")]
def test_variants_preserved(): # "200,nil,nil" → "60,nil,nil"
def test_most_restrictive_across_slots_cites_tpu(): # slots PLA(1) + TPU(3), uhq → proposed "25", note mentionne slot 3
def test_layer_height_nozzle_ratio(): # buse 0.4, uhq, layer 0.2 → proposed "0.12"
def test_machine_cap(): # machine_max_speed_x "100", standard inner wall 400 → proposed "100" (pas 300)
def test_percent_value_skips_rule(): # outer_wall_speed "50%" → aucun finding
def test_filament_rule_per_slot(): # PETG fan_max_speed "100" hq → Correction(FILAMENT, "fan_max_speed", "70", slot=1)
def test_ironing_in_standard_is_info_unchecked()
def test_object_override_has_no_checkbox(): # objet override outer_wall_speed "200" en uhq → corrections == [], note
def test_disabled_rule_ignored()
# baseline
def test_baseline_deviation(): # system 200, current 100 (−50 %), tolerance 0.4 → ADVISED proposed "200"
def test_baseline_none_when_chain_broken()
def test_baseline_skips_keys_flagged_by_settings()
```
- [ ] **Step 2: Lancer** → FAIL. **Step 3: Implémenter.** **Step 4: Relancer** → PASS.
- [ ] **Step 5: Commit** `feat: contrôles des réglages par niveau et écart aux presets système`

---

### Task 6: Détecteurs géométriques et règles modèle (couche 3)

**Files:** Create `src/orca_preflight/checks/geometry.py`, `checks/model_rules.py`, `tests/meshes.py` (fabriques numpy : `cube(size, z0)`, `mushroom()` = tige 5×5×20 + chapeau 30×30×3 en surplomb horizontal, `bridge()`, `pin(d=4,h=40)`, `plate_top(80×80×2)`), `tests/test_geometry.py`, `tests/test_model_rules.py`

**Interfaces:**
- Produces (`geometry.py`, tableaux `(n,3,3)`) :
  - `overhang(tris, threshold_deg: float, bed_tol: float) -> tuple[float, float]` : (aire mm² des faces en surplomb, angle max de surplomb en degrés mesuré depuis la verticale). Face en surplomb : normale `nz < 0`, pente par rapport à l'horizontale `θ = degrees(acos(-nz))` < `threshold_deg`, et face pas posée sur le plateau (`min z du triangle > zmin + bed_tol`). `threshold_deg == 0` → `30` (comportement d'Orca pour les arbres).
  - `contact_area(tris, bed_tol) -> float` : aire des faces `nz < -0.99` dont les 3 sommets sont à `≤ zmin + bed_tol`.
  - `slenderness(tris) -> float` : hauteur / min(largeur x, largeur y) de la boîte englobante monde.
  - `flat_top_area(tris) -> float` : aire des faces `nz > 0.99` (hors plateau).
- Produces (`model_rules.py`) : `check_model(snap: Snapshot, ruleset: RuleSet, level: Level, lang: str) -> list[Finding]`. Par objet et par règle active au niveau : valeur effective des clés de `condition` = `overrides` de l'objet sinon `snap.process` ; condition vraie ET détecteur au-delà du seuil → finding `object_name=objet`, corrections = `Correction(PROCESS, k, v)` pour chaque entrée de `correction` (si l'une de ces clés est surchargée par l'objet → `corrections=[]` + note objet). `overhang_without_support` est sauté pour un objet `support_painted` ou `has_support_enforcer` (l'API ne localise pas la peinture : décision au niveau objet). `support_threshold_angle` lu dans `snap.process`. Titre avec l'angle arrondi (« surplombs de 62° détectés »).
  - `snap.numpy_available == False` → un seul finding `INFO` `model_unavailable` (texte i18n « Analyse du modèle indisponible (numpy absent) »), sans correction.

- [ ] **Step 1: Tests qui échouent**

```python
def test_cube_has_no_overhang(): assert overhang(cube(20, 0), 30, 0.1)[0] == 0
def test_mushroom_overhang(): area, ang = overhang(mushroom(), 30, 0.1); assert area > 800 and ang == pytest.approx(90, abs=1)
def test_threshold_zero_means_30()
def test_contact_area_cube(): assert contact_area(cube(20, 0), 0.1) == pytest.approx(400)
def test_pin_is_slender(): assert slenderness(pin()) > 5
def test_flat_top(): assert flat_top_area(plate_top()) >= 6400
# model_rules
def test_overhang_without_support_blocking(): # mushroom, enable_support "0"
    f = one(check_model(...), "overhang_without_support"); assert f.severity == Severity.BLOCKING
    assert Correction(Target.PROCESS, "enable_support", "1") in f.corrections
def test_overhang_skipped_when_support_painted()
def test_object_override_enable_support_respected() # override "1" ⇒ rien
def test_flat_top_only_in_uhq()
def test_numpy_unavailable_single_info()
```
- [ ] **Step 2: Lancer** → FAIL. **Step 3: Implémenter (vectorisé numpy).** **Step 4: Relancer** → PASS.
- [ ] **Step 5: Commit** `feat: détecteurs géométriques et règles liées au modèle`

---

### Task 7: Moteur d'analyse

**Files:** Create `src/orca_preflight/engine.py`, `tests/test_engine.py`

**Interfaces:**
- Consumes: Tâches 3–6.
- Produces: `@dataclass Analysis(id: str, level: Level, fingerprint: str, header: dict, findings: list[Finding])` ; `analyze(snap: Snapshot, ruleset: RuleSet, level: Level, lang: str) -> Analysis`.
  - `id` = uuid4 hex. `header` = `{"process": snap.process_name, "slots": [{"slot", "name", "profile_id", "profile_label"}]}`.
  - Ordre : couche 3, couche 2, couche 1 ; déduplication : deux findings dont les corrections touchent la même `(target, slot, key)` → on garde la plus grave (à gravité égale : couche la plus spécifique, ordre ci-dessus) ; l'autre est conservé avec `corrections=[]` et `note` « même correction que : {titre} ».
  - Tri final : gravité puis titre.

- [ ] **Step 1: Tests qui échouent**

```python
def test_empty_plate_runs_settings_only(): # objects=[], filaments=[slot1 PLA]
    a = analyze(snap_empty, rs, Level.UHQ, "fr"); assert a.findings and all(f.object_name is None for f in a.findings)
def test_dedup_same_key_keeps_most_severe(): # tall_thin + small_contact proposent brim_type ⇒ une seule case
def test_sorted_by_severity()
def test_header_lists_profile_per_slot()
```
- [ ] **Step 2: Lancer** → FAIL. **Step 3: Implémenter.** **Step 4: Relancer** → PASS.
- [ ] **Step 5: Commit** `feat: moteur d'analyse (orchestration, déduplication, tri)`

---

### Task 8: Application des corrections

**Files:** Create `src/orca_preflight/apply.py`, `tests/test_apply.py`

**Interfaces:**
- Consumes: `Correction`, fake/real `orca`.
- Produces: `@dataclass ApplyReport(applied: list[Correction], failed: list[tuple[Correction, str]], shared_warnings: list[str])` ; `apply_corrections(orca_mod, corrections: list[Correction]) -> ApplyReport`. **Doit être appelé hors thread UI** (documenté dans la docstring ; le Controller s'en charge).
  - Regroupe : une transaction `process` (`orca.host.preset.process.begin_update()`), puis une par slot filament croissant (`orca.host.preset.filament.begin_update(slot_number=slot)`). Une même `(target, slot, key)` en double → la première gagne.
  - Commit OK → toutes ses corrections dans `applied` ; `result.shared_slots` de longueur > 1 → avertissement « le preset {target_name} est partagé par les slots {…} ». Exception (`ValueError`/`RuntimeError`) → toutes les corrections de cette transaction dans `failed` avec `str(exc)`, et on continue avec les suivantes.
  - Refuse toute `Correction` dont la cible n'est pas `PROCESS`/`FILAMENT` (garde-fou anti-objectif : jamais l'imprimante).

- [ ] **Step 1: Tests qui échouent**

```python
def test_process_then_filament_transactions(fake)
def test_failed_transaction_does_not_block_others(fake): # fake.fail_commit_for={"process"}
    r = apply_corrections(orca, [proc, fil1]); assert r.failed[0][0] == proc and r.applied == [fil1]
def test_shared_slot_warning(fake)
def test_duplicate_key_first_wins(fake)
```
- [ ] **Step 2: Lancer** → FAIL. **Step 3: Implémenter.** **Step 4: Relancer** → PASS.
- [ ] **Step 5: Commit** `feat: application transactionnelle des corrections`

---

### Task 9: Préférences (niveau mémorisé, calque utilisateur)

**Files:** Create `src/orca_preflight/prefs.py`, `tests/test_prefs.py`

**Interfaces:**
- Produces: `class Prefs(storage_dir: str)` avec `level() -> Level` (défaut `Level.STANDARD`), `set_level(Level)`, `overlay() -> dict` (défaut `{}`), `save_overlay(overlay: dict, ruleset_base: RuleSet) -> dict[str,str]` (valide via `validate_overlay` ; erreurs ⇒ rien n'est écrit, erreurs renvoyées), `reset_profile(profile_id)`, `reset_all()`. Fichiers : `prefs.json` (`{"level": ...}`) et `overlay.json` dans `orca.host.plugin.storage()`, écrits de façon atomique (fichier temporaire + `os.replace`). JSON illisible → valeurs par défaut + log, fichier corrompu renommé `*.bak`.

- [ ] **Step 1: Tests qui échouent** : persistance du niveau ; `save_overlay` invalide n'écrit rien ; JSON corrompu → défaut + `.bak` ; `reset_profile("pla")` ne touche pas `petg`.
- [ ] **Step 2: Lancer** → FAIL. **Step 3: Implémenter.** **Step 4: Relancer** → PASS.
- [ ] **Step 5: Commit** `feat: préférences persistantes (niveau, calque de règles)`

---

### Task 10: Controller (protocole page ⇄ Python) et textes UI

**Files:** Create `src/orca_preflight/controller.py`, `tests/test_controller.py` ; Modify `src/orca_preflight/i18n.py`

**Interfaces:**
- Consumes: Tâches 2–9.
- Produces: compléter `UI_TEXT` (Tâche 1) avec les libellés des niveaux, gravités, sous-onglets, boutons et messages `stale`, `apply_done`, `apply_failed`, `unsaved_confirm`, `rules_saved`, `rules_invalid`.
- Produces: `class Controller(orca_mod, post: Callable[[dict], None], run_async: Callable[[Callable[[], None]], None], lang: str)` ; `handle(msg: dict) -> None` ; `mark_stale() -> None`. `run_async` = `threading.Thread(...).start()` en prod, exécution immédiate en test.
- Protocole (JSON) :

| page → Python | Python → page |
|---|---|
| `{"cmd":"init"}` | `{"cmd":"state","lang","level","ui":{…textes…},"profiles":[{"id","label"}]}` |
| `{"cmd":"set_level","level"}` | — (persisté) |
| `{"cmd":"analyze","level"}` | `{"cmd":"analysis","id","header","findings":[{id,severity,title,reason,key,current,proposed,note,object_name,checked,checkable}]}` (`checkable` = `bool(finding.corrections)`) |
| `{"cmd":"apply","analysis_id","finding_ids":[…]}` | `{"cmd":"apply_result","applied":[…],"failed":[{key,error}],"warnings":[…]}` puis nouvelle `analysis` |
| `{"cmd":"rules_get","profile_id"}` | `{"cmd":"rules","profile_id","chain":[labels],"rows":[{rule_id,label,levels,severity,enabled,inherited_from,modified}]}` |
| `{"cmd":"rules_save","profile_id","changes":{rule_id:{…}}}` | `{"cmd":"rules_saved"}` ou `{"cmd":"rules_error","errors":{"profil/règle/niveau": msg}}` |
| `{"cmd":"rules_reset","profile_id","rule_id"?}` | `rules` rafraîchi |
| — (`mark_stale`) | `{"cmd":"stale"}` |

  - `analyze` et `apply` passent par `run_async` (lecture du modèle + transactions hors thread UI) ; toute exception → `{"cmd":"error","message"}` + log.
  - `apply` : refuse si `analysis_id` ≠ dernière analyse, si `mark_stale()` a été appelé depuis, ou si `take_snapshot(...).fingerprint` ≠ celui de l'analyse → `{"cmd":"stale"}` et rien n'est écrit. Seuls les findings `checkable` (corrections non vides) cochés sont appliqués.
  - `rules_get` sans `profile_id` → profil du slot 1 de la dernière snapshot (sinon `pla`). `modified` = valeur du calque différente de `base_rule`.

- [ ] **Step 1: Tests qui échouent**

```python
def test_init_returns_state_with_saved_level()
def test_analyze_posts_findings()
def test_apply_only_checked_checkable_findings(fake)
def test_apply_refused_when_stale(fake): # analyse, puis fake modifie outer_wall_speed, puis apply
    assert posted[-1] == {"cmd": "stale"} and fake.writes == []
def test_apply_refused_after_mark_stale(fake)
def test_rules_save_invalid_reports_cells()
def test_rules_get_marks_inherited_and_modified()
def test_exception_is_reported_not_raised()
```
- [ ] **Step 2: Lancer** → FAIL. **Step 3: Implémenter.** **Step 4: Relancer** → PASS.
- [ ] **Step 5: Commit** `feat: controller et protocole de messages de l'UI`

---

### Task 11: Page HTML (Vérifier / Règles)

**Files:** Create `src/orca_preflight/ui/page.html`, `ui/page.css`, `ui/page.js`, `src/orca_preflight/ui/__init__.py` (`render_page() -> str` : HTML avec CSS et JS insérés inline), `tests/test_page.py`

**Interfaces:**
- Consumes: protocole de la Tâche 10, pont `window.orca.postMessage / onMessage` (messages reçus éventuellement en chaîne JSON → `JSON.parse`).
- Comportement (spec 5.4 et 5.4 bis, croquis à respecter) :
  - En-tête : deux sous-onglets **Vérifier** / **Règles**. Vérifier : sélecteur de niveau (3 boutons radio, envoie `set_level`), bouton **Analyser**, ligne d'en-tête (`process` + profil par slot), findings groupés par gravité (INFO repliée par défaut), chaque finding : case (absente si non `checkable`), titre, `current → proposed`, raison, note, nom d'objet ; bouton **Appliquer la sélection (n)** désactivé si n = 0 ; bandeau `stale` qui désactive Appliquer jusqu'à une nouvelle analyse ; zone de résultat d'application.
  - Règles : liste déroulante de profils, chaîne « hérite de », tableau (réglage, Standard, HQ, UHQ, gravité, actif) ; cellules éditables (min/max numériques, gravité en liste, actif en case) ; ✎ sur les cellules modifiées, ↺ par ligne ; **Rétablir tout**, **Annuler**, **Enregistrer** ; erreurs affichées dans la cellule ; quitter le sous-onglet ou changer de profil avec des modifications non enregistrées → `confirm()` avec `ui.unsaved_confirm`.
  - Envoie `{"cmd":"init"}` au chargement (les `post` avant chargement peuvent être perdus).
  - Couleurs uniquement via variables `--orca-*` (fond, texte, accent, bordure) ; gravité : rouge/orange/gris lisibles en thème clair et sombre.
  - Aucun texte en dur : tout vient de `state.ui`.

- [ ] **Step 1: Test qui échoue** `tests/test_page.py` : `render_page()` contient `<script>` et `<style>`, ne contient aucune URL `http`, référence `window.orca.postMessage`, et `page.js` ne contient aucune des chaînes fr/en de `UI_TEXT` (pas de texte en dur).
- [ ] **Step 2: Lancer** → FAIL. **Step 3: Implémenter.** **Step 4: Relancer** → PASS.
- [ ] **Step 5: Vérif visuelle hors Orca** : `uv run --python 3.12 python -c "from orca_preflight.ui import render_page; open('/tmp/p.html','w').write(render_page())"` puis ouvrir dans un navigateur avec un petit stub `window.orca` qui rejoue des messages enregistrés depuis `tests/test_controller.py` (stub dans `scripts/page_preview.html`, non livré) ; vérifier les deux sous-onglets.
- [ ] **Step 6: Commit** `feat: page Preflight (Vérifier / Règles)`

---

### Task 12: Capabilities, plugin, build et installation

**Files:** Create `src/orca_preflight/capabilities.py`, modifier `src/orca_preflight/__init__.py`, create `scripts/dev_install.sh`, `tests/test_capabilities.py`, modifier `README.md` (installation, construction, contribution aux règles).

**Interfaces:**
- Consumes: `Controller`, `render_page`, `i18n.lang_from`.
- Produces:
  - `PreflightTab(orca.pages.PagesPluginCapabilityBase)` : `get_name()` → `"Preflight"`, `get_icon()` → chemin absolu de `assets/preflight_tab.svg`, `get_ui()` → `render_page()`, `on_message(message: str)` → `json.loads` puis `controller.handle` (controller créé paresseusement avec `post=self.post_message`, `lang=lang_from(orca.host.app_info()["language"])` — `on_message` est sur le thread UI), `on_lifecycle_event(event, ctx)` → `controller.mark_stale()` pour `PresetSelected, PresetSaved, ProjectOpened, ObjectAdded, ObjectDeleted, ObjectChanged, ObjectTransformed`.
  - `PreflightQuick(orca.script.ScriptPluginCapabilityBase)` : `get_name()` → `"Preflight"`, `execute()` ouvre `orca.host.ui.create_window(html=render_page(), title="Preflight", width=760, height=640, on_message=…)` (modeless) avec son propre `Controller(post=window.post)`, renvoie `ExecutionResult.success()`.
  - `__init__.py` : `@orca.plugin class PreflightPlugin(orca.base)` dont `register_capabilities` appelle `orca.request_permissions(threading=True)` puis enregistre les deux capabilities.
  - `scripts/dev_install.sh` : `uv run --python 3.12 --with build python -m build --wheel --outdir dist`, puis remplace `~/Library/Application Support/OrcaSlicer/orca_plugins/orca-preflight/` par le seul `.whl` construit, et supprime le dossier `preflight_spike` s'il existe (après confirmation `read -p`).

- [ ] **Step 1: Tests qui échouent** (`tests/test_capabilities.py`, fake) : `PreflightTab().get_icon()` existe sur disque ; `on_message('{"cmd":"init"}')` provoque un `post_message` `state` ; un `LifecycleEvent.PresetSelected` poste `stale` après une analyse ; `PreflightPlugin().register_capabilities()` enregistre 2 capabilities et demande `threading=True`.
- [ ] **Step 2: Lancer** → FAIL. **Step 3: Implémenter.** **Step 4: Relancer toute la suite** `uv run --python 3.12 --with-requirements requirements-dev.txt pytest -q` → PASS.
- [ ] **Step 5: Build** `bash scripts/dev_install.sh` → `dist/orca_preflight-0.1.0-py3-none-any.whl` ; `unzip -l` montre `orca_preflight/rules/data/filaments/pla.json`, `orca_preflight/ui/page.js`, `orca_preflight/assets/preflight_tab.svg`, un seul `.dist-info` avec `METADATA` (`Requires-Dist: numpy>=1.26`), `WHEEL`, `RECORD`.
- [ ] **Step 6: Recette dans Orca 2.5.3 (avec le porteur du projet)** — redémarrer Orca, accepter la permission « threads », puis vérifier :
  1. Onglet **Preflight** présent avec l'icône (case grise, V vert dépassant en haut à droite).
  2. Preset UHQ + PLA + modèle champignon sans supports → BLOQUANT surplombs + CONSEILLÉ vitesses ; **Appliquer** → valeurs en orange dans Traitement, rien de sauvegardé.
  3. Filament « PLA Silk » → en-tête « Slot 1 : PLA Silk » ; vitesse paroi externe UHQ proposée à 50.
  4. Changer de preset après l'analyse → bandeau « relancer l'analyse », Appliquer désactivé.
  5. Sous-onglet **Règles** : modifier un max, ✎ affiché, **Enregistrer**, redémarrer Orca → valeur conservée ; ↺ la rétablit.
  6. Accès rapide (Espace) → « Preflight » ouvre la même page en fenêtre.
  7. Hors ligne (Wi-Fi coupé) : le plugin se charge toujours (dépendance numpy déjà installée).
  8. Langue d'Orca en anglais → textes en anglais.
- [ ] **Step 7: Commit** `feat: onglet, accès rapide, build et installation`

---

## Hors plan (rappel de la spec)
Blocage de l'impression, déclenchement automatique, G-code, calibrations, règles en ligne, création de profils/règles depuis l'UI, publication Orca Cloud et licence (à trancher avant publication).
