"""Hook hatch : ajoute le paquet d'auto-test au wheel quand ORCA_PREFLIGHT_SELFTEST=1 (wheel de test seulement)."""
from __future__ import annotations

import os
from typing import Any

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class SelftestHook(BuildHookInterface):  # type: ignore[type-arg]
    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        if os.environ.get("ORCA_PREFLIGHT_SELFTEST") == "1":
            build_data["force_include"]["src/orca_preflight/selftest"] = "orca_preflight/selftest"
