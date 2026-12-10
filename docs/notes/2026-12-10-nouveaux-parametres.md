# Nouveaux paramètres vérifiés : sources et recoupement (2026-12-10)

Règle de sélection : un seuil n'est retenu que s'il est répété par plusieurs sources indépendantes
(fabricants de filament, constructeurs d'imprimantes, wiki Orca/Prusa/Bambu, guides), puis confronté aux presets
système livrés avec Orca 2.5.3 pour ne pas contredire les constructeurs.

Vérification sur les presets d'Orca 2.5.3 (BBL, Voron, Creality, Prusa) : 1037 presets de traitement,
2277 presets filament (BBL + OrcaFilamentLibrary). Restent signalés 18 presets atypiques seulement
(HueForge à une paroi, buse 1 mm, profils « Ultrafast » à 100 mm/s en première couche, PETG ESD à 290 °C…).

## Retenu

| Règle | Seuil | Sources concordantes |
|---|---|---|
| `wall_loops` | ≥ 2 (hors mode vase) | Prusa (profils d'origine ≥ 2), FabLab Melbourne, All3DP ; presets Orca : 2 à 4 |
| `top_shell` | ≥ 0,6 mm imprimés (couches ou épaisseur mini d'Orca) | wiki Orca (≥ 3 couches), Prusa (0,7 mm), Polymaker (~1 mm) ; défaut Orca 0,6 mm ; 0 preset en défaut |
| `bottom_shell` | ≥ 3 couches imprimées | Prusa, Melbourne, slice-lab, Creality (3–4) ; un seuil en mm contredisait 52 presets fins, abandonné |
| `initial_layer_speed` | ≤ 60 mm/s | guides 15–30 mm/s, presets constructeurs 15–60 mm/s |
| `seam_random` | à éviter en HQ/UHQ → alignée | Prusa, Qidi, wiki Orca, PrintPal ; tous les presets constructeurs : aligned/nearest |
| `nozzle_temperature` | PLA 190–245, Silk 200–250, PETG/PCTG 220–275, ABS/ASA 230–280, TPU 200–250 °C | fiches Polymaker, Prusa, Bambu, BASF, Flashforge, All3DP + distribution des presets Orca |
| `bed_temp_*` (plateau en cours, PEI lisse/texturé) | PLA 35–75, PETG 45–90, ABS/ASA 80–115, TPU 25–65 °C | mêmes sources ; presets Orca tous dans la plage |

## Écarté (pas de consensus)

- Débit volumétrique max : dépend de la buse/hotend (PLA de 12 à 35 mm³/s selon les sources ; TPU AMS Bambu à 18).
- Rétraction TPU : « faible ou nulle » seulement en direct drive, et Orca ne dit pas le type d'extrudeur.
- Temps de couche minimal : 30 s, 15 s ou 1–3 s selon les sources.
- Hauteur de première couche en % de la buse : Prusa garde 0,2 mm pour toutes les buses, ce qui contredit le ratio.
- Vitesse du dessus, ordre des parois, couture en biseau : une seule source chiffrée ou avis partagés.
