"""Two surfaces tlgr reserves but does not implement yet, said the same way.

Communities and the `ephemeral.*` welcome messages arrived in MTProto layer
229. The pinned Telethon has had their request classes since 1.46, so what is
missing is tlgr's side. The commands are registered anyway and refuse with
`NOT_SUPPORTED` (exit 13: "tlgr cannot do this", not "the operation failed",
§7.3), because a command that is absent teaches an agent nothing while a
command that refuses with a reason teaches it exactly what is missing.
"""

from __future__ import annotations

from tlgr.core.errors import NotSupportedError

__all__ = ["community_gap", "welcome_gap"]


def _refuse(command: str, methods: str, feature: str) -> None:
    raise NotSupportedError(
        f"{command} is not implemented yet. Telegram answers it with {methods}, which "
        f"tlgr does not call; nothing was sent. The {feature} commands are reserved, so "
        "their names and flags will not change when they start working"
    )


def community_gap(command: str, methods: str) -> None:
    """Refuse a `communities.*` command."""
    _refuse(command, methods, "Community")


def welcome_gap(command: str, methods: str) -> None:
    """Refuse an `ephemeral.*` welcome-message command."""
    _refuse(command, methods, "welcome-message")
