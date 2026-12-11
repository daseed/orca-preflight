"""Textes de l'auto-test : en français si Orca est en français, sinon en anglais.

La langue est fixée une fois par processus : dans Orca par `maybe_start` (langue de l'app), dans le lanceur par
`main` (langue lue dans OrcaSlicer.conf, celui que l'Orca de test reçoit)."""
from __future__ import annotations

_lang = "fr"

T: dict[str, tuple[str, str]] = {
    # statuts et rapport
    "status_OK": ("OK", "OK"),
    "status_FAIL": ("ÉCHEC", "FAIL"),
    "status_CHECK": ("À VÉRIFIER", "TO CHECK"),
    "report_title": ("Auto-test Orca 2.5.3", "Orca 2.5.3 self-test"),
    "report_head": ("{title} — {n} cas : {ok} OK, {fail} ÉCHEC, {check} À VÉRIFIER",
                    "{title} — {n} cases: {ok} OK, {fail} FAIL, {check} TO CHECK"),
    "report_manual_count": (" (+ {n} manuel)", " (+ {n} manual)"),
    "report_manual": ("Manuel", "Manual"),
    "report_item": ("- {cid} ({model}) : {msgs}", "- {cid} ({model}): {msgs}"),
    "report_saved": ("Rapport : {path}", "Report: {path}"),
    "orca_open": ("OrcaSlicer est ouvert : fermez OrcaSlicer puis relancez (l'auto-test ne touche pas à votre session).",
                  "OrcaSlicer is open: close OrcaSlicer and run again (the self-test leaves your session alone)."),
    # verdict
    "same_number": ("{what} : {got} au lieu de {expected} (même nombre, forme différente)",
                    "{what}: {got} instead of {expected} (same number, different form)"),
    "differs": ("{what} : {got} au lieu de {expected}", "{what}: {got} instead of {expected}"),
    "no_change": ("« {rule} » ne propose pas de changer {key}", "“{rule}” does not offer to change {key}"),
    "current": ("« {rule} », {key} actuel", "“{rule}”, current {key}"),
    "proposed": ("« {rule} », {key} proposé", "“{rule}”, proposed {key}"),
    "finding_missing": ("constat « {rule} » absent", "finding “{rule}” missing"),
    "finding_many": ("« {rule} » produit {n} constats ({ids}) alors que le scénario en attend un",
                     "“{rule}” gives {n} findings ({ids}) where the scenario expects one"),
    "finding_unwanted": ("constat « {rule} » présent alors qu'il ne devrait pas",
                         "finding “{rule}” present although it should not be"),
    "finding_extra": ("constats en plus, non prévus par le scénario : {ids}",
                      "extra findings, not in the scenario: {ids}"),
    "apply_refused": ("application refusée : {text}", "apply refused: {text}"),
    "apply_warning": ("avertissement à l'application : {text}", "warning on apply: {text}"),
    "written": ("valeur écrite {target}.{key}", "written value {target}.{key}"),
    "in_orca": ("{why} — dans Orca : {how}", "{why} — in Orca: {how}"),
    # exécuteur (dans Orca)
    "start_error": ("erreur au démarrage : {exc}", "error at start: {exc}"),
    "runner_error": ("erreur de l'exécuteur : {exc}", "runner error: {exc}"),
    "nothing": ("rien", "nothing"),
    "how": ("ouvrir {model}, régler {sets}, puis Preflight › Vérifier au niveau {level} › Analyser",
            "open {model}, set {sets}, then Preflight › Check at level {level} › Analyze"),
    "how_apply": (", cocher le constat › Appliquer", ", tick the finding › Apply"),
    "selection_wrong": ("sélection non conforme : {wrong}", "wrong selection: {wrong}"),
    "selection_item": ("{what} « {got} » au lieu de « {want} »", "{what} “{got}” instead of “{want}”"),
    "preset_missing": ("preset absent ou non sélectionnable ({names}) : {exc}",
                       "preset missing or not selectable ({names}): {exc}"),
    "preset_missing_how": ("vérifier que ces presets existent, ou adapter le scénario",
                           "check that these presets exist, or adapt the scenario"),
    "step_timeout": ("étape « {step} » sans réponse en {s} s", "step “{step}” got no answer within {s} s"),
    "uncertain": ("état incertain après {cid} (étape « {step} » sans réponse) : cas non joué",
                  "uncertain state after {cid} (step “{step}” got no answer): case not run"),
    "orca_error": ("erreur venue d'Orca : {exc}", "error from Orca: {exc}"),
    "restore_failed": ("remise en état ratée après {cid} : {what}", "restore failed after {cid}: {what}"),
    "mismatch": ("{target}.{key} = {got} au lieu de {want}", "{target}.{key} = {got} instead of {want}"),
    "reread_differs": ("réglage relu différent après écriture : {bad}", "setting read back differs after write: {bad}"),
    "need_value": ("{key} = {got} au lieu de {want}", "{key} = {got} instead of {want}"),
    "need_missing": ("{key} absent du projet", "{key} missing from the project"),
    "precondition": ("précondition non tenue : {unmet} (cas non jugé)", "precondition not met: {unmet} (case not judged)"),
    "ctl_answered": ("le contrôleur a répondu « {cmd} » {msg}", "the controller answered “{cmd}” {msg}"),
    "analysis_lost": ("analyse introuvable après la réponse du contrôleur",
                      "analysis not found after the controller's answer"),
    "apply_missing": ("constat à appliquer absent ou sans correction automatique",
                      "finding to apply missing or without automatic correction"),
    "apply_answered": ("application : le contrôleur a répondu « {cmd} »", "apply: the controller answered “{cmd}”"),
    "scenario_invalid": ("scénario invalide, rien n'a été joué : {exc}", "invalid scenario, nothing was run: {exc}"),
    "step_select": ("sélection des presets", "preset selection"),
    "step_restore": ("remise en état", "restore"),
    "step_write": ("écriture des réglages", "writing settings"),
    "step_analyze": ("analyse", "analysis"),
    "step_apply": ("application", "apply"),
    "scenario": ("scénario", "scenario"),
    "scenario_invalid_model": ("scénario invalide", "invalid scenario"),
    "pump": ("Preflight : auto-test en cours…", "Preflight: self-test running…"),
    # fichiers de scénario
    "sc_list": ("{where} : liste attendue", "{where}: list expected"),
    "sc_str_list": ("{where} : liste de textes attendue", "{where}: list of strings expected"),
    "sc_object": ("{where} : objet attendu", "{where}: object expected"),
    "sc_target": ("{where} : cible inconnue {target} (process, printer, filament1…9)",
                  "{where}: unknown target {target} (process, printer, filament1…9)"),
    "sc_values_text": ("{where} : valeurs de {target} à donner en texte (ex. \"2\")",
                       "{where}: values of {target} must be strings (e.g. \"2\")"),
    "sc_texts": ("{where} : textes ou objets {{\"fr\": …, \"en\": …}} attendus",
                 "{where}: strings or {{\"fr\": …, \"en\": …}} objects expected"),
    "sc_needs_text": ("{where} : valeurs exigées à donner en texte", "{where}: required values must be strings"),
    "sc_rule_id": ("{where} : constat attendu sans rule_id", "{where}: expected finding without rule_id"),
    "sc_changes": ("{where} : changes doit être un objet clé → [actuelle, proposée]",
                   "{where}: changes must be an object key → [current, proposed]"),
    "sc_pair": ("{where} : changes[{key}] doit être [\"actuelle\", \"proposée\"]",
                "{where}: changes[{key}] must be [\"current\", \"proposed\"]"),
    "sc_no_id": ("cas n° {n} : id manquant", "case #{n}: id missing"),
    "sc_case": ("cas {cid}", "case {cid}"),
    "sc_level": ("{where} : niveau inconnu {level} (standard, hq, uhq)",
                 "{where}: unknown level {level} (standard, hq, uhq)"),
    "sc_expect": ("{where} : expect doit être un objet", "{where}: expect must be an object"),
    "sc_apply_unknown": ("{where} : apply cite {rules} absents de expect.present",
                         "{where}: apply names {rules}, missing from expect.present"),
    "sc_apply_written": ("{where} : apply exige expect_written (sinon une application sans effet serait OK)",
                         "{where}: apply requires expect_written (otherwise an apply with no effect would be OK)"),
    "sc_model": ("scénario : model manquant", "scenario: model missing"),
    "sc_presets": ("scénario : presets doit être un objet", "scenario: presets must be an object"),
    "sc_cases": ("scénario, cases", "scenario, cases"),
    "sc_dup": ("{where} : id en double", "{where}: duplicate id"),
    "sc_json": ("{file} : objet JSON attendu", "{file}: JSON object expected"),
    "sc_in_file": ("{file} : {exc}", "{file}: {exc}"),
    # lanceur
    "wait_idle": ("Orca bloqué (plus de battement), probablement sur un dialogue : voir la capture",
                  "Orca stuck (no more heartbeat), probably on a dialog: see the screenshot"),
    "wait_total": ("durée maximale dépassée, Orca semble bloqué : voir la capture",
                   "maximum duration exceeded, Orca seems stuck: see the screenshot"),
    "wait_exited": ("Orca s'est fermé avant la fin", "Orca closed before the end"),
    "wait_not_loaded": ("plugin non chargé par Orca (pas de signal « loaded » en 90 s)",
                        "plugin not loaded by Orca (no “loaded” signal within 90 s)"),
    "model_missing": ("modèle introuvable : {model} (test-models/ n'est pas versionné) : fichier non joué",
                      "model not found: {model} (test-models/ is not versioned): file not run"),
    "model_missing_how": ("remettre {model} puis relancer {file}", "put {model} back then run {file} again"),
    "orca_opened": ("OrcaSlicer a été ouvert pendant l'auto-test : fichier non joué",
                    "OrcaSlicer was opened during the self-test: file not run"),
    "orca_opened_how": ("fermer OrcaSlicer et relancer {file}", "close OrcaSlicer and run {file} again"),
    "other_instance": ("une autre instance d'OrcaSlicer tourne (pid {pids}) : le modèle a pu s'ouvrir ailleurs ; "
                       "elle n'a pas été fermée",
                       "another OrcaSlicer instance is running (pid {pids}): the model may have opened there; "
                       "it was not closed"),
    "other_instance_how": ("fermer cette instance à la main puis relancer", "close that instance by hand then run again"),
    "case_missing": ("cas absent du résultat d'Orca", "case missing from Orca's result"),
    "rerun": ("rejouer {file}", "run {file} again"),
    "rerun_watch": ("rejouer {file} et regarder la fenêtre d'Orca", "run {file} again and watch Orca's window"),
    "shot": (" ({name})", " ({name})"),
    "no_shot": (" (capture impossible : autoriser l'enregistrement de l'écran)",
                " (screenshot failed: allow screen recording)"),
    "unreadable": ("scénario illisible, rien n'a été joué : {exc}", "unreadable scenario, nothing was run: {exc}"),
    "fix_file": ("corriger {file}", "fix {file}"),
    "launcher_error": ("erreur du lanceur : {exc}", "launcher error: {exc}"),
}


def set_lang(orca_language: str | None) -> str:
    """Code de langue d'Orca (« fr », « fr_FR », « de »…) → « fr » ou « en »."""
    global _lang
    _lang = "fr" if (orca_language or "").lower().replace("-", "_").split("_")[0] == "fr" else "en"
    return _lang


def lang() -> str:
    return _lang


def tr(name: str, /, **fmt: object) -> str:
    fr, en = T[name]
    text = fr if _lang == "fr" else en
    return text.format(**fmt) if fmt else text
