# Orca Preflight

Plugin OrcaSlicer (≥ 2.5.3) : la check-list d'avant-vol de vos impressions. Testé sur macOS ; écrit en Python pur,
il devrait aussi fonctionner sous Windows et Linux, mais n'y a pas encore été testé.

Choisissez le niveau de qualité visé (Standard, HQ, UHQ). Preflight passe en revue les réglages
Traitement et Filament au regard du modèle et du filament, propose des corrections expliquées, et
applique d'un clic celles que vous cochez. Les modifications restent non sauvegardées (en orange dans
Orca) : vous gardez la main.

> Statut : 0.2.0 · [English](README.md)

## Ce qui est vérifié

- **Le modèle** : surplombs sans supports, petite surface de contact ou pièce élancée sans bordure,
  grand dessus plat sans lissage (UHQ).
- **Les plages par niveau** : hauteur de couche (en proportion de la buse), vitesses et accélération
  des parois, lissage, ventilation, nombre de parois, couches pleines du dessus et du dessous (en
  tenant compte de l'épaisseur minimale de coque d'Orca), vitesse de la première couche, couture aléatoire
  (HQ, UHQ), température de buse et température du plateau en cours (PEI lisse ou texturé). Les plages dépendent du filament choisi dans Orca (PLA, PLA Silk,
  PETG, ABS/ASA, TPU, ou défaut), et sont limitées par les capacités de la machine. Pour un réglage Traitement,
  seuls comptent les filaments qui impriment la pièce (ses parois) : un filament de support ou d'interface est
  ignoré, sauf pour les réglages de l'onglet Support d'Orca, qui suivent le filament de support dédié.
- **Les écarts au preset d'origine** : une valeur très éloignée du preset système est signalée.
- **Vos règles perso** : tout réglage Traitement ou Filament que vous ajoutez vous-même (voir Utilisation).

Rien n'est jamais écrit dans le preset Imprimante. Si plusieurs filaments demandent des corrections,
un seul preset filament est modifié par application : relancez l'analyse pour les suivants.

## Utilisation

- Onglet **Preflight** dans la barre du haut :
  - **Vérifier** : choisir le niveau, **Analyser**, cocher, **Appliquer la sélection**.
  - **Règles** : consulter et ajuster les plages de chaque profil de vérification, puis **Enregistrer**.
    Vos réglages sont stockés à part et survivent aux mises à jour du plugin. ↺ rétablit une règle.
  - **+ Ajouter un réglage** (Règles) : choisir l'onglet d'Orca puis le réglage (parmi ceux pas encore
    vérifiés), cocher au moins un type de filament, puis un minimum et/ou un maximum (nombres) ou une valeur
    attendue / à éviter (listes, oui/non). Une règle perso porte le badge **Perso** : elle est la vôtre, non
    validée par des sources. **Supprimer** la retire de tous les types de filament.
  - Si une version ultérieure du plugin vérifie un réglage que vous aviez ajouté, la règle officielle prend le
    dessus et votre règle est mise en veille : un bandeau vous prévient dans les deux sous-onglets ;
    **Réactiver**, **Supprimer**, ou **J'ai vu** pour la laisser en veille.
- Ou **Accès rapide** (touche Espace) → « Preflight » : ouvre l'onglet.

Si vous changez de preset ou de modèle après une analyse, la page vous demande de la relancer avant
d'appliquer.

L'interface suit la langue d'Orca : 17 langues traduites ; les noms de réglages correspondent toujours
à votre Orca (23 langues), les autres textes passent en anglais.

## Installation

Copier `orca_preflight-<version>-py3-none-any.whl` seul dans un dossier
`orca_plugins/orca-preflight/` du dossier de données d'OrcaSlicer, puis redémarrer Orca et accepter
la permission « threads ».

Sur macOS : `~/Library/Application Support/OrcaSlicer/orca_plugins/orca-preflight/`.

Dépendance : `numpy` : le plugin la déclare, Orca l'installe donc au premier chargement. Sans numpy, seule l'analyse du modèle est désactivée.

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
| `src/orca_preflight/languages/` | textes, un fichier par langue ; `orca/` est généré depuis Orca |

### Auto-test dans Orca (macOS)

`uv run --python 3.12 python scripts/orca_selftest.py [scenario.json …]` joue les scénarios de
`tests/orca_selftest/scenarios/` dans le vrai OrcaSlicer 2.5.3, sur une copie jetable de votre dossier de données
Orca (vos presets et réglages ne sont jamais modifiés). Fermez OrcaSlicer avant. Chaque cas est **OK**, **ÉCHEC**
ou **À VÉRIFIER** (le test n'a pas pu conclure : regarder dans Orca), plus les vérifications manuelles. Le
rapport est en français si Orca est en français, en anglais sinon ; il est écrit dans `selftest-reports/<horodatage>/` (ignoré par git). Code de sortie : 0 tout OK, 1 un échec, 2 seulement des points à
vérifier, 3 Orca déjà ouvert. Le code de test (`src/orca_preflight/selftest/`) est exclu du wheel publié.

## Contribuer aux règles

Les profils de vérification sont des fichiers JSON dans `src/orca_preflight/rules/data/filaments/` :

- `match` sélectionne le profil à partir du filament choisi dans Orca : `filament_type`, `vendor`,
  `name_contains` (le profil le plus spécifique gagne).
- `extends` hérite d'un autre profil ; seules les règles redéfinies sont écrites.
- Chaque règle donne, par niveau, une plage `min`/`max` (ou `avoid`/`propose` pour une énumération),
  une gravité et des textes expliquant le *pourquoi*, écrits dans `languages/<code>.json` sous `rules.<profil>.<règle>`.

Les tests (`tests/test_rules_data.py`) valident chaque fichier contre le schéma. Proposez vos valeurs,
avec leur justification, par une pull request.

## Traduire Orca Preflight

Traduites : anglais, français, allemand, espagnol, italien, portugais (Brésil), néerlandais, polonais,
russe, ukrainien, tchèque, suédois, turc, japonais, chinois (simplifié et traditionnel), coréen.
En attente d'un traducteur : catalan, hongrois, vietnamien, basque, lituanien, thaï. Dans ces langues,
Preflight affiche ses textes en anglais, mais les noms de réglages sont déjà ceux de votre Orca.

Pour ajouter ou améliorer une langue :

1. Copiez `src/orca_preflight/languages/en.json` en `<code>.json`, avec le code d'Orca (`hu`, `pt_BR`…).
2. Traduisez chaque valeur ; gardez les `{variables}` telles quelles.
3. Reprenez les mots de votre Orca (bordure, lissage, paroi, supports…) : les noms de réglages de
   `languages/orca/<code>.json` viennent directement de la traduction d'Orca.
4. Réglez `meta.label_separator` (« : » espacé en français, « : » collé dans la plupart des langues).
5. Lancez les tests : ils vérifient qu'aucun texte ni aucune variable ne manque. Puis ouvrez une pull request.

`languages/orca/` est généré, ne le modifiez pas : `python scripts/extract_orca_labels.py <source d'Orca>`
(OrcaSlicer au tag correspondant) le reconstruit.

## Licence

Copyright © 2026 Pierre-emmanuel Legrain. Publié sous [GNU Affero General Public License v3.0](LICENSE).
Les noms de réglages et leurs traductions de `src/orca_preflight/languages/orca/` viennent d'OrcaSlicer (AGPL-3.0).
