# Propositions lisibles (libellés au lieu de clés brutes) — design court

## Intention
Un débutant doit comprendre la correction proposée et retrouver le réglage dans Orca, sans lire de clés internes (`brim_type=outer_only`, `top → no ironing`, `200 → 150` sans unité).

## Objectifs / non-objectifs
- Objectif : chaque ligne de changement affiche « Libellé Orca : actuel → proposé [unité] », en FR/EN selon la langue.
- Objectif : la clé technique reste accessible au survol (attribut `title`) pour les avancés.
- Objectif : les échecs d'application ([page.js:148](../../../src/orca_preflight/ui/page.js)) affichent aussi le libellé.
- Non-objectif : onglet Règles (déjà libellé).
- Anti-objectif : un libellé qui ne correspond pas à ce que l'utilisateur voit dans Orca.

## Approches
- **Table maison clé → libellé/unité, valeur → libellé (retenue)** : peu de clés (~10), simple, testable.
- API Orca pour les libellés : non exposée par l'API plugin 2.5.3 (notes API).
- Libellés dans chaque règle JSON : duplication (brim_* présent dans 3 règles).

## Design
- Module `labels.py` : table `{clé: {fr, en, unit?, values?: {valeur: {fr, en}}}}`. Textes repris de l'UI d'Orca 2.5.3 (vérifiés dans le source / traduction FR). Clé ou valeur inconnue → brute.
- Côté Python, `Finding` est enrichi d'une liste de changements `[{key, label, current, proposed}]` déjà formatés (unité incluse) ; le contrôleur les envoie à la page.
- Règles modèle : un changement par clé de `correction` ; actuel = valeur du preset/objet si connue.
- Page : une ligne par changement, `title` = clé technique.
- Test : toute clé et toute valeur d'énumération utilisée dans `rules/data` (correction, propose, avoid) a un libellé FR et EN.

## Laissé au développeur
Forme exacte de la table, format des nombres (décimales de la règle).
