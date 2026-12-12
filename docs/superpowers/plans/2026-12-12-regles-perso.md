# Règles perso — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal :** permettre d'ajouter depuis l'onglet Règles une vérification sur n'importe quel réglage Traitement ou
Filament d'Orca, pour des types de filament choisis, et ne compter pour un réglage Traitement que les filaments qui
impriment la pièce (règles livrées comprises).

**Architecture :** un catalogue des réglages (onglet, groupe, type, valeurs, libellés 23 langues) est généré au
build depuis les sources d'Orca 2.5.3 et livré dans le paquet. Les règles perso vivent dans le calque utilisateur
(`overlay.json`, section `custom`) ; le chargeur les injecte comme des règles ordinaires (id `custom:<clé>`) dans
les profils cochés, ce qui leur donne gratuitement le moteur, la correction, l'onglet Règles et les ajustements
par profil et par niveau. Le contrôleur expose le catalogue et les commandes d'ajout, suppression, réactivation.

**Tech Stack :** Python 3.12 pur (pytest, jsonschema en dev), page HTML/CSS/JS sans dépendance, OrcaSlicer 2.5.3.

**Spec :** `docs/superpowers/specs/2026-12-12-regles-perso-design.md` (à lire en entier avant de commencer).

## Global Constraints

- Branche `feat/regles-perso` ; commits en français, au format `type(portée): sujet` des commits existants, avec la
  ligne `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Tests : `uv run --python 3.12 --with-requirements requirements-dev.txt pytest -q` (faux module `orca` des tests).
- Source d'Orca : clone sparse du tag `v2.5.3` (`src/libslic3r/PrintConfig.cpp`, `src/slic3r/GUI/Tab.cpp`,
  `localization/i18n`) dans le scratchpad ; rien n'est inventé, tout texte vient d'Orca.
- Libellés montrés à l'utilisateur : ceux d'Orca, jamais une clé brute ; un réglage sans libellé anglais est exclu
  du catalogue.
- Textes d'interface nouveaux : dans `languages/<code>.json` (section `ui` ou `validation`) pour les 17 langues
  traduites, jamais en dur dans `page.js` (`tests/test_page.py` le vérifie).
- Il faut cocher **au moins un** groupe de filaments, aussi pour un réglage Traitement ; aucun coché d'office.
- Réglages « nombre ou pourcentage » (`coFloatOrPercent(s)`) : exclus du catalogue.
- Rien n'est écrit dans le preset Imprimante ; « Setting Overrides » (page Filament) exclue du catalogue.
- Une règle perso invalide au chargement est ignorée et journalisée, jamais une exception.

## Review Focus

1. Calque ancien (sans section `custom`) ou section `custom` corrompue : le plugin charge comme avant ; une entrée
   invalide est ignorée seule (test : Tâche 4, `test_custom_invalid_entry_ignored_alone`).
2. Règle perso sur un réglage absent du preset courant (clé inconnue de cette version d'Orca) : aucune exception,
   aucun constat (test : Tâche 2, `test_custom_rule_missing_key_silent`).
3. Plateau sans objet : le filament qui compte est celui de la paroi extérieure du Traitement, sinon le slot 1 ;
   jamais « aucun » (test : Tâche 3, `test_counting_slots_without_objects`).
4. Pièce peinte en multicolore (l'API ne dit pas quels slots sont peints) : tous les slots comptent, comme
   aujourd'hui (test : Tâche 3, `test_painted_object_counts_all_slots`).
5. Suppression d'une règle perso ajustée par profil : les ajustements `profiles/*/rules/custom:<clé>` partent avec
   elle, sinon un réajout hériterait de vieilles bornes (test : Tâche 5, `test_custom_delete_removes_adjustments`).

---

### Task 1 : Catalogue des réglages extrait d'Orca

**Files :**
- Modify : `scripts/extract_orca_labels.py`
- Create : `src/orca_preflight/catalog.py`
- Generate : `src/orca_preflight/rules/data/catalog.json`, `src/orca_preflight/languages/orca/<code>.json` (23)
- Test : `tests/test_extract_catalog.py`, `tests/test_catalog.py`

**Interfaces :**
- Produces (script) : `tab_layout(tab_cpp: str) -> list[tuple[str, str, str, str]]` →
  `(cible "process"|"filament", page msgid, groupe msgid, clé)` dans l'ordre d'Orca ;
  `option_defs(cpp: str, keys: set[str]) -> dict[str, OptionDef]`, `OptionDef` gagne `type: str` (`int`, `float`,
  `percent`, `bool`, `enum`, ou `""` = exclu), `min: float | None`, `max: float | None`.
- Produces (paquet) : `catalog.json` = `{"source": "OrcaSlicer v2.5.3", "settings": {clé: {"target", "page",
  "group", "type", "values": [str], "min", "max"}}}` (page et groupe = msgid anglais d'Orca) ; chaque
  `languages/orca/<code>.json` garde son format et gagne `"pages": {msgid: texte}` et `"groups": {msgid: texte}`,
  sa section `settings` couvrant toutes les clés du catalogue en plus des clés actuelles.
- Produces (module) : `catalog.entry(key: str) -> CatalogEntry | None` ;
  `catalog.entries() -> list[CatalogEntry]` (ordre d'Orca) ; `catalog.page_label(page: str, lang: str) -> str` ;
  `catalog.group_label(group: str, lang: str) -> str` ;
  `@dataclass(frozen=True) CatalogEntry(key: str, target: Target, page: str, group: str, type: str,
  values: tuple[str, ...], min: float | None, max: float | None)`.

- [ ] **Step 1 : Cloner Orca v2.5.3 (sparse)** dans le scratchpad :
  `git clone --depth 1 --branch v2.5.3 --filter=blob:none --sparse https://github.com/OrcaSlicer/OrcaSlicer.git`
  puis `git sparse-checkout set --no-cone /src/slic3r/GUI/Tab.cpp /src/libslic3r/PrintConfig.cpp /localization/i18n`.

- [ ] **Step 2 : Tests d'extraction qui échouent** (`tests/test_extract_catalog.py`, script importé par
  `importlib.util.spec_from_file_location`), sur des extraits C++ écrits dans le test :
  - `test_tab_layout_pages_groups_keys` : un extrait `void TabPrint::build()` avec
    `add_options_page(L("Quality"), …)`, `page->new_optgroup(L("Layer height"), …)`,
    `append_single_option_line("layer_height", "…")` et `line.append_option(optgroup->get_option("bridge_speed", 0))`
    donne `[("process","Quality","Layer height","layer_height"), ("process","Quality","Layer height","bridge_speed")]` ;
    le même dans `void TabFilament::build()` donne la cible `"filament"`.
  - `test_tab_layout_skips_other_builders` : des clés sous `TabPrintModel::build`, `TabPrintPlate::build`, la page
    `Setting Overrides` et les lignes commentées (`//`) ne sortent pas.
  - `test_option_types` : `coFloat`/`coFloats` → `float`, `coInt`/`coInts` → `int`, `coPercent(s)` → `percent`,
    `coBool(s)` → `bool`, `coEnum(s)` → `enum`, `coFloatOrPercent(s)`, `coString(s)`, `coPoints` → `""` ;
    `def->min = 0;` et `def->max = 100;` lus en flottants.

- [ ] **Step 3 : Lancer** `… pytest -q tests/test_extract_catalog.py` → FAIL (fonctions absentes).

- [ ] **Step 4 : Implémenter `tab_layout` et étendre `option_defs`/`main`.** `tab_layout` découpe `Tab.cpp` en
  corps de fonctions `void TabPrint::build()` et `void TabFilament::build()` (jusqu'à la `void Tab…` suivante),
  ignore les lignes commentées, suit le dernier `add_options_page(L("…"))` et `new_optgroup(L("…"))`, et relève les
  clés de `append_single_option_line("…")` et `get_option("…")` ; ignore les pages `Advanced`, `Dependencies`,
  `Notes` (G-code et conditions) et les clés d'affectation de filament
  (`snapshot.FEATURE_SLOT_KEYS`, `extruder`) ; une clé vue deux fois garde sa première place. `main` : clés = toutes celles de
  `tab_layout` dont le type n'est pas `""` et dont le libellé anglais existe, plus `used_keys()` (inchangé) ;
  écrit `catalog.json` puis, par langue, `settings` (toutes ces clés), `pages`, `groups`.

- [ ] **Step 5 : Lancer** les tests d'extraction → PASS ; puis générer :
  `uv run --python 3.12 python scripts/extract_orca_labels.py <clone>` ; vérifier que
  `git diff --stat src/orca_preflight/languages/orca` ne change aucun libellé existant (seulement des ajouts).

- [ ] **Step 6 : Tests du catalogue livré qui échouent** (`tests/test_catalog.py`) :
  - `test_known_entries` : `layer_height` → cible `process`, page `Quality`, groupe `Layer height`, type `float` ;
    `fan_max_speed` → `filament`, page `Cooling` ; `seam_position` → type `enum` avec `"aligned"` dans `values` ;
    `sparse_infill_density` → type `percent`.
  - `test_excluded` : `entry("line_width")` (nombre ou %), `entry("filename_format")` (texte),
    `entry("filament_start_gcode")`, `entry("support_interface_filament")` sont `None`.
  - `test_labels_everywhere` : pour toute entrée, `labels.label(e.key, "en") != e.key` et
    `catalog.page_label(e.page, "fr")` est non vide ; `page_label("Cooling", "fr") == "Refroidissement"`.

- [ ] **Step 7 : Implémenter `catalog.py`** (lecture paresseuse de `rules/data/catalog.json` via
  `importlib.resources`, libellés de page/groupe lus dans `languages.orca(code)` avec repli anglais puis msgid) ;
  lancer toute la suite → PASS.

- [ ] **Step 8 : Commit** `feat(catalogue): réglages Traitement et Filament extraits d'Orca 2.5.3`.

---

### Task 2 : Pourcentages, « valeur attendue » et listes côté Filament

**Files :**
- Modify : `src/orca_preflight/values.py`, `src/orca_preflight/rules/loader.py` (dataclass `Rule`,
  `_rule_from_raw`, `_clean_bounds`), `src/orca_preflight/checks/common.py`, `src/orca_preflight/checks/settings.py`,
  `src/orca_preflight/types.py` (`Finding`), `src/orca_preflight/rules/schema.json`
- Test : `tests/test_values.py`, `tests/test_settings_checks.py`

**Interfaces :**
- Produces : `values.to_percent(v: str) -> float | None` (« 15% » → 15.0 ; sans `%` ou illisible → None) ;
  `Rule` gagne `percent: bool = False` et `custom: bool = False` ; nouveau kind `"enum_expect"` (bornes
  `{"expect": str}` par niveau) ; `Finding` gagne `custom: bool = False`, rempli par `make_finding` depuis
  `rule.custom` ; `rule_text(rule, lang)` renvoie pour une règle `custom` `{"title": labels.label(key, lang),
  "reason": i18n.t(lang, "custom_reason_" + kind)}` (`kind` ∈ `range`, `enum_expect`, `enum_avoid`).
- Consumes : rien des autres tâches.

- [ ] **Step 1 : Tests qui échouent.**
  - `tests/test_values.py::test_to_percent` : `to_percent("15%") == 15.0`, `to_percent("15") is None`,
    `to_percent("nil") is None`, `to_percent("20%,nil") == 20.0`.
  - `tests/test_settings_checks.py` (règles construites dans le test via `load_ruleset` sur un `data_dir`
    temporaire qui étend la règle de base, ou en ajoutant directement un `Rule` au profil `pla` du `RuleSet`) :
    - `test_percent_rule_proposes_percent` : règle `range`, `percent=True`, `sparse_infill_density` max 20 ;
      process `"30%"` → `changes[0].proposed == "20%"`, correction `"20%"`.
    - `test_enum_expect_process` : `enum_expect` `{"expect": "aligned"}` sur `seam_position` ; `"nearest"` →
      proposé `"aligned"` ; `"aligned"` → aucun constat.
    - `test_enum_expect_filament` et `test_enum_avoid_filament` : cible filament sur une clé de liste
      sur la clé oui/non `enable_pressure_advance` (`"0"` attendu `"1"` ;
      puis `"0"` à éviter, proposé `"1"`) → constat avec `slot` et correction filament `"1"`.
    - `test_custom_finding_flag_and_text` : règle `custom=True` → `f.custom` vrai, `f.title` = libellé Orca du
      réglage en français, `f.reason` = texte `custom_reason_range` français.
    - `test_custom_rule_missing_key_silent` : règle perso sur une clé absente du snapshot → aucun constat.

- [ ] **Step 2 : Lancer** → FAIL.

- [ ] **Step 3 : Implémenter.** `_rule_from_raw` lit `percent` et `custom` ; `_clean_bounds` accepte `expect`
  (chaîne) et, pour l'appelant qui le demande (`allow_negative: bool = False`), des bornes négatives (utilisé en
  Tâche 4 pour les règles perso). Dans `settings.py`, lire la valeur courante par `values.to_percent` si
  `rule.percent` sinon `values.to_float`, et formater la proposition avec `%` si `rule.percent` ; `enum_expect`
  traité à côté de `_enum_avoid` (processus et filament) ; `_filament_rules` traite aussi `enum_avoid` /
  `enum_expect`. Ajouter `custom_reason_range`, `custom_reason_enum_expect`, `custom_reason_enum_avoid` dans
  `languages/en.json` et `fr.json` (les 15 autres langues en Tâche 6). Étendre `schema.json` (kind `enum_expect`,
  bornes `expect`, champs `percent`, `custom`).

- [ ] **Step 4 : Lancer** toute la suite → PASS (dont `test_percent_value_skips_rule`, inchangé : une règle sans
  `percent` ignore toujours un « 50% »).

- [ ] **Step 5 : Commit** `feat(regles): pourcentages, valeur attendue, listes côté filament`.

---

### Task 3 : Filaments qui comptent pour un réglage Traitement

**Files :**
- Modify : `src/orca_preflight/types.py` (`ObjectInfo`, `Snapshot`), `src/orca_preflight/snapshot.py`,
  `src/orca_preflight/checks/settings.py` (`_process_rules`), `tests/factories.py`
- Test : `tests/test_snapshot.py`, `tests/test_settings_checks.py`

**Interfaces :**
- Produces : `ObjectInfo.wall_slots: set[int]`, `ObjectInfo.support_slots: set[int]` (défaut vides) ;
  `Snapshot.wall_slots: set[int]`, `Snapshot.support_slots: set[int]` (union sur les objets) ;
  `checks.settings.counting_slots(snap: Snapshot, key: str) -> set[int]` : pour une clé dont l'entrée de catalogue
  a la page `Support` et la cible `process`, `snap.support_slots or snap.wall_slots`, sinon `snap.wall_slots` ;
  vide (snapshot de test sans ces champs) → tous les slots de `snap.filaments`.
- Consumes : `catalog.entry(key)` (Tâche 1).

- [ ] **Step 1 : Tests qui échouent.**
  - `tests/test_snapshot.py` (faux orca) :
    - `test_wall_slot_is_outer_wall_filament_or_part_extruder` : volume en slot 1, `outer_wall_filament_id`
      = 0 → `wall_slots == {1}` ; objet avec `outer_wall_filament_id` = 2 → `{2}`.
    - `test_support_interface_slot` : process `support_interface_filament` = 3 → `support_slots == {3}`,
      `wall_slots` inchangé.
    - `test_painted_object_counts_all_slots` : volume peint, 3 slots → `wall_slots == {1, 2, 3}`.
    - `test_counting_slots_without_objects` : aucun objet → `wall_slots == {1}`, ou `{2}` si le process a
      `outer_wall_filament_id` = 2.
  - `tests/test_settings_checks.py` :
    - `test_support_interface_filament_ignored` : PLA slot 1 en paroi, TPU slot 2 seulement en interface de
      support, `outer_wall_speed` 60 → aucun constat TPU (aujourd'hui proposerait 25).
    - `test_two_wall_filaments_strictest` : `wall_slots={1,3}` PLA + TPU → proposé 25 avec note « limité par »
      (reprend `test_most_restrictive_across_slots_cites_tpu`).
    - `test_support_page_rule_follows_support_filament` : règle sur une clé de la page Support (ex.
      `support_top_z_distance`, max 0.1) active seulement pour PETG ; PLA en paroi, PETG en interface → la règle s'applique.
    - `test_incompatible_expectations_info_only` : deux filaments qui comptent, `enum_expect` différents →
      un constat `INFO` sans correction, note `filament_conflict`.

- [ ] **Step 2 : Lancer** → FAIL.

- [ ] **Step 3 : Implémenter.** Dans `_object_info`, slot de paroi d'une pièce = premier `outer_wall_filament_id`
  > 0 trouvé dans le volume, l'objet puis le process, sinon `vol.extruder_id()` > 0, sinon l'extrudeur de l'objet,
  sinon 1 ; pièce peinte → tous les slots ; slots de support = `support_filament` et `support_interface_filament`
  > 0 (volume, objet, process). `take_snapshot` lit ces clés du process **avant** de les retirer et remplit les
  champs du `Snapshot` (sans objet : `outer_wall_filament_id` du process ou 1). `_process_rules` ne garde que les
  `(slot, profil)` de `counting_slots(snap, key)` pour chaque règle. `factories.snap` laisse ces champs vides
  (donc « tous les filaments »), sauf paramètres `wall_slots=`/`support_slots=` ajoutés.

- [ ] **Step 4 : Lancer** toute la suite → PASS.

- [ ] **Step 5 : Commit** `feat(analyse): seuls les filaments de la pièce comptent pour le Traitement`.

---

### Task 4 : Règles perso dans le calque et le chargeur

**Files :**
- Modify : `src/orca_preflight/rules/loader.py`, `src/orca_preflight/types.py` si besoin
- Test : `tests/test_rules_loader.py`

**Interfaces :**
- Calque : `overlay["custom"][clé] = {"kind": "range"|"enum_expect"|"enum_avoid", "groups": [profile_id…],
  "levels": {lv: bornes} (les trois niveaux), "severity": str, "reactivated": bool, "acknowledged": bool}` ;
  cible, `percent` et `decimals` (int → 0, float/percent → 2) viennent du catalogue, pas du calque.
- Produces : `CUSTOM_PREFIX = "custom:"` ; `RuleSet.standby: list[str]` (clés perso en veille, ordre trié) et
  `RuleSet.unacknowledged: list[str]` (sous-ensemble non vu) ; `validate_custom(key: str, entry: JSONObject,
  ruleset: RuleSet) -> dict[str, str]` (codes d'erreur par cellule `custom/<clé>/<champ>`), appelée par
  `validate_overlay` pour chaque entrée de `custom`.
- Consumes : `catalog.entry` (Tâche 1) ; `Rule.custom`, `Rule.percent`, `enum_expect`, `_clean_bounds(…,
  allow_negative=True)` (Tâche 2).

- [ ] **Step 1 : Tests qui échouent** (`tests/test_rules_loader.py`) :
  - `test_custom_injected_only_in_checked_groups` : `custom` sur `sparse_infill_speed`, groups `["pla"]` →
    `custom:sparse_infill_speed` dans `profiles["pla"].rules` (`custom` vrai, `own_rule_ids` le contient), absent de
    `default`, `petg` **et** `pla-silk`.
  - `test_custom_in_default_only_for_unmatched` : groups `["default"]` → présent dans `default` seul.
  - `test_custom_adjusted_per_profile` : `profiles.pla.rules["custom:sparse_infill_speed"].levels.uhq.max = 150`
    dans le calque → la règle du profil pla vaut 150 en UHQ, l'entrée `custom` reste la base des autres niveaux.
  - `test_custom_standby_when_builtin_key` : `custom` sur `outer_wall_speed` (clé d'une règle livrée) →
    `standby == ["outer_wall_speed"]`, règle perso injectée mais `enabled` faux ; `unacknowledged` la contient ;
    avec `"acknowledged": true` → plus dans `unacknowledged`.
  - `test_custom_reactivated_wins` : même cas avec `"reactivated": true` → règle perso active, règle livrée de même
    clé `enabled` faux dans les groupes cochés seulement ; plus en `standby`.
  - `test_custom_invalid_entry_ignored_alone` : une entrée sans `groups` et une entrée valide → la valide chargée,
    l'autre journalisée ; `custom` qui n'est pas un objet → chargement normal.
  - `test_validate_custom` : codes `no_group` (groups vide), `unknown_group`, `unknown_setting` (clé hors
    catalogue), `already_checked` (clé d'une règle livrée, à l'ajout seulement : voir Tâche 5), `kind_mismatch`
    (`range` sur un `enum`), `value_unknown` (`expect` hors `values` du catalogue), `bound_required` (range sans
    min ni max), `min_gt_max`, `out_of_orca_range` (borne hors `min`/`max` du catalogue).

- [ ] **Step 2 : Lancer** → FAIL.

- [ ] **Step 3 : Implémenter.** Dans `load_ruleset`, après `_resolved_raw_rules` d'un profil et **avant** la fusion
  du calque `profiles`, ajouter les règles perso dont `groups` contient ce profil (injection par profil : pas
  d'héritage, donc rien à désactiver chez les enfants). Mise en veille : clé perso égale à la `key` d'une règle
  livrée d'un profil quelconque → `enabled` faux sauf `reactivated` ; si `reactivated`, désactiver la règle livrée
  de même clé dans les profils cochés. `_sanitize_overlay`/`_validate_rule_overlay` : `allow_negative` et `expect`
  pour les ids `custom:`. Ajouter les codes de validation en `en`/`fr` (section `validation`).

- [ ] **Step 4 : Lancer** toute la suite → PASS.

- [ ] **Step 5 : Commit** `feat(regles): règles perso dans le calque utilisateur, mise en veille`.

---

### Task 5 : Protocole du contrôleur

**Files :**
- Modify : `src/orca_preflight/controller.py`, `src/orca_preflight/prefs.py` si besoin
- Test : `tests/test_controller.py`

**Interfaces (messages page ⇄ Python) :**
- `{"cmd": "catalog_get"}` → `{"cmd": "catalog", "pages": [{"target", "page", "label", "settings": [{"key",
  "label", "group", "type", "unit", "values": [{"value", "label"}], "min", "max"}]}], "groups": [{"id", "label",
  "children": [id…]}]}` : pages Traitement puis Filament dans l'ordre d'Orca ; exclus les clés d'une règle livrée
  ou perso existante ; `groups` = profils filament (sans `model`), `children` = profils qui l'étendent
  directement (la page coche PLA Silk avec PLA).
- `{"cmd": "custom_add", "key", "kind", "groups", "bounds": {...}, "severity"}` → enregistre (mêmes bornes aux
  trois niveaux) puis `rules` du premier groupe coché ; erreurs → `{"cmd": "custom_error", "errors": {champ:
  message traduit}}` (inclut `already_checked`).
- `{"cmd": "custom_delete", "key"}`, `{"cmd": "custom_reactivate", "key"}`, `{"cmd": "custom_ack", "key"}` →
  calque mis à jour, `rules` du profil affiché renvoyé.
- Lignes de `rules` : champs `custom: bool`, `standby: bool` en plus ; constats : champ `custom: bool`.
- `state`, `rules` et `analysis` portent `"standby": [{"key", "label"}]` (règles en veille non vues).

- [ ] **Step 1 : Tests qui échouent :**
  - `test_catalog_excludes_checked_keys` : `outer_wall_speed` absent, `sparse_infill_speed` présent dans la page
    `Speed` avec libellé français ; `groups` contient `pla` avec `children == ["pla-silk"]`.
  - `test_custom_add_then_analysis_flags_custom` : ajout `sparse_infill_speed` max 100 pour `["pla"]`, process à
    270 → constat `custom` vrai, proposé `"100"`.
  - `test_custom_add_requires_group` : `groups: []` → `custom_error` avec message français, rien enregistré.
  - `test_custom_add_refuses_checked_key` : `outer_wall_speed` → `custom_error` `already_checked`.
  - `test_custom_delete_removes_adjustments` : ajout, ajustement pla en UHQ via `rules_save`, suppression →
    plus de `custom` ni de `profiles.pla.rules["custom:…"]` dans `prefs.overlay()`.
  - `test_standby_reported_until_ack` : calque avec une règle perso sur `outer_wall_speed` → `state.standby` la
    liste ; après `custom_ack` → liste vide ; `custom_reactivate` → la règle perso devient active.

- [ ] **Step 2 : Lancer** → FAIL.

- [ ] **Step 3 : Implémenter** les commandes dans `handle` (même style `_cmd_*` que l'existant), en écrivant le
  calque par `self._store` ; la suppression retire `custom[clé]` et `profiles/*/rules/custom:<clé>` puis `_prune`.

- [ ] **Step 4 : Lancer** toute la suite → PASS.

- [ ] **Step 5 : Commit** `feat(controleur): catalogue et commandes des règles perso`.

---

### Task 6 : Interface et traductions

**Files :**
- Modify : `src/orca_preflight/ui/page.html`, `page.js`, `page.css`, `src/orca_preflight/languages/*.json` (17)
- Test : `tests/test_page.py`, `tests/test_languages.py` (existants, doivent passer)

**Interfaces :** consomme les messages de la Tâche 5.

L'interface suit le croquis de la spec (section « Interface ») :
- bouton **+ Ajouter un réglage** dans la barre de l'onglet Règles ; formulaire : menu Onglet (pages Traitement puis
  Filament, préfixées de la cible), menu Réglage (rempli selon l'onglet, libellé du groupe en `optgroup`), cases
  des groupes (aucune cochée ; cocher un parent coche ses `children`), champs selon le type (min/max avec unité, ou
  Attendue/À éviter + valeur + valeur proposée), Gravité (défaut Conseillé), Annuler / Ajouter ; erreurs de
  `custom_error` sous le champ concerné ;
- badge **Perso** sur les lignes de règles et les constats `custom` ; bouton **Supprimer** (avec
  `window.confirm`) au lieu de ↺ pour une règle perso ; ligne en veille : état « En veille », boutons Réactiver /
  Supprimer / J'ai vu ;
- bandeau d'alerte en tête des deux onglets tant que `standby` n'est pas vide (style `banner` existant, couleur
  `--sev-advised`), texte avec le nombre et les libellés, lien qui ouvre l'onglet Règles sur la règle.
- cellules de niveau d'une règle perso de liste : un `select` des valeurs (`—` = inactive à ce niveau).

- [ ] **Step 1 : Ajouter les textes** (`custom_*`, `btn_add_setting`, `btn_delete`, `btn_reactivate`,
  `btn_ack`, `badge_custom`, `standby_banner`, `standby_state`, `delete_confirm`, `expected`, `avoid`,
  `propose_instead`, codes `validation`) dans les 17 langues ; lancer `tests/test_languages.py` → PASS.
- [ ] **Step 2 : Implémenter la page** ; lancer `tests/test_page.py` → PASS.
- [ ] **Step 3 : Aperçu hors Orca** : `uv run --python 3.12 --with-requirements requirements-dev.txt python
  scripts/page_preview.py /tmp/p.html rules` et ouvrir le fichier ; formulaire, badge et bandeau visibles.
- [ ] **Step 4 : Commit** `feat(page): ajout, suppression et mise en veille des règles perso`.

---

### Task 7 : Auto-test dans Orca, documentation, version

**Files :**
- Modify : `src/orca_preflight/selftest/scenario.py`, `src/orca_preflight/selftest/runner.py`,
  `README.md`, `README.fr.md`, `docs/orcacloud/description.md`, `pyproject.toml`
- Create : `tests/orca_selftest/scenarios/9_regles_perso.json`
- Test : `tests/test_selftest_scenario.py`, `tests/test_selftest_runner.py`

**Interfaces :** `Scenario.overlay: JSONObject | None` (clé `"overlay"` du scénario), écrit par le runner via
`ctl.prefs.save_overlay` puis `ctl.ruleset = load_ruleset(...)` juste après `make_controller` (dossier de données
jetable : pas de restauration).

- [ ] **Step 1 : Tests qui échouent** : `test_scenario_overlay_parsed` (objet gardé tel quel, non-objet →
  `ScenarioError`) ; `test_runner_applies_overlay` (le contrôleur du runner voit la règle perso).
- [ ] **Step 2 : Lancer** → FAIL ; **Step 3 : implémenter** ; **Step 4 : lancer** toute la suite → PASS.
- [ ] **Step 5 : Scénario** `9_regles_perso.json` (presets P2S des scénarios 7) : règle perso PLA
  `sparse_infill_speed` max 100 ; cas : 270 → présent `custom:sparse_infill_speed` 270 → 100, appliqué et écrit ;
  règle perso PETG seulement → absent avec PLA ; règle perso sur `outer_wall_speed` → absente (en veille).
  Manuels : formulaire (menus, cases, PLA coche Silk), badge Perso, bandeau de mise en veille, suppression.
- [ ] **Step 6 : Lancer** `echo n | bash scripts/dev_install.sh` puis
  `uv run --python 3.12 python scripts/orca_selftest.py` (Orca fermé) → tous les scénarios OK ou À VÉRIFIER
  expliqués.
- [ ] **Step 7 : Documentation** : section « Règles perso » dans les deux README et la description OrcaCloud
  (ajout, filaments à cocher, badge, mise en veille, règle Traitement suivant le filament de la pièce) ; version
  `0.2.0` dans `pyproject.toml` et les README.
- [ ] **Step 8 : Commit** `feat(selftest): scénario des règles perso ; docs et version 0.2.0`.
