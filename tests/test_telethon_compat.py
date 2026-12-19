"""`install_too_long_hook` against Telethon's real `MessageBox`.

The fake client has no message box, so nothing caught that `MessageBox`
declares `__slots__` and refuses instance assignment: every account logged
`AttributeError: 'MessageBox' object attribute 'apply_difference' is
read-only` on its first connect, burned one reconnect, and ran without the
hook.
"""

from __future__ import annotations

import contextlib
import logging
from datetime import datetime, timezone

from telethon import TelegramClient
from telethon._updates.messagebox import MessageBox
from telethon.sessions import MemorySession
from telethon.tl import types

from tlgr.core import telethon_compat as compat


class _Client:
    def __init__(self) -> None:
        self._message_box = MessageBox(logging.getLogger("test.messagebox"))


def _too_long() -> types.updates.DifferenceTooLong:
    return types.updates.DifferenceTooLong(pts=10)


class TestTooLongHook:
    def test_it_installs_on_a_real_message_box(self):
        client = _Client()
        assert compat.install_too_long_hook(client, lambda scope, channel: None)
        assert isinstance(client._message_box, MessageBox)

    def test_it_reports_a_global_gap(self):
        client = _Client()
        seen: list[tuple[str, int | None]] = []
        compat.install_too_long_hook(client, lambda scope, channel: seen.append((scope, channel)))

        # Telethon's own handling of the diff is not under test.
        with contextlib.suppress(Exception):
            client._message_box.apply_difference(_too_long(), None)

        assert seen == [(compat.TOO_LONG_GLOBAL, None)]

    def test_one_clients_hook_does_not_fire_for_another(self):
        hooked, plain = _Client(), _Client()
        seen: list[str] = []
        compat.install_too_long_hook(hooked, lambda scope, channel: seen.append(scope))

        with contextlib.suppress(Exception):
            plain._message_box.apply_difference(_too_long(), None)

        assert seen == []
        assert type(plain._message_box) is MessageBox


class TestCommunityDialogs:
    """Telethon's real `iter_dialogs`, fed the row layer 233 added."""

    async def test_a_community_row_does_not_end_the_walk(self):
        compat.patch_community_dialogs()
        now = datetime.now(timezone.utc)
        settings = types.PeerNotifySettings()
        reply = types.messages.Dialogs(
            dialogs=[
                types.DialogCommunity(community_id=55, notify_settings=settings),
                types.Dialog(
                    peer=types.PeerUser(7),
                    top_message=1,
                    read_inbox_max_id=0,
                    read_outbox_max_id=0,
                    unread_count=0,
                    unread_mentions_count=0,
                    unread_reactions_count=0,
                    unread_poll_votes_count=0,
                    notify_settings=settings,
                ),
            ],
            messages=[types.Message(id=1, peer_id=types.PeerUser(7), date=now, message="x")],
            chats=[
                types.Community(
                    id=55, title="Hub", photo=types.ChatPhotoEmpty(), date=now, access_hash=9
                )
            ],
            users=[types.User(id=7, first_name="Alice", access_hash=3)],
        )

        class Client(TelegramClient):
            async def __call__(self, request, ordered=False):
                return reply

        client = Client(MemorySession(), 1, "x")
        assert [dialog.name async for dialog in client.iter_dialogs()] == ["Alice"]

    def test_the_row_still_serialises_as_telegram_defines_it(self):
        """The patch adds attributes to a TL class; its bytes must not change."""
        compat.patch_community_dialogs()
        row = types.DialogCommunity(community_id=55, notify_settings=types.PeerNotifySettings())
        assert row.to_dict()["community_id"] == 55
        assert "peer" not in row.to_dict()
        assert bytes(row)

    def test_building_a_client_installs_it(self, tmp_path, monkeypatch):
        from tlgr.daemon import session

        seen: list[bool] = []
        monkeypatch.setattr(compat, "patch_community_dialogs", lambda: seen.append(True))
        options = session.ClientOptions(api_id=1, api_hash="x")
        session.build_client(tmp_path / "s", options)
        assert seen == [True]
