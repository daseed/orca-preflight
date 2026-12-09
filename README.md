# Orca Preflight

Plugin OrcaSlicer (≥ 2.5.3) : la check-list d'avant-vol de vos impressions.

Choisissez le niveau de qualité visé (Standard, HQ, UHQ). Preflight passe en revue les réglages
Traitement et Filament au regard du modèle et du filament, propose des corrections expliquées, et
applique d'un clic celles que vous cochez. Les modifications restent non sauvegardées (en orange dans
Orca) : vous gardez la main.

> Statut : 0.1.0, en recette.

## Ce qui est vérifié

- **Le modèle** : surplombs sans supports, petite surface de contact ou pièce élancée sans bordure,
  grand dessus plat sans lissage (UHQ).
- **Les plages par niveau** : hauteur de couche (en proportion de la buse), vitesses et accélération
  des parois, lissage, ventilation. Les plages dépendent du filament choisi dans Orca (PLA, PLA Silk,
  PETG, ABS/ASA, TPU, ou défaut), et sont limitées par les capacités de la machine.
- **Les écarts au preset d'origine** : une valeur très éloignée du preset système est signalée.

Rien n'est jamais écrit dans le preset Imprimante. Si plusieurs filaments demandent des corrections,
un seul preset filament est modifié par application : relancez l'analyse pour les suivants.

## Utilisation

- Onglet **Preflight** dans la barre du haut :
  - **Vérifier** : choisir le niveau, **Analyser**, cocher, **Appliquer la sélection**.
  - **Règles** : consulter et ajuster les plages de chaque profil de vérification, puis **Enregistrer**.
    Vos réglages sont stockés à part et survivent aux mises à jour du plugin. ↺ rétablit une règle.
- Ou **Accès rapide** (touche Espace) → « Preflight » : la même page dans une fenêtre.

Si vous changez de preset ou de modèle après une analyse, la page vous demande de la relancer avant
d'appliquer.

## Installation

Copier `orca_preflight-<version>-py3-none-any.whl` seul dans un dossier
`orca_plugins/orca-preflight/` du dossier de données d'OrcaSlicer, puis redémarrer Orca et accepter
la permission « threads ».

Sur macOS : `~/Library/Application Support/OrcaSlicer/orca_plugins/orca-preflight/`.

Dépendance : `numpy` (déjà fourni avec Orca). Sans numpy, seule l'analyse du modèle est désactivée.

## Développement

Prérequis : [uv](https://docs.astral.sh/uv/).

```bash
uv run --python 3.12 --with-requirements requirements-dev.txt pytest -q   # tests (faux module orca)
bash scripts/dev_install.sh                                               # build + installation (macOS)
uv run --python 3.12 --with-requirements requirements-dev.txt python scripts/page_preview.py /tmp/p.html rules
                                                                          # aperçu de la page hors Orca
```

Organisation :

| Chemin | Rôle |
|---|---|
| `src/orca_preflight/snapshot.py` | lecture des presets et du modèle via l'API Orca |
| `src/orca_preflight/checks/` | les trois couches de vérification (modèle, plages, écart au preset) |
| `src/orca_preflight/engine.py` | orchestration, déduplication, tri |
| `src/orca_preflight/apply.py` | application par transactions de presets |
| `src/orca_preflight/controller.py` | protocole de messages page ⇄ Python |
| `src/orca_preflight/ui/` | page HTML de l'onglet |
| `src/orca_preflight/rules/` | règles en JSON (schéma : `rules/schema.json`) |

## Contribuer aux règles

Les profils de vérification sont des fichiers JSON dans `src/orca_preflight/rules/data/filaments/` :

- `match` sélectionne le profil à partir du filament choisi dans Orca : `filament_type`, `vendor`,
  `name_contains` (le profil le plus spécifique gagne).
- `extends` hérite d'un autre profil ; seules les règles redéfinies sont écrites.
- Chaque règle donne, par niveau, une plage `min`/`max` (ou `avoid`/`propose` pour une énumération),
  une gravité et des textes `fr`/`en` expliquant le *pourquoi*.

Les tests (`tests/test_rules_data.py`) valident chaque fichier contre le schéma. Proposez vos valeurs,
avec leur justification, par une pull request.
