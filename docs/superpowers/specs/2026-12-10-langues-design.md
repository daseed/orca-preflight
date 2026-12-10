# Plusieurs langues — design court

## Intention
Servir un maximum d'utilisateurs d'Orca : le plugin suit la langue d'Orca au-delà du français et de l'anglais. Les libellés des réglages doivent être ceux que l'utilisateur voit dans son Orca, sinon il ne retrouve pas le réglage.

## Objectifs / non-objectifs
- 17 langues traduites (textes du plugin) : fr, en, de, es, it, pt_BR, nl, pl, ru, uk, cs, sv, tr, ja, zh_CN, zh_TW, ko.
- Libellés des réglages pour les 23 langues d'Orca 2.5.3 (les 17 + ca, hu, vi, eu, lt, th), repris de ses traductions.
- Langues non traduites : textes du plugin en anglais, libellés des réglages dans la langue d'Orca. Traduction laissée à la communauté (section README).
- Messages de validation de l'onglet Règles traduits (aujourd'hui en français en dur dans `rules/loader.py`).
- Non-objectif : traduire les journaux (`_log`) ni les noms de presets d'Orca.
- Anti-objectif : un texte manquant qui casse la page ou affiche une clé brute ; un terme technique différent de celui d'Orca dans la même langue.

## Approches
- **Un JSON par langue dans `languages/` (retenue, dossier nommé par l'utilisateur)** : un contributeur copie `en.json` et traduit.
- Fichiers `.po` (format d'Orca) : outillé mais demande un analyseur dans le plugin, lourd pour ~150 textes.
- Textes dans les JSON de règles avec 17 langues par règle : fichiers illisibles.

## Design
- `src/orca_preflight/languages/<code>.json` (écrit à la main) : textes d'interface, noms de profils, textes des règles (libellé, titre, explication) et, pour les réglages, les libellés précisés (« Paroi extérieure (vitesse) », « Type de support »).
- `src/orca_preflight/languages/orca/<code>.json` (généré par `scripts/extract_orca_labels.py` depuis le source d'Orca v2.5.3) : libellé Orca de chaque réglage utilisé, de ses valeurs, et de la section servant de précision. Libellé par défaut d'une langue sans précision écrite à la main : « libellé Orca (section Orca) ».
- Les JSON de règles ne gardent plus de textes (seuils, gravité, détecteur…). Un texte de règle est cherché pour le profil puis le long de sa chaîne d'héritage (un profil comme PLA Silk peut avoir son propre titre).
- Langue : celle d'Orca (`de_DE`, `pt_BR`, `zh_CN`…) ; code exact, puis langue seule, puis `en`. Repli texte par texte : langue → `en` → clé.
- Séparateur libellé/valeur porté par la langue (« : » espacé en français).
- Terminologie : les traductions reprennent les mots du `.po` d'Orca de la langue (bordure, lissage, paroi, supports…).
- Tests : chaque langue traduite a exactement les clés de `en.json`, mêmes variables `{…}`, aucun texte vide ; chaque réglage utilisé par les règles a un libellé dans les 23 langues ; détection de langue.

## Laissé au développeur
Organisation interne des clés dans les JSON de langue, forme du script d'extraction.
