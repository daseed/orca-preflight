# API plugin OrcaSlicer 2.5.3 : ce qui est vérifié

Source de vérité : code du tag `v2.5.3` (commit 40c05129), `src/slic3r/plugin/`. Le wiki est décalé
(décrit des API absentes en 2.5.3, ex. `orca.host.ui.show_dialog`).

## Vérifié en conditions réelles (spike, 2026-12-07)
- Transaction sur le preset Traitement actif depuis un thread non-UI :
  `tx = orca.host.preset.process.begin_update(); tx.set(key, "valeur sérialisée"); res = tx.commit()`
  → valeurs modifiées, non sauvegardées (affichées en orange). Tout ou rien.
- Onglet dans la barre du haut : capability `orca.pages.PagesPluginCapabilityBase`
  (`get_name`, `get_icon` → chemin absolu vers .svg/.png, `get_ui` → HTML, `on_message(str)`,
  `post_message(obj)`). `on_message` tourne sur le thread UI → lancer la transaction dans un
  `threading.Thread` (déclarer `orca.request_permissions(threading=True)`).
- Script (Accès rapide, barre Espace) : `orca.script.ScriptPluginCapabilityBase.execute()` tourne sur un
  worker ; fenêtre modale via `orca.host.ui.create_window(..., style=orca.host.ui.WINDOW_MODAL, on_submit=...)`
  + `window.orca.submit(obj)` côté JS.

## Signatures (lues dans le source)
- `orca.ExecutionResult.success(message="", data="")`, `.skipped(message="")`,
  `.failure(status: orca.PluginResult, message, data="")` (ex. `orca.PluginResult.RecoverableError`).
- `orca.host.preset.{process,printer}.begin_update(preset_name="")`, `.update(key, value)`.
- `orca.host.preset.filament.begin_update(slot_number, preset_name="")`, `.update(slot_number, key, value)`.
- `PresetUpdateResult`: `target_name, selection_changed, keys, dirty, shared_slots, slot_number`.
- Lecture : `orca.host.preset_bundle()` → `current_process_preset()`, `current_printer_preset()`,
  `current_filament_presets()`, `full_config_value(key)`; `Preset.name/is_system/is_user()/config_value(key)`.
- UI : `create_window(html, title, width, height, on_message, on_close, style, on_submit)`,
  `create_dock_panel(html, title, width, height, on_message, on_close, dock)`, `message(...)`,
  `push_notification(...)`.
- Logs : `print(..., file=sys.stderr)` → `<data_dir>/log/python_*.log` (stdout n'y apparaît pas).

## Limites
- Pas de bouton isolé dans la barre du haut : uniquement un onglet (Pages).
- Aucun hook pour bloquer une impression/un envoi (événements de cycle de vie = notifications).

## Modèle (lu dans le source, `PluginHostModel.cpp`, `PluginHostMesh.cpp`)
- `orca.host.model()` → `objects()`, `current_plate_index()` ; **pas d'appartenance objet ↔ plaque**.
- `ModelObject` : `name`, `instances()`, `volumes()`, `bounding_box()`, `min_z()/max_z()`,
  `config_keys()/config_value(key)` (réglages propres, lecture seule), `is_fdm_support_painted()`.
- `ModelInstance` : `is_printable()`, `matrix()` (numpy), `bounding_box()`, `is_left_handed()`.
- `ModelVolume` : `name`, `is_model_part()/is_modifier()/is_support_enforcer()/is_support_blocker()`,
  `extruder_id()`, `matrix()`, `mesh()`, `config_keys()/config_value(key)`.
- `TriangleMesh` : `vertices()`, `triangles()`, `face_normals()` (numpy), `bounding_box()`, `volume()`.
