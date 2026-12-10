"""Faux `orca.pages` : base des onglets de plugin."""
from __future__ import annotations

from typing import Any


class PagesPluginCapabilityBase:
    def __init__(self) -> None:
        self.posted: list[Any] = []

    def post_message(self, data: Any) -> None:
        self.posted.append(data)
