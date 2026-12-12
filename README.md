# Orca Preflight

A preflight checklist for your prints, as an OrcaSlicer plugin (OrcaSlicer ≥ 2.5.3). Tested on macOS; it is pure Python
and should also run on Windows and Linux, but has not been tested there yet.

> Version 0.2.0 · [Français](README.fr.md)

## Why

It is easy to forget a speed, ironing or supports, and only notice after a failed print.
Preflight reviews your settings before you slice, against the quality level you are aiming for,
the model on the plate and the loaded filament. It is written with beginners in mind: every finding
explains *why*, not just *what*.

- Pick a quality level: **Standard**, **HQ** or **UHQ**.
- Preflight lists the inconsistencies, each with its current value, a proposed value and a one-line reason.
- Tick the fixes you want and apply them in one click.
- Changes stay **unsaved** (orange in Orca): you can review, keep or discard them.

## What it checks

- **The model**
  - overhangs without supports (support enforcers and painted supports are taken into account);
  - small bed contact area or tall, slender part without a brim;
  - large flat top surface without ironing (UHQ).
- **Per-level ranges**
  - layer height (relative to the nozzle), outer/inner wall speeds, outer wall acceleration,
    ironing, part cooling;
  - number of walls, top and bottom solid layers (Orca's minimum shell thickness is taken into account),
    first layer speed, random seam (HQ, UHQ);
  - nozzle temperature, and bed temperature for the plate in use (smooth or textured PEI);
  - ranges depend on the filament selected in Orca: PLA, PLA Silk, PETG, ABS/ASA, TPU, or a default profile;
  - for a Process setting, only the filaments that print the part count (its walls): a support or support interface
    filament is ignored, except for settings of Orca's Support tab, which follow the dedicated support filament;
  - proposals never exceed the machine limits read from the Printer preset.
- **Drift from the original preset**
  - a value far from the system preset it inherits from is reported, for information only.
- **Your own custom rules**: any Process or Filament setting you add yourself (see Usage).

Findings are grouped by severity:

- **Blocking** and **Advised**: ticked by default.
- **Info**: unticked, collapsed.

## Installation

1. Download `orca_preflight-<version>-py3-none-any.whl`.
2. Put it, alone, in an `orca-preflight/` folder inside the `orca_plugins/` folder of OrcaSlicer's data directory
   (macOS: `~/Library/Application Support/OrcaSlicer/orca_plugins/orca-preflight/`).
3. Restart OrcaSlicer and grant the **threads** permission.

Requires `numpy`: the plugin declares it, so Orca installs it on first load. Without it, only the model analysis is disabled.

## Usage

Open the **Preflight** tab in the top bar, or press **Space** (Quick access) and pick "Preflight".

**Check** sub-tab:

1. Choose the quality level (remembered between sessions).
2. Click **Analyze**.
3. Review the findings; untick what you want to keep as is.
4. Click **Apply selection**. The analysis runs again to show the updated state.

**Rules** sub-tab:

- Browse each check profile and the ranges it uses per level, including inherited values.
- Edit ranges, severity or turn a rule off, then **Save**.
- **Reset** restores one rule, **Reset profile** the whole profile.
- **+ Add a setting** adds your own check on any Process or Filament setting not checked yet: pick Orca's tab,
  then the setting, tick at least one filament type, then enter a minimum and/or maximum (numbers) or an
  expected value / a value to avoid (lists, yes/no). Custom rules carry a **Custom** badge: they are yours, not
  validated against sources. **Delete** removes one for every filament type.
- If a later version of the plugin checks a setting you had added yourself, the built-in rule takes over and
  your rule is put on standby: a banner warns you in both sub-tabs; **Reactivate** or **Delete** it, or
  **Got it** to leave it on standby.
- Your changes are stored separately and survive plugin updates.

Good to know:

- The Printer preset is read, never modified.
- If you change a preset or the plate after an analysis, Preflight asks you to run it again before applying.
- Only one filament preset is changed per apply: save it (disk icon in Filament), re-run the analysis, then apply the next one.
- A setting overridden on an object can't be changed by the plugin: the finding tells you to fix it in the object's settings.
- All printable objects of the project are analyzed (the API does not expose plates); each model finding names its object.
- The interface follows Orca's language: 17 translated languages; setting names always match your Orca (23 languages), other texts fall back to English.

## Development

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv run --python 3.12 --with-requirements requirements-dev.txt pytest -q   # tests (fake orca module)
bash scripts/dev_install.sh                                               # build + install (macOS), then restart Orca
uv run --python 3.12 --with-requirements requirements-dev.txt python scripts/page_preview.py /tmp/p.html rules
                                                                          # preview the page outside Orca
```

| Path | Role |
|---|---|
| `src/orca_preflight/snapshot.py` | reads presets and model through the Orca API |
| `src/orca_preflight/checks/` | the three check layers (model, ranges, preset drift) |
| `src/orca_preflight/engine.py` | orchestration, deduplication, sorting |
| `src/orca_preflight/apply.py` | applies fixes through preset transactions |
| `src/orca_preflight/controller.py` | page ⇄ Python message protocol |
| `src/orca_preflight/ui/` | the tab's HTML page |
| `src/orca_preflight/rules/` | rules as JSON (schema: `rules/schema.json`) |
| `src/orca_preflight/languages/` | texts, one file per language; `orca/` is generated from Orca |

### Self-test in Orca (macOS)

`uv run --python 3.12 python scripts/orca_selftest.py [scenario.json …]` plays the scenarios of
`tests/orca_selftest/scenarios/` in the real OrcaSlicer 2.5.3, on a throwaway copy of your Orca data folder (your
presets and settings are never touched). Close OrcaSlicer first. Each case is **OK**, **FAIL** or
**TO CHECK** (the test could not conclude, look in Orca), plus the manual checks. The report is in French when Orca
is in French, in English otherwise; it goes to
`selftest-reports/<timestamp>/` (git-ignored). Exit code: 0 all OK, 1 a failure, 2 only items to check, 3 Orca already open. The test code
(`src/orca_preflight/selftest/`) is excluded from the released wheel.

## Contributing rules

Check profiles are JSON files in `src/orca_preflight/rules/data/filaments/`:

- `match` picks the profile from the filament selected in Orca: `filament_type`, `vendor`,
  `name_contains` (the most specific profile wins).
- `extends` inherits from another profile; only overridden rules are written.
- Each rule gives, per level, a `min`/`max` range (or `avoid`/`propose` for an enum), a severity,
  and texts explaining the *why*, written in `languages/<code>.json` under `rules.<profile>.<rule>`.

Model rules live in `rules/data/model.json` and point to a named Python detector.

`tests/test_rules_data.py` validates every file against the schema. Send your values, with their
rationale, as a pull request.

## Translating Orca Preflight

Translated: English, French, German, Spanish, Italian, Portuguese (Brazil), Dutch, Polish, Russian,
Ukrainian, Czech, Swedish, Turkish, Japanese, Chinese (Simplified and Traditional), Korean.
Waiting for a translator: Catalan, Hungarian, Vietnamese, Basque, Lithuanian, Thai. In those
languages Preflight shows its texts in English, but setting names already match your Orca.

To add or improve a language:

1. Copy `src/orca_preflight/languages/en.json` to `<code>.json`, using Orca's code (`hu`, `pt_BR`…).
2. Translate every value; keep the `{variables}` as they are.
3. Use the words your Orca uses (brim, ironing, wall, support…): the setting names in
   `languages/orca/<code>.json` come straight from Orca's own translation.
4. Set `meta.label_separator` (": " in most languages, " : " in French).
5. Run the tests: they check that no text or variable is missing. Then open a pull request.

`languages/orca/` is generated, do not edit it: `python scripts/extract_orca_labels.py <Orca source>`
(OrcaSlicer at the matching tag) rebuilds it.

## License

Copyright © 2026 Pierre-emmanuel Legrain. Released under the [GNU Affero General Public License v3.0](LICENSE).
Setting names and their translations in `src/orca_preflight/languages/orca/` come from OrcaSlicer (AGPL-3.0).
