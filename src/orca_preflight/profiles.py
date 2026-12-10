"""Choix du profil de vérification d'un filament, uniquement à partir du filament sélectionné dans Orca."""
from __future__ import annotations

from .rules.loader import Profile, RuleSet
from .types import FilamentSlot

WEIGHTS = {"name_contains": 4, "vendor": 2, "filament_type": 1}


def _satisfied(crit: str, wanted: list[str], slot: FilamentSlot) -> bool:
    wanted_l = [w.lower() for w in wanted]
    if crit == "filament_type":
        return (slot.filament_type or "").lower() in wanted_l
    if crit == "vendor":
        return (slot.vendor or "").lower() in wanted_l
    names = [n.lower() for n in slot.chain_names]
    return any(w in n for w in wanted_l for n in names)


def specificity(profile: Profile) -> int:
    return sum(w for k, w in WEIGHTS.items() if profile.match.get(k))


def select_profile(slot: FilamentSlot, ruleset: RuleSet) -> Profile:
    best: Profile | None = None
    for pid in sorted(ruleset.profiles):
        p = ruleset.profiles[pid]
        crits = [(k, v) for k, v in p.match.items() if v]
        if not all(_satisfied(k, v, slot) for k, v in crits):
            continue
        if best is None or specificity(p) > specificity(best):
            best = p
    return best if best is not None else ruleset.profiles["default"]
