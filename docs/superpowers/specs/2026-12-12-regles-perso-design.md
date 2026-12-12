# Règles perso : ajouter soi-même un réglage à vérifier (2026-12-12)

Branche : `feat/regles-perso`.

## Intention

Un utilisateur expérimenté a, par habitude, des réglages qu'il ne veut jamais oublier avant d'imprimer, et que
Preflight ne vérifie pas. Il doit pouvoir les ajouter lui-même **depuis le plugin** (onglet Règles), sans
toucher à un fichier, et les voir ensuite vérifiés et corrigés comme les règles livrées.

Ces règles ne sont **pas** validées par des sources : les règles livrées suivent la discipline « plusieurs
sources concordantes + presets constructeurs » (`docs/notes/2026-12-10-nouveaux-parametres.md`). Une règle
perso est la responsabilité de l'utilisateur et doit se voir comme telle.

## Objectifs

- Choisir le réglage par deux menus en cascade : **onglet Orca** (Qualité, Vitesse, Refroidissement…), puis
  **réglage** de cet onglet, avec les libellés exacts d'Orca dans la langue d'Orca.
- Ne proposer que les réglages **pas encore vérifiés** par une règle livrée ni par une règle perso.
- Imposer de cocher **au moins un type de filament** (groupes existants : PLA, PLA Silk, PETG/PCTG, ABS/ASA,
  TPU, Autres), **aussi pour les réglages Traitement** : rien n'est coché d'office, pas de « tous » implicite,
  pour ne pas appliquer une valeur absurde à un filament auquel on n'a pas pensé.
- Selon le type du réglage :
  - **nombre** : min et/ou max (au moins une borne) ;
  - **liste ou oui/non** : mode **Attendue** (toute autre valeur est signalée, la correction propose la valeur
    attendue) ou **À éviter** (cette valeur est signalée ; l'utilisateur choisit aussi la valeur proposée à la
    place).
- Gravité au choix (défaut : Conseillé).
- Les règles perso sont marquées d'un badge **Perso** partout où elles apparaissent (onglet Règles, résultats de
  l'analyse), modifiables et supprimables, et survivent aux mises à jour du plugin.
- Correction d'un clic comme pour les règles livrées (nombre : ramené dans la plage ; liste : valeur proposée).

## Non-objectifs

- Créer un nouveau type de filament (PA, PC…) depuis le plugin : ils restent dans « Autres ».
- Nouveaux détecteurs sur le modèle 3D, règles conditionnelles (`condition`), types `nozzle_ratio` / coque.
- Réglages Imprimante (le plugin n'écrit jamais dans le preset Imprimante).
- Réglages « nombre ou pourcentage » d'Orca (largeurs de ligne, certaines vitesses : valeur absolue ou % d'un autre
  réglage) : exclus du catalogue dans cette version *(choix de Claude)*.
- Partage ou validation communautaire des règles perso.

## Anti-objectifs (échec même si ça marche)

- Une règle perso qui s'applique à un filament que l'utilisateur n'a pas coché.
- Un libellé inventé ou un nom interne (`sparse_infill_speed`) montré à l'utilisateur à la place du libellé Orca.
- Une règle perso confondue avec une règle livrée (pas de badge, ou réinitialisée par « ↺ » d'une règle livrée).
- Une règle perso invalide qui casse l'analyse : au chargement, elle est ignorée et journalisée, comme le calque
  actuel.

## Contraintes

- OrcaSlicer 2.5.3 ; l'API plugin ne donne que `config_keys()` / `config_value()` : ni libellé, ni onglet, ni
  type, ni valeurs possibles (`docs/notes/orca-2.5.3-plugin-api.md`).
- Libellés : ceux d'Orca, désambiguïsés entre parenthèses si besoin (règle déjà en vigueur, cf. `QUALIFIERS`).
- Textes nouveaux de l'interface : dans les fichiers de langue (`languages/*.json`, 17 langues), jamais codés
  en dur.
- Licence AGPL-3.0 (le catalogue reprend des textes d'Orca, comme `languages/orca/`).
- Python pur, page HTML/JS sans dépendance.

## Approches envisagées

1. **Catalogue généré au build depuis les sources d'Orca** — retenue par l'utilisateur. Le script
   `scripts/extract_orca_labels.py` est étendu pour lire tous les réglages Traitement et Filament :
   libellé (23 langues), unité, type, valeurs possibles et leurs libellés, bornes de saisie
   (`PrintConfig.cpp` + `.po`), et l'onglet/groupe où Orca les affiche (`Tab.cpp`). Fidèle à ce que
   l'utilisateur voit dans Orca ; coût : régénération à chaque version d'Orca visée, plugin plus lourd (~1–2 Mo).
2. **Découverte à l'exécution** des clés du preset courant : pas de build, mais noms internes, pas d'onglets,
   type deviné. Écartée : casse les menus par onglet et la règle des libellés Orca.
3. **Liste écrite à la main** (~100 réglages « utiles ») : plus sûre, mais contredit l'intention (ajouter
   justement ce à quoi on n'avait pas pensé). Écartée.

## Ce qui a été décidé

### Catalogue

- Généré par le script d'extraction depuis un clone d'Orca au tag v2.5.3 (`PrintConfig.cpp`, `Tab.cpp`,
  `localization/i18n/*/OrcaSlicer_*.po`), commité dans le paquet comme `languages/orca/` aujourd'hui.
- Par réglage : clé, cible (Traitement / Filament), onglet, groupe, type (nombre entier, nombre décimal,
  pourcentage, oui/non, liste), unité, valeurs possibles (listes), bornes de saisie Orca s'il y en a.
- Par langue : libellés des réglages, des onglets, des groupes et des valeurs de liste.
- Exclus : réglages texte libre (G-code, chemins, notes, noms), réglages sans place dans un onglet Traitement
  ou Filament, réglages déjà vérifiés par une règle livrée.
- Les libellés des 18 réglages actuels continuent de venir de la même source (pas de doublon de libellés).

### Stockage

- Dans le même calque utilisateur que les ajustements actuels (`prefs`), dans une section à part
  (`custom`), pour survivre aux mises à jour et ne jamais être touchées par le « ↺ » d'une règle livrée.
- Une règle perso par réglage (clé unique), portant : clé, cible, type de vérification, liste des groupes
  de filaments cochés, bornes ou valeurs, gravité.
- Identifiant de règle distinct des règles livrées (ex. préfixe `custom:`), pour qu'une future règle livrée
  sur la même clé ne l'écrase pas en silence.

### Application aux filaments

- La règle est injectée **dans chaque groupe coché**, pas dans « Autres » (dont tous les groupes héritent).
- Cocher PLA coche d'office PLA Silk dans le formulaire (Silk hérite de PLA) ; l'utilisateur peut le
  décocher. Un groupe qui hérite d'un groupe coché sans être coché lui-même voit la règle **désactivée**.
- Cocher « Autres » ne vaut que pour les filaments non reconnus, pas pour tous.

### Quels filaments comptent pour un réglage Traitement (règles perso **et** livrées)

Le preset Traitement est unique pour le plateau ; décision de l'utilisateur : respecter le filament qui fait la
pièce, pas un filament secondaire (ex. pièce en PLA, interface de support en PETG : c'est le PLA qui compte).

- Comptent les filaments qui impriment les **parois** des objets (paroi extérieure, ou filament de l'objet si
  elle n'a pas de filament dédié ; volumes compris). Plusieurs objets ou une pièce multicolore peuvent en donner
  plusieurs. Les filaments de support, d'interface et de remplissage seuls ne comptent pas.
- Exception : pour un réglage de l'onglet **Support** d'Orca, comptent les filaments de support et d'interface
  dédiés s'il y en a, sinon les filaments des parois.
- Une règle Traitement s'applique si au moins un filament qui compte appartient à un groupe où elle est active.
  Entre plusieurs filaments qui comptent : plage la plus stricte ; valeurs incompatibles (plages disjointes,
  « attendue » contre « à éviter », deux valeurs attendues différentes) → simple information, sans correction,
  comme la note `filament_conflict` actuelle.
- **Cette logique remplace celle des règles livrées** (aujourd'hui : tous les filaments utilisés, support
  compris, dans `_process_rules`). L'en-tête de l'analyse et les notes « limité par » suivent.
- Les règles de cible Filament ne changent pas : chaque filament utilisé est vérifié selon son propre groupe.
- Les vérifications du modèle 3D ne changent pas.

### Règle livrée et règle perso sur le même réglage

Décision de l'utilisateur : si une future version livre une règle sur un réglage qui a déjà une règle perso,
**la règle livrée prend le dessus** ; la règle perso est mise en veille, et l'utilisateur peut la supprimer ou
la réactiver (elle redevient alors prioritaire sur la règle livrée pour ce réglage dans les groupes cochés
*(choix de Claude)*).

La mise en veille doit **attirer l'attention** (demande de l'utilisateur) : un bandeau d'avertissement bien
visible en tête de l'onglet Vérifier et de l'onglet Règles (« N réglage(s) perso mis en veille : une règle
officielle les vérifie désormais »), avec un lien vers la règle concernée ; la ligne de la règle perso porte
l'état « En veille » et les boutons Réactiver / Supprimer. Le bandeau disparaît quand chaque règle en veille a
été réactivée, supprimée ou explicitement laissée en veille (« J'ai vu »).

### Pourcentages

Les réglages toujours en % (ex. densité de remplissage) se saisissent et se comparent en % ; la correction écrit
la valeur avec `%`. Aujourd'hui `values.to_float` ignore en silence une valeur en % : à corriger pour ces
réglages *(choix de Claude)*.

### Niveaux

- Les mêmes bornes ou valeurs s'appliquent aux trois niveaux (Standard, HQ, UHQ) à l'ajout ; ensuite la
  règle se règle par niveau et par groupe dans le tableau de l'onglet Règles, comme une règle livrée.

### Interface

Dans l'onglet Règles, un bouton **+ Ajouter un réglage** ouvre ce formulaire :

```
  Onglet :    [ Refroidissement         ▾ ]   ← onglets Traitement puis Filament d'Orca
  Réglage :   [ Vitesse ventilateur max ▾ ]   ← rempli selon l'onglet ; réglages déjà vérifiés exclus
  Filaments : ☐ PLA  ☐ PLA Silk  ☐ PETG/PCTG  ☐ ABS/ASA  ☐ TPU  ☐ Autres   (au moins un)
  ── nombre ───────────  Min [    ]  Max [    ] %
  ── liste / oui-non ──  [ Attendue ▾ ]  Valeur [ … ▾ ]   (+ « Proposer » si À éviter)
  Gravité [ Conseillé ▾ ]                                 [Annuler] [Ajouter]
```

- La règle apparaît ensuite dans la liste de chaque groupe coché, avec le badge **Perso** et un bouton
  **Supprimer** (au lieu de « ↺ »), qui demande confirmation et la retire de tous les groupes.
- Les résultats de l'analyse portent aussi le badge **Perso**.

## Laissé au constructeur

- Format exact du catalogue et découpage des fichiers (ex. un fichier de structure + un fichier de libellés
  par langue chargé à la demande) ; analyse de `Tab.cpp`.
- Liste exacte des exclusions ; traitement des réglages Filament de la page « Setting Overrides » (valeurs
  pouvant être « nil ») et des valeurs vectorielles par extrudeur (aujourd'hui : première valeur).
- Comment le moteur sait qu'un réglage Traitement est de l'onglet Support (via le catalogue).
- Ajout de la vérification « valeur attendue » à côté de `enum_avoid`, et prise en charge des listes pour la
  cible Filament (aujourd'hui `_filament_rules` ne traite que les nombres).
- Validation des saisies (min ≤ max, bornes de saisie Orca), messages d'erreur traduits.
- Schéma JSON du calque (`rules/schema.json`), tests (pytest), aperçu `scripts/page_preview.py`, au moins un
  scénario d'auto-test dans Orca (`tests/orca_selftest/scenarios/`).
- Mise à jour des README (fr/en) et de la description OrcaCloud.
