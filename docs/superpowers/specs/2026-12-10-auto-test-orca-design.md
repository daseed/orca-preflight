# Mode auto-test dans Orca — design

Date : 2026-12-10. Branche : `feat/auto-test` (partie de `new_parameters`).

## Intention

Après avoir codé une feature, Claude doit pouvoir la recetter lui-même dans le vrai OrcaSlicer 2.5.3, sans
intervention de l'utilisateur. Il lance Orca, le plugin joue un scénario, Claude lit le rapport puis ferme Orca.
L'utilisateur ne garde que ce qu'une machine ne peut pas juger : l'aspect visuel, et chaque point que le test
signale comme douteux.

Aujourd'hui, la recette est manuelle (`test-models/RECETTE_*.md`, déroulée par l'utilisateur). C'est l'étape la
plus lente du cycle.

## Objectifs

- Rejouer dans Orca 2.5.3, sans intervention, les recettes de logique : réglage modifié → analyse → constats
  attendus → « Appliquer » → valeurs écrites.
- Passer par le **contrôleur Python** (choix de l'utilisateur) : le test envoie les mêmes messages que la page
  (`init`, `analyze`, `apply`, `rules_*`) et lit ce que le contrôleur renvoie (`post`).
- Produire un rapport à **trois statuts** :
  - **OK** : vérifié, conforme ;
  - **ÉCHEC** : vérifié, non conforme ;
  - **À VÉRIFIER** : le test ne peut pas conclure avec certitude, et l'utilisateur doit regarder lui-même.
    Exigence explicite de l'utilisateur : tout doute remonte dans ce statut, jamais en OK.
- Ne jamais toucher aux presets, réglages ni projets réels de l'utilisateur.

## Non-objectifs

- Tester la page HTML et le JS (option B, écartée) : la vérification visuelle reste manuelle.
- Tester d'autres versions d'Orca, Windows ou Linux.
- Intégrer le test à la CI : il faut Orca installé et un écran.

## Anti-objectifs (échec même si « ça marche »)

- Un faux OK : un cas non vérifié, ou vérifié dans un état douteux, présenté comme réussi.
- Du code de test livré aux utilisateurs dans le wheel publié, ou un mode test qui pourrait se déclencher
  chez eux.
- Une modification des données Orca réelles de l'utilisateur : presets, `OrcaSlicer.conf`, stockage du plugin.
- Un Orca qui reste bloqué sur un dialogue sans que le lanceur s'en rende compte.

## Contraintes (vérifiées dans le source v2.5.3 et dans le projet)

- **Pas d'API pour charger un modèle.** On l'ouvre par le système (`open -a`), une fois le plugin chargé. Le
  plugin reçoit alors `on_lifecycle_event` (`ObjectAdded`, `ProjectOpened`), distribué sur le thread UI
  (`PluginManager.cpp`, `CallAfter`). Un modèle passé en argument est chargé **avant** les plugins :
  l'événement est perdu (constaté à l'essai).
- **Isolation possible** : l'option `--datadir` d'Orca (`OrcaSlicer.cpp:1187`). Les plugins vivent dans
  `<datadir>/orca_plugins`.
- **Threads** (pièges déjà connus du plugin) : modèle et presets se lisent sur le thread UI ;
  `filament.begin_update` doit être appelé hors du thread UI. Aucune fonction Python exposée ne permet de
  revenir sur le thread UI depuis un worker : c'est **le risque n° 1** (voir « Pompe UI »).
- **Changer de preset** avec des modifications non enregistrées ouvre un dialogue bloquant. Les sélections de
  presets se font donc au début, quand rien n'est modifié.
- **Non modifiable en Python** : les surcharges par objet (`ModelObject.config_value` est en lecture seule).
  Le type de plaque (`curr_bed_type`) n'a pas d'emplacement confirmé. Ces cas passent par un **projet `.3mf`
  préparé**, sinon ils sont rangés en À VÉRIFIER.
- Logs Python : seul `stderr` va dans `<datadir>/log/python_*.log`.

## Approches envisagées

- **A. Par le contrôleur Python — retenue (choix de l'utilisateur).** Couvre la logique, les vraies API d'Orca
  et les pièges de threads. Ne couvre pas la page.
- B. Par la vraie page (JS injecté qui clique). Plus complet, mais la page n'existe que si l'onglet est ouvert,
  et le test serait lent et fragile. Écartée.
- C. Serveur MCP existant (orca-mcp, orcaslicer-mcp). Ils passent par la ligne de commande (sans plugins) ou
  par un Orca modifié 2.3.2. Ne testent pas notre plugin. Écartée.

## Le design

### 1. Lanceur — `scripts/orca_selftest.py` (côté Mac, lancé par Claude)

1. Refuse de démarrer si OrcaSlicer tourne déjà : on ne touche pas à la session de l'utilisateur. Le message
   lui demande de fermer Orca.
2. Construit le wheel **de test** (voir §4) et prépare, pour chaque fichier de scénario, un datadir jetable
   recréé à neuf (`$TMPDIR/orca-selftest/<horodatage>/data-<scénario>/`). Il y copie par clone APFS (`cp -cR`), depuis
   `~/Library/Application Support/OrcaSlicer` (lecture seule) : `OrcaSlicer.conf`, `user/` et `system/`
   (imprimantes et presets), `python/` (paquets des plugins, dont numpy) et `plugins/` (plugin réseau Bambu,
   sinon Orca ouvre un dialogue d'installation). Il n'y copie ni les logs, ni le cache, ni le stockage du plugin,
   qui repart vide, donc avec les règles par défaut. Il installe le wheel de test dans
   `<datadir>/orca_plugins/orca-preflight/` avec un `.install_state.json` qui l'active (Orca désactive un plugin
   local découvert), et écrit le scénario dans `<datadir>/preflight_selftest/scenario.json`. Un modèle absent
   (`test-models/` n'est pas versionné) rend les cas du fichier À VÉRIFIER, sans lancer Orca.
3. Lance `/Applications/OrcaSlicer.app/Contents/MacOS/OrcaSlicer --datadir <dir>` **sans modèle** (binaire
   réglable par `ORCA_BIN`) et attend le fichier `<datadir>/preflight_selftest/loaded`, écrit par le plugin à son
   chargement (90 s au plus). Il ouvre ensuite le modèle par `open -a OrcaSlicer.app <modèle>`, seulement si
   l'Orca de test tourne encore (sinon `open` démarrerait un Orca sur les vraies données) ; si une autre instance
   d'Orca apparaît, les cas passent en À VÉRIFIER et elle n'est pas fermée. Il attend enfin
   `<datadir>/preflight_selftest/result.json` en surveillant un **battement** (`heartbeat` réécrit à chaque
   tick).
4. Délais : pas de battement pendant 60 s, ou 5 min au total par fichier de scénario → l'étape en cours et les
   suivantes passent en À VÉRIFIER (« Orca bloqué, probablement sur un dialogue »). Le lanceur fait alors une
   capture d'écran (`screencapture`) jointe au rapport.
5. Ferme Orca (`terminate`, puis `kill` si besoin) : seulement le processus qu'il a lancé. Il joint au rapport
   les lignes `[preflight]` du `python_*.log`.
6. Écrit le rapport : `report.md` (lisible) et `report.json` dans `--out`, par défaut
   `selftest-reports/<horodatage>/` dans le projet, ignoré par git (avec les captures et extraits de log par
   scénario). Les datadirs jetables et le wheel restent dans `$TMPDIR/orca-selftest/<horodatage>/`. Une erreur du
   lanceur sur un fichier (JSON illisible, exception) rend ce fichier À VÉRIFIER et la série continue. Le code de
   sortie vaut 0 seulement si aucun ÉCHEC et aucun À VÉRIFIER ; 1 s'il y a un ÉCHEC ; 2 s'il ne reste que des
   À VÉRIFIER ; 3 si OrcaSlicer était ouvert.

Un lancement d'Orca par **fichier de scénario**, c'est-à-dire par modèle (~30 s chacun). Les cas d'un même
modèle s'enchaînent dans la même session.

### 2. Scénarios — `tests/orca_selftest/scenarios/*.json`

Un fichier par modèle, qui reprend un tableau de `RECETTE_*.md` :

```json
{
  "model": "test-models/7_bloc_coques.stl",
  "presets": {"printer": "Bambu Lab X1 Carbon 0.4 nozzle", "process": "0.20mm Standard @BBL X1C",
              "filament": ["Bambu PLA Basic @BBL X1C"]},
  "cases": [
    {"id": "B1", "level": "standard",
     "set": {"process": {"wall_loops": "1"}},
     "expect": {"present": [{"rule_id": "wall_loops_min", "changes": {"wall_loops": ["1", "2"]}}],
                "absent": []},
     "apply": ["wall_loops_min"],
     "expect_written": {"process": {"wall_loops": "2"}}}
  ],
  "manual": ["F1 : libellés lisibles …", "F4 : langue anglaise …"]
}
```

- `presets` : sélectionnés au démarrage, quand rien n'est modifié. Si un preset est introuvable, tout le fichier
  passe en À VÉRIFIER (« preset absent chez vous »), sans échec.
- `set` : valeurs écrites avant l'analyse, par transaction (process, filament par slot, printer).
- `expect.present` / `expect.absent` : constats attendus ou interdits, identifiés par `rule_id` (stable),
  pas par le titre traduit. Les valeurs proposées, `changes`, sont optionnelles.
- `apply` + `expect_written` : coche ces constats, envoie `apply`, puis relit les presets.
- `needs` : préconditions lues dans la config complète, `["clé"]` (non vide) ou `{"clé": "valeur exigée"}`
  (ex. D2 : `{"curr_bed_type": "Textured PEI Plate"}`). Non tenue → À VÉRIFIER, jamais ÉCHEC.
- Une règle qui produit plusieurs constats (un par slot, par exemple) : l'attendu est tenu si l'un d'eux
  correspond, mais le cas passe en À VÉRIFIER, puisque le scénario n'en prévoit qu'un.
- Entre deux cas, chaque valeur modifiée reprend la valeur lue au démarrage. Si la remise en état échoue ou ne
  se relit pas à l'identique, les cas suivants du fichier passent en À VÉRIFIER.
- `manual` : vérifications impossibles à automatiser (visuel, langue). Elles sont recopiées telles quelles dans
  la liste À VÉRIFIER du rapport.
- Les cas qui exigent un `.3mf` (surcharge par objet, type de plaque) prennent `"model": "…3mf"`. Tant que ce
  fichier n'existe pas, ils passent en `manual`.

### 3. Exécuteur côté Orca — `orca_preflight/selftest/` (dans le wheel de test seulement)

- **Déclenchement** : au premier `ObjectAdded` ou `ProjectOpened`, et seulement si
  `<datadir>/preflight_selftest/scenario.json` existe (`datadir` déduit du chemin du module, sous
  `orca_plugins`). Sans ce
  fichier, rien ne se passe, même dans le wheel de test.
- Il crée un `Controller` réel, avec `post` capturé dans une file au lieu de la page, `run_async` réel et
  `lang = "fr"`. Il joue les cas pas à pas : machine à états, une étape = une action plus son attente.
- **Pompe UI** (risque n° 1, à trancher par un essai dans Orca **avant tout le reste**). Il faut un moyen de
  rappeler l'exécuteur sur le thread UI après chaque transaction faite en arrière-plan. Candidats, dans l'ordre :
  1. une petite fenêtre `create_window` non modale dont le JS envoie un `tick` toutes les 200 ms. Son
     `on_message` tourne sur le thread UI. Attention : pas de contexte plugin, donc le `Controller` (qui lit
     `storage()`) est créé au moment de l'événement de démarrage, pas dans le tick ;
  2. un `create_dock_panel` équivalent ;
  3. à défaut, lire depuis le worker si Orca l'accepte sans planter. L'essai doit alors prouver la stabilité,
     et le rapport signale ce mode.

  L'essai consigne le résultat dans `docs/notes/orca-2.5.3-plugin-api.md`.
- **Ce qui rend un cas À VÉRIFIER** plutôt qu'OK ou ÉCHEC :
  - une exception venue de l'API d'Orca (et non une assertion du test), ou un `error` renvoyé par le
    contrôleur ;
  - une réponse `stale` inattendue ;
  - un délai dépassé ;
  - une valeur relue sous une autre forme que celle écrite (par exemple `"2"` contre `"2.0"`) ;
  - une règle ignorée faute d'information (plateau inconnu, etc.) ;
  - des **constats en plus** de ceux attendus et absents de la liste `absent` : ils sont listés, sans échec ;
  - une `apply_result` avec `warnings` ou `failed` non prévus ;
  - une précondition non tenue (preset introuvable, valeur de départ différente de celle supposée par le cas).

  Chaque À VÉRIFIER porte une phrase qui dit **quoi regarder dans Orca** et comment reproduire le cas.
- Écrit `heartbeat` à chaque étape et `result.json` à la fin, **avant** de fermer sa petite fenêtre (un échec
  de fermeture ne perd pas le résultat). Une erreur avant le premier pas écrit aussi `result.json`, avec sa
  cause (« erreur au démarrage »). Il ne ferme pas Orca : c'est le rôle du lanceur.
- Toute exception de l'exécuteur est attrapée : elle va dans le log et dans le résultat, jamais vers Orca.

### 4. Séparation livraison / test

- Le wheel publié exclut `orca_preflight/selftest/` (`exclude` hatch sur la cible wheel par défaut).
- Le lanceur construit un wheel de test qui l'inclut (par exemple variable d'environnement lue par un hook
  hatch, ou cible de build dédiée : au choix du constructeur). Il ne l'installe que dans le datadir jetable.
- `PreflightTab` n'importe `selftest` que si le module est présent (`try: import`). Le plugin publié reste
  identique à aujourd'hui.

### 5. Rapport (exemple)

```
Auto-test Orca 2.5.3 — new_parameters — 14 cas : 11 OK, 1 ÉCHEC, 2 À VÉRIFIER

ÉCHEC
- B5 (7_bloc_coques, Standard) : constat « first_layer_speed » absent. Attendu 120 → 60.
À VÉRIFIER
- D2 : plateau inconnu (curr_bed_type vide) → règle ignorée. Dans Orca : choisir « PEI texturé »
  dans Type de plaque, mettre 90 °C, analyser ; attendu 90 → 75.
- F1 (manuel) : libellés lisibles …
```

## Laissé au constructeur

- Le mécanisme exact de la pompe UI, selon l'essai (§3).
- Le moyen de lire et d'écrire `curr_bed_type`. S'il n'en existe pas, les cas de plaque passent par un `.3mf`
  produit une fois par l'utilisateur dans Orca, ou restent en `manual`.
- La forme du hook de build (§4).
- La traduction des tableaux de `RECETTE_nouveaux_parametres.md` en scénarios : premier lot à jouer pour
  valider l'outil.

## Choix faits par Claude (à corriger si besoin)

- Datadir jetable recopié à chaque lancement, stockage du plugin vide → règles par défaut, sauf si un scénario
  écrit un calque.
- Refus de démarrer si Orca est ouvert, plutôt que de le fermer.
- Un lancement d'Orca par modèle, cas enchaînés avec remise en état.
- Constats en plus → À VÉRIFIER, pas ÉCHEC.
- Les lignes `RECETTE_*.md` restent la référence lisible ; les scénarios JSON en sont la version jouable.
