# Orca Preflight : document de conception

Date : 2026-12-09 · Statut : validé par le porteur du projet

## 1. Intention

Un plugin OrcaSlicer qui sert de **check-list d'avant-vol** : avant d'imprimer, l'utilisateur choisit
le niveau de qualité visé (Standard, HQ, UHQ). Preflight passe en revue les réglages actifs au regard
du modèle sur le plateau et du filament, liste les incohérences avec une explication et une valeur
proposée, et applique d'un clic les corrections que l'utilisateur a cochées.

**Pourquoi :** il arrive d'oublier une vitesse, le lissage (ironing) ou les supports, et de ne s'en
rendre compte qu'après une impression ratée. L'outil vise toute la communauté Orca, **en particulier les
débutants** : il doit expliquer, pas seulement signaler.

**Succès :** un oubli du type « supports désactivés alors que le modèle a de forts surplombs » ou
« vitesse de paroi externe de Standard sur un profil censé être UHQ » est détecté, expliqué, et corrigé
en deux clics ; un utilisateur averti n'est pas noyé sous des alertes inutiles.

## 2. Objectifs, non-objectifs, anti-objectifs

**Objectifs (v1)**
- Onglet « Preflight » dans la barre du haut d'Orca (icône : case grise + V vert dont la grande branche
  dépasse en haut à droite, cf. `assets/preflight_tab.svg`).
- En haut de l'onglet : choix du niveau Standard / HQ / UHQ, puis bouton « Analyser ».
- Liste de constats, chacun : réglage (nom lisible + clé), valeur actuelle, valeur proposée, raison en
  une phrase, gravité (bloquant / conseillé / info), case à cocher.
- Bouton « Appliquer la sélection » : modifie le preset actif en mémoire (modifications non
  sauvegardées, visibles en orange dans Orca, annulables par l'utilisateur).
- Accès rapide (barre Espace) → « Preflight » : Orca y ajoute lui-même l'onglet (PluginPageAction) ; pas de
  fenêtre séparée (retirée en recette le 2026-12-10 : entrée en double, même page).
- Interface en français et en anglais (langue d'Orca).
- Règles dans des fichiers JSON séparés du code, que la communauté peut enrichir par pull request.

**Non-objectifs (v1)**
- Bloquer ou intercepter l'impression / l'envoi (impossible avec l'API 2.5.3).
- Déclenchement automatique avant impression.
- Analyse du G-code.
- Calibrations (débit, pressure advance, température par tour).
- Règles téléchargées depuis Internet (prévu plus tard, approche C).
- Sauvegarder ou créer des presets.

**Anti-objectifs (ce qui en ferait un échec même si ça « marche »)**
- **Le bruit** : des dizaines d'alertes à chaque analyse → les débutants apprennent à tout ignorer.
- **Une modification silencieuse** : rien ne change sans case cochée et clic explicite.
- **Toucher aux réglages machine** : les réglages Imprimante sont lus, jamais modifiés en v1
  (risque matériel, et ils sont propres à chaque machine).
- **Des valeurs proposées dangereuses** pour une machine donnée (ex. vitesse au-delà des limites
  machine) : toute proposition est bornée par les limites lues dans le preset Imprimante.

## 3. Contraintes

- **OrcaSlicer ≥ 2.5.3**, API plugin Python embarquée (CPython 3.12). Source de vérité : code du tag
  `v2.5.3` ; le wiki est décalé. Résumé vérifié : `docs/notes/orca-2.5.3-plugin-api.md`.
- Pas d'import de toolkit UI (Qt, wx, tk) : UI en HTML via `get_ui()` / `create_window()`, pont JS
  `window.orca.postMessage / onMessage / submit / close`, variables CSS `--orca-*`.
- `on_message` d'une page tourne sur le thread UI : toute transaction de preset doit partir d'un autre
  thread (`threading.Thread`, permission `threading=True`). Les appels `orca.host.ui.*` sont interdits
  depuis un hook de slicing.
- Écriture des réglages : `orca.host.preset.process.begin_update()` → `tx.set(clé, valeur_sérialisée)`
  → `tx.commit()` (tout ou rien par transaction). Filament :
  `orca.host.preset.filament.begin_update(slot_number)` (1-based ; modifie le preset partagé, donc
  tous les slots qui l'utilisent).
- Valeurs « par variante d'extrudeur » sérialisées en liste (`"100,nil,nil"`) : ne modifier que la
  variante active, conserver les autres telles quelles (validé par le spike).
- Analyse de maillage : `face_normals()`, `vertices()` et matrices exigent numpy (dépendance déclarée
  dans le paquet, installée par le `uv` embarqué).
- Distribution : fichier `.whl` installable via « Installer un plugin local » et publiable sur Orca
  Cloud.
- L'onglet ne peut pas être un simple bouton : l'API 2.5.3 n'offre que des onglets (Pages).

## 4. Approches envisagées

| | Approche | Pour | Contre |
|---|---|---|---|
| A | Un seul fichier `.py` (code + HTML + règles) | Installation triviale | Fichier énorme, peu testable, contribuer une règle = modifier le code |
| **B** | **Paquet Python `.whl` modulaire, règles en JSON séparées, tests hors Orca avec un faux module `orca`** | **Testable, règles contribuables sans code, format de FilamentHub/MeshScout** | Un peu plus de mise en place ; reconstruire le paquet pour tester dans Orca |
| C | B + règles téléchargées depuis GitHub | Règles à jour sans release | Permission réseau inquiétante pour un débutant |

**Choix : B** (décidé par le porteur du projet). C reste une évolution possible.
Choix aussi décidé : le sélecteur de niveau est **en haut de l'onglet**, pas dans une fenêtre séparée.

## 5. Ce qui a été décidé

### 5.1 Sources de vérité des plages : mélange (option C du brainstorming)
Trois couches évaluées dans cet ordre, la plus spécifique l'emportant en cas de conflit sur une même clé :

1. **Référence machine/filament (presets système d'Orca)** : pour le preset Traitement et chaque preset
   Filament actif, remonter la chaîne `inherits` jusqu'au preset système. Signaler une valeur qui
   s'écarte fortement de celle du preset système (seuil par défaut ±40 %, réglable par règle).
   Si le preset actif est lui-même système, cette couche ne produit rien.
2. **Profils de vérification filament × qualité** (JSON maison) : un profil par famille, variante ou
   marque de filament, avec repli `default`, donnant par niveau des plages sur les réglages clés
   (voir 5.6). Familles livrées en v1 (décidé) : **PLA, PETG, ABS/ASA, TPU** + `default`, plus au moins
   un profil de variante, **PLA Silk**, pour valider le mécanisme. PA, PC, etc. viendront plus tard,
   éventuellement par la communauté.
3. **Règles liées au modèle** : constats dépendant de la géométrie du plateau.

**Précisions sur la couche 1** (vérifiées dans le source v2.5.3 ; arbitrage : mon choix) :
- La chaîne se remonte avec `PresetCollection.find_preset(nom)` et `Preset.config_value("inherits")`,
  jusqu'au premier preset avec `is_system`. Si la chaîne est rompue (preset importé, parent absent),
  la couche 1 est ignorée pour ce preset, sans alerte.
- La couche 1 est **informative seulement** (INFO, sans correction) : la plage du niveau (couche 2) est la
  seule référence de correction. Sinon elle proposait la valeur d'origine même plus stricte que le niveau
  (recette du 2026-12-10 : 60 proposé en Standard alors que HQ proposait 80).
- La couche 1 ne compare **que les clés référencées par une règle** (liste curatée dans les JSON,
  avec gravité par règle), jamais toutes les clés numériques : sinon chaque preset personnalisé
  produirait du bruit (anti-objectif).

### 5.1 bis Périmètre de l'analyse (vérifié dans le source v2.5.3 ; arbitrages : mes choix)
- **Objets analysés :** l'API expose les objets et leurs instances (`model.objects()`,
  `instance.is_printable()`, `instance.matrix()`, `volume.matrix()`, `volume.mesh().face_normals()`),
  mais **pas l'appartenance d'un objet à une plaque** (seulement `model.current_plate_index()`).
  v1 analyse donc toutes les instances imprimables du projet ; chaque constat lié au modèle nomme
  l'objet concerné (`ModelObject.name`) pour qu'un utilisateur multi-plaques puisse l'ignorer.
- **Réglages propres à un objet :** l'API les lit (`ModelObject.config_value`,
  `ModelVolume.config_value`) mais ne permet pas de les écrire. Preflight évalue un objet avec ses
  réglages propres quand ils existent ; si la correction porte sur un réglage surchargé par l'objet,
  le constat est affiché sans case à cocher, avec l'indication « à corriger dans les réglages de
  l'objet ». Les volumes modificateurs, bloqueurs/forceurs de support et la peinture de supports
  (`is_support_enforcer`, `is_fdm_support_painted`…) sont pris en compte : une zone en surplomb
  couverte par un forceur ou de la peinture de support n'est pas signalée.
- **Plusieurs filaments :** les slots réellement utilisés sont déduits de `ModelVolume.extruder_id()`.
  Les règles Filament s'évaluent par slot utilisé. Les règles Traitement (vitesses, ventilation…)
  prennent la plage **la plus restrictive** parmi les familles utilisées, et le constat cite la famille
  qui l'impose (ex. « limité par le TPU du slot 3 »).

### 5.2 Les trois niveaux
Le niveau est un choix explicite de l'utilisateur, mémorisé entre deux sessions (stockage du plugin).
Il ne déduit rien du nom du preset.

### 5.3 Application des corrections
- Regroupement des corrections cochées par cible : une transaction Traitement, une transaction par slot
  Filament concerné. Ordre : Traitement puis filaments.
- Chaque transaction est atomique ; entre transactions, pas d'atomicité : en cas d'échec d'une
  transaction, les autres déjà validées restent, et l'écran dit précisément ce qui a été appliqué et ce
  qui a échoué (avec le message d'Orca).
- Après application, relancer automatiquement l'analyse pour montrer l'état à jour.
- Avertir quand une correction filament touche un preset partagé par plusieurs slots
  (`shared_slots`).

### 5.4 Interface (onglet)
```
┌ Preflight ───────────────────────────────────────────────┐
│ Niveau visé : ( Standard ) ( HQ ) (•UHQ )   [ Analyser ] │
│ Traitement « 0.20mm UHQ @BBL P2S » · PLA Basic (slot 1)  │
│                                                          │
│ ■ BLOQUANT                                               │
│ [x] Supports désactivés, surplombs de 62° détectés       │
│     Supports : non → oui (arbres)                        │
│     Sans support, ces zones s'affaisseront.              │
│ ■ CONSEILLÉ                                              │
│ [x] Vitesse paroi externe : 200 → 60 mm/s                │
│     En UHQ, une paroi externe lente lisse les flancs.    │
│ ■ INFO (repliées par défaut)                             │
│ [ ] Lissage désactivé alors que le dessus est plat …     │
│                                                          │
│                      [ Appliquer la sélection (2) ]      │
└──────────────────────────────────────────────────────────┘
```
- Bloquant et conseillé : cochés par défaut. Info : non cochés, section repliée.
- Si l'utilisateur change de preset ou de modèle après l'analyse, la page le signale et invite à
  relancer l'analyse avant d'appliquer (écouter les événements de cycle de vie `PresetSelected`,
  `ObjectAdded`, `ObjectChanged`…).

### 5.4 bis Sous-onglet « Règles » : consulter et personnaliser les plages (besoin décidé ; détails : mon choix)
L'onglet Preflight a deux sous-onglets : **Vérifier** (le parcours 5.4) et **Règles**.
```
┌ Preflight ─ [ Vérifier ] [•Règles ] ─────────────────────────────────────┐
│ Profil : [ PLA Silk (Bambu Lab) ▾ ]   hérite de : PLA Silk → PLA → défaut │
│ Réglage                 Standard     HQ          UHQ         Gravité  Actif│
│ Vitesse paroi externe   ≤ 200 mm/s   ≤ 120       ≤ 60 ✎      conseillé  [x]│
│ Hauteur de couche (%ø)  50–70        30–50       20–30       conseillé  [x]│
│ Supports si surplombs   —            —           —           bloquant   [x]│
│  ✎ = modifié par vous · ↺ rétablir la valeur d'origine                    │
│                    [ Rétablir tout ]  [ Annuler ]  [ Enregistrer ]         │
└───────────────────────────────────────────────────────────────────────────┘
```
- Le tableau montre, pour le profil choisi dans la liste (par défaut : celui du filament du slot 1),
  chaque règle avec ses plages par niveau, sa gravité et une case « actif ». Les valeurs héritées d'un
  profil parent sont affichées en clair et signalées comme héritées.
- L'utilisateur peut modifier plages, gravité et activation. Les cellules modifiées sont marquées (✎) et
  rétablissables une à une (↺) ou en bloc.
- **Enregistrer** écrit les préférences ; **Annuler** abandonne les modifications non enregistrées ;
  quitter le sous-onglet avec des modifications non enregistrées demande confirmation.
- Stockage : les préférences utilisateur sont un **calque** séparé (fichier JSON dans le stockage du
  plugin, `orca.host.plugin.storage()`), appliqué par-dessus les règles livrées. Une mise à jour du
  plugin ne les écrase donc pas, et les règles livrées corrigées restent prises en compte pour tout ce
  que l'utilisateur n'a pas modifié.
- Validation à l'enregistrement : bornes numériques cohérentes (min ≤ max, valeurs positives) ;
  une valeur invalide bloque l'enregistrement et est signalée dans la cellule.
- v1 : on modifie les règles existantes ; créer un nouveau profil ou une nouvelle règle depuis
  l'interface est hors périmètre (cela passe par les fichiers JSON / la communauté).

### 5.5 Format des règles
Fichiers dans `src/orca_preflight/rules/` : `filaments/` (un fichier par profil de vérification,
cf. 5.6) + `model.json`. Chaque règle déclarative a au minimum : `id` stable, `key` Orca, cible
(`process` | `filament`), plage ou valeur attendue par niveau, gravité, valeur proposée (ou règle de
calcul simple : borne la plus proche, valeur du preset système…), textes `fr`/`en` (titre + raison).
Les règles « modèle » pointent vers un détecteur Python nommé (ex. `overhang_without_support`) et
fournissent leurs seuils et textes en JSON. Un schéma JSON valide les fichiers en CI.

### 5.6 Profils de vérification par marque et variante de filament (besoin décidé ; mécanisme : mon choix)
Besoin : des profils propres à une marque et/ou une variante (ex. PLA Silk), choisis **uniquement à
partir du filament sélectionné dans Orca**, sans sélection manuelle.

Ce que le filament sélectionné expose (vérifié dans les profils système v2.5.3) :
- `filament_type` : famille (PLA, PETG, TPU, PLA-CF, PETG-CF…). **Le silk n'est pas un type** : un
  « Bambu PLA Silk » ou « Generic PLA Silk » est de type `PLA`.
- `filament_vendor` : marque (ex. « Bambu Lab »).
- le nom du preset et ceux de sa chaîne `inherits` (ex. `Generic PLA Silk @base`, ou
  `fdm_filament_pla_silk` dans la bibliothèque Orca) : c'est là qu'apparaît la variante.

Donc chaque profil déclare un bloc `match` sur ces trois sources, et un `extends` vers un profil plus
général dont il ne surcharge que ce qui change :
```json
{ "id": "pla-silk", "extends": "pla",
  "match": { "filament_type": ["PLA"], "name_contains": ["silk"] },
  "rules": { "...": "seules les règles qui diffèrent du PLA" } }
{ "id": "bambu-pla-silk", "extends": "pla-silk",
  "match": { "filament_type": ["PLA"], "vendor": ["Bambu Lab"], "name_contains": ["silk"] } }
```
- `name_contains` : insensible à la casse, testé sur le nom du preset sélectionné **et** sur tous les
  noms de sa chaîne `inherits` (un preset utilisateur « Mon Sunlu brillant » qui hérite de
  `Generic PLA Silk` est donc reconnu silk).
- Choix du profil : le plus spécifique parmi ceux qui correspondent (nombre de critères satisfaits :
  marque + variante > variante > marque > type > `default`). Égalité : ordre alphabétique d'`id`,
  et un test CI interdit deux profils de même spécificité qui se recouvrent.
- L'en-tête de l'onglet affiche le profil retenu par slot (« Slot 1 : PLA Silk (Bambu Lab) ») pour que
  l'utilisateur comprenne d'où viennent les plages.
- `extends` se résout en chaîne (détection de cycle en CI) ; `pla` étend `default`.

### 5.7 Tests
Faux module `orca` en Python pur reproduisant les signatures vérifiées (lecture du bundle, transactions,
UI), alimenté par de vrais presets système copiés de `Resources/profiles/` d'Orca et par des maillages
simples (cube, pont, champignon en surplomb). Tests unitaires du moteur de règles et des détecteurs,
sans Orca. Un script de dev construit le `.whl` et l'installe dans `orca_plugins/` pour l'essai réel.

## 6. Périmètre des règles v1 (proposé par moi, validé par le porteur du projet)

- **Périmètre des règles v1** (ciblé sur les oublis cités : vitesses, lissage, supports) :
  - hauteur de couche vs niveau (rapportée au diamètre de buse : Standard 50–70 %, HQ 30–50 %,
    UHQ 20–30 % du diamètre) ;
  - vitesse paroi externe / interne, accélération paroi externe ;
  - supports : surplombs au-delà de l'angle seuil du preset sans support → bloquant ;
  - lissage : niveau UHQ + grandes surfaces supérieures planes sans lissage → info ; lissage actif en
    Standard → info (temps) ;
  - adhérence : petite surface de contact au plateau sans bordure (brim) → conseillé ;
  - pièce haute et fine (hauteur / plus petite dimension au sol > 5) → conseillé (bordure, vitesse).
  - refroidissement : ventilateur pièce incohérent avec la famille (ex. ABS/ASA ventilé fort, PLA
    peu ventilé) → conseillé.
- Les valeurs numériques des tables v1 sont des valeurs de départ raisonnables, à affiner par l'usage.
- Seuil d’écart de la couche 1 (référence presets système) : ±40 %.
- Nom affiché des réglages : libellé traduit d'Orca si accessible, sinon clé Orca.

## 7. Laissé au constructeur
- Organisation exacte des modules et outillage de build du `.whl` (pyproject, backend de build).
- Algorithme de détection des surplombs (normales en repère monde, aire cumulée au-delà de l'angle,
  seuil d'aire minimale pour ignorer les chanfreins).
- Mise en page HTML/CSS détaillée dans l'esprit du croquis 5.4 et des variables `--orca-*`.
- Valeurs chiffrées des profils v1 (PLA, PETG, ABS/ASA, TPU, PLA Silk), dans l'esprit des arbitrages §6.
- Licence et publication Orca Cloud (à trancher avant publication).
