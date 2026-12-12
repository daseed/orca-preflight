"""Orca Preflight : check-list d'avant-impression pour OrcaSlicer 2.5.3."""
import orca

from .capabilities import PreflightTab

__version__ = "0.1.5"


@orca.plugin
class PreflightPlugin(orca.base):
    def register_capabilities(self) -> None:
        orca.request_permissions(threading=True)   # analyse et transactions hors du thread UI
        orca.register_capability(PreflightTab)
