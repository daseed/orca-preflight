"""Orca Preflight : check-list d'avant-impression pour OrcaSlicer 2.5.3."""
import orca

from .capabilities import PreflightQuick, PreflightTab

__version__ = "0.1.0"


@orca.plugin
class PreflightPlugin(orca.base):
    def register_capabilities(self):
        orca.request_permissions(threading=True)   # analyse et transactions hors du thread UI
        orca.register_capability(PreflightTab)
        orca.register_capability(PreflightQuick)
