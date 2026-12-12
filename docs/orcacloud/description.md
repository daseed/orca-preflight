**A preflight checklist for your prints.** Orca Preflight reviews your settings before you slice, against the quality level you are aiming for, the model on the plate and the loaded filament. It is written with beginners in mind: every finding explains *why*, not just *what*.

## How it works

1. Open the **Preflight** tab in the top bar (or press **Space** and pick "Preflight").
2. Choose a quality level: **Standard**, **HQ** or **UHQ**, then click **Analyze**.
3. Each finding shows the current value, a proposed value and a one-line reason. Untick what you want to keep.
4. Click **Apply selection**. Changes stay **unsaved** (orange in Orca): you can review, keep or discard them.

## What it checks

- **The model**: overhangs without supports (support enforcers and painted supports are taken into account), small bed contact or tall slender parts without a brim, large flat top surfaces without ironing (UHQ).
- **Per-level ranges**: layer height relative to the nozzle, wall speeds and acceleration, ironing, part cooling, number of walls, top and bottom solid layers, first layer speed, seam position, nozzle and bed temperatures (smooth or textured PEI).
- **Per filament**: PLA, PLA Silk, PETG, ABS/ASA, TPU, or a default profile. Proposals never exceed the machine limits of your printer preset.
- **Drift from the original preset**: values far from the system preset are reported, for information only.
- **Only what prints the part counts**: a support or support interface filament does not constrain Process settings, except those of Orca's Support tab.

The ranges are editable in the **Rules** sub-tab, where you can also **add your own checks** on any Process or Filament setting, for the filament types you choose (marked **Custom**).

## Good to know

- Requires OrcaSlicer 2.5.3 or later. Tested on macOS; it is pure Python and should also run on Windows and Linux, but has not been tested there yet. On first load, Orca asks for the **threads** permission (the analysis runs in the background so the interface stays responsive). The plugin makes no network access.
- Available in 17 languages; setting names match your Orca's own translation.
- Open source, AGPL-3.0.
