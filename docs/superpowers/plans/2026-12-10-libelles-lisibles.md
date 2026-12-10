# Propositions lisibles — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** afficher chaque correction sous la forme « Libellé Orca : actuel → proposé unité », avec la clé technique au survol.

**Architecture:** une table `labels.py` (clé → libellé FR/EN, unité, libellés de valeurs) ; `Finding` porte une liste structurée `changes` ; le contrôleur la transforme en lignes de texte ; la page affiche une ligne par changement avec `title` = clé.

**Tech Stack:** Python 3.12 (plugin), JS ES5 sans dépendance (page), pytest.

**Spec:** `docs/superpowers/specs/2026-12-10-libelles-lisibles-design.md`

Tests : `uv run --python 3.12 --with-requirements requirements-dev.txt pytest -q`

## Global Constraints

- Libellés repris de l'UI d'Orca 2.5.3 (`PrintConfig.cpp` + `localization/i18n/fr/OrcaSlicer_fr.po`, tag v2.5.3) ; quand le libellé Orca seul est ambigu, on ajoute la section Orca entre parenthèses.
- Clé ou valeur absente de la table → affichée brute (jamais d'exception).
- Séparateur : `" : "` en FR, `": "` en EN. Flèche : `" → "`. Unité seulement après la valeur proposée, si elle est numérique.
- Aucun texte d'interface codé en dur dans `page.js` (`tests/test_page.py::test_no_hard_coded_ui_text_in_js`).

## Review Focus

- Valeur actuelle inconnue (`current=None`) → `"Libellé : → proposé"` (Task 1).
- Pas de proposition (limite machine, conflit filament) → `"Libellé : actuel → —"` (Task 1).
- Langue `en` → libellés anglais d'Orca (Task 1).
- Objet qui surcharge la clé (règle modèle) → l'actuel est la valeur de l'objet, pas celle du Traitement (Task 2).
- Échec d'application → libellé lisible, clé au survol (Task 3).

---

### Task 1: table des libellés et formatage

**Files:**
- Create: `src/orca_preflight/labels.py`
- Test: `tests/test_labels.py`

**Interfaces:**
- Produces: `label(key: str, lang: str) -> str` ; `value_text(key: str, value: str | None, lang: str) -> str | None` ; `change_text(key: str, current: str | None, proposed: str | None, lang: str) -> str`.

Table (`LABELS: dict[str, dict]`, entrées `{"fr", "en", "unit"?, "values"?: {valeur: (fr, en)}}`) :

| clé | fr | en | unité |
|---|---|---|---|
| enable_support | Activer les supports | Enable support | — ; valeurs `0`/`1` → Non/Oui, No/Yes |
| support_type | Type de support | Support type | — |
| brim_type | Type de bordure | Brim type | — |
| brim_width | Largeur de la bordure | Brim width | mm |
| ironing_type | Type de lissage | Ironing type | — |
| fan_max_speed | Vitesse du ventilateur (seuil maximal) | Fan speed (max fan speed threshold) | % |
| layer_height | Hauteur de couche | Layer height | mm |
| outer_wall_speed | Paroi extérieure (vitesse) | Outer wall (speed) | mm/s |
| inner_wall_speed | Paroi intérieure (vitesse) | Inner wall (speed) | mm/s |
| outer_wall_acceleration | Paroi extérieure (accélération) | Outer wall (acceleration) | mm/s² |

Valeurs (fr / en) :
- support_type : `normal(auto)` Normal (auto) / Normal (auto) ; `tree(auto)` Arbre (auto) / Tree (auto) ; `normal(manual)` Normal (manuel) / Normal (manual) ; `tree(manual)` Arbre (manuel) / Tree (manual).
- brim_type : `auto_brim` Auto / Auto ; `brim_ears` Sur les angles uniquement / Mouse ear ; `painted` Peint / Painted ; `outer_only` Bordure extérieure uniquement / Outer brim only ; `inner_only` Bordure intérieure uniquement / Inner brim only ; `outer_and_inner` Bordure extérieure et intérieure / Outer and inner brim ; `no_brim` Sans bord / No-brim ; `leading_edge_only` Bord d'attaque uniquement / Leading edge only.
- ironing_type : `no ironing` Pas de lissage / No ironing ; `top` Surfaces supérieures / All top surfaces ; `topmost` Surface la plus élevée / Topmost surface only ; `solid` Toutes les couches pleines / All solid layers.

- [ ] **Step 1: tests**

```python
from orca_preflight import labels
from orca_preflight.rules.loader import load_ruleset

def test_change_text_enum_fr():
    assert labels.change_text("brim_type", "auto_brim", "outer_only", "fr") == \
        "Type de bordure : Auto → Bordure extérieure uniquement"

def test_change_text_number_unit_en():
    assert labels.change_text("outer_wall_speed", "200", "60", "en") == "Outer wall (speed): 200 → 60 mm/s"

def test_change_text_no_current_and_no_proposal():
    assert labels.change_text("enable_support", None, "1", "fr") == "Activer les supports : → Oui"
    assert labels.change_text("layer_height", "0.28", None, "fr") == "Hauteur de couche : 0.28 → —"

def test_unknown_key_and_value_stay_raw():
    assert labels.change_text("foo_bar", "x", "y", "fr") == "foo_bar : x → y"
    assert labels.value_text("brim_type", "nouveau", "fr") == "nouveau"

def test_every_rule_key_and_value_has_labels():
    rs = load_ruleset()
    # parcourir toutes les règles (profils filament + model_rules) : chaque `key`, chaque clé de `correction`,
    # chaque valeur de `correction`, `propose` et `avoid` doit avoir un libellé fr ET en dans labels.LABELS
    # (les valeurs numériques sont exemptées).
```

Compléter le dernier test en lisant la structure de `RuleSet` (`rules/loader.py`).

- [ ] **Step 2:** lancer `pytest tests/test_labels.py -q` → échec (module absent).
- [ ] **Step 3:** écrire `labels.py`. L'unité n'est ajoutée que si `proposed` (ou `current` quand `proposed` vaut None) se lit comme un nombre (`values.to_float`).
- [ ] **Step 4:** relancer → PASS.
- [ ] **Step 5:** commit `feat(libellés): table des réglages Orca et formatage des changements`.

### Task 2: changements structurés dans les constats

**Files:**
- Modify: `src/orca_preflight/types.py` (ajouter `Change`, champ `Finding.changes`)
- Modify: `src/orca_preflight/checks/common.py:53-69` (`make_finding`)
- Modify: `src/orca_preflight/checks/model_rules.py:46-100` (`_finding` reçoit `snap.process`)
- Test: `tests/test_model_rules.py`, `tests/test_settings_checks.py`

**Interfaces:**
- Produces: `@dataclass(frozen=True) class Change: key: str; current: str | None; proposed: str | None` ; `Finding.changes: list[Change] = field(default_factory=list)` (placé après `slot`). `key/current/proposed` restent (utilisés par `engine.py` et les tests).

- [ ] **Step 1: tests**

```python
# test_settings_checks.py
def test_setting_finding_has_one_change():
    f = one(run(snap(process={"outer_wall_speed": "200"}), Level.UHQ), "outer_wall_speed")
    assert f.changes == [Change("outer_wall_speed", "200", "60")]

# test_model_rules.py
def test_model_finding_changes_use_process_values():
    fs = run(snap(process={"enable_support": "0", "support_type": "normal(auto)"},
                  objects=[obj("Champignon", tris(mushroom()))]))
    f = [x for x in fs if x.rule_id == "overhang_without_support"][0]
    assert f.changes == [Change("enable_support", "0", "1"), Change("support_type", "normal(auto)", "tree(auto)")]

def test_model_finding_change_current_from_object_override():
    # objet avec overrides={"brim_type": "no_brim"} déclenchant une règle brim → Change("brim_type", "no_brim", "outer_only")
```

Reprendre les données de `test_outer_wall_speed…` existant pour le premier test (même snap que celui qui attend `proposed == "60"`), et pour le dernier, la factory/maille d'un test brim existant de `test_model_rules.py`.

- [ ] **Step 2:** lancer → échec.
- [ ] **Step 3:** `make_finding` remplit `changes=[Change(key, values.first(raw_current), proposed)]` ; `_finding` une `Change` par clé de `rule.correction`, actuel = `values.first(o.overrides[k])` si surchargé, sinon `values.first(process.get(k))` (None si absent). `model_unavailable` : `changes=[]`.
- [ ] **Step 4:** suite complète → PASS.
- [ ] **Step 5:** commit `feat(constats): changements structurés par clé`.

### Task 3: contrôleur et page

**Files:**
- Modify: `src/orca_preflight/controller.py:110-121` (`_finding`), `:150-151` (`failed`)
- Modify: `src/orca_preflight/ui/page.js:100-104`, `:148`
- Test: `tests/test_controller.py`

**Interfaces:**
- Consumes: `labels.change_text`, `labels.label`, `Finding.changes`.
- Produces (protocole page) : constat `"changes": [{"key": str, "text": str}]` (remplace `current`/`proposed`/`key` dans le message) ; `failed: [{"key", "label", "error"}]`.

- [ ] **Step 1: tests** — dans `test_analyze_posts_findings`, remplacer `f["proposed"] == "60"` par
  `f["changes"] == [{"key": "outer_wall_speed", "text": "Paroi extérieure (vitesse) : 200 → 60 mm/s"}]` (adapter l'actuel à la fixture) et retirer `current` de l'ensemble attendu ; ajouter un test `failed` portant `label` (provoquer un échec comme le fait déjà un test d'application, sinon monkeypatcher `apply`).
- [ ] **Step 2:** lancer → échec.
- [ ] **Step 3:** contrôleur : `changes=[{"key": c.key, "text": labels.change_text(c.key, c.current, c.proposed, self.lang)} for c in f.changes]`. Page : une `div.change` par entrée, `text` = `text`, `title` = `key` ; échecs : `f.label + " : " + f.error` avec `title` = `f.key`.
- [ ] **Step 4:** suite complète → PASS (dont `test_page.py`).
- [ ] **Step 5:** vérifier hors Orca : `scripts/page_preview.py` — les lignes sont lisibles, la clé apparaît au survol.
- [ ] **Step 6:** commit `feat(page): corrections affichées avec les libellés d'Orca`.
- [ ] **Step 7:** réinstaller (`echo n | bash scripts/dev_install.sh`) ; recette manuelle dans Orca par l'utilisateur.
