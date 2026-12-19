"""Peers: how one is addressed on input (`PeerRef`) and identified on output.

Parsing lives here rather than in the CLI because the daemon has to accept the
same vocabulary over the wire, and because "is this a channel id?" must have
exactly one answer in the codebase. Nothing here touches the network: a
`PeerRef` is a *syntactic* classification, resolution happens later against a
connected account.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Literal

from tlgr.models.base import Model

__all__ = [
    "NAME_PREFIX",
    "Chat",
    "Peer",
    "PeerKind",
    "PeerRef",
    "PeerRefKind",
    "PhoneNumberError",
    "Photo",
    "Rights",
    "User",
    "UserRef",
    "is_bare_username",
    "normalize_name",
    "parse_e164",
    "parse_message_link",
    "parse_peer_ref",
    "parse_user_ref",
]

PeerKind = Literal["user", "bot", "saved", "group", "supergroup", "channel", "unknown"]
PeerRefKind = Literal["id", "username", "phone", "link", "invite", "self", "saved", "name"]

# Telegram's own marking scheme, reproduced here so models/ stays Telethon-free.
_CHANNEL_MARK = -1000000000000
_MAX_USER_ID = 0x7FFFFFFFFFFFFFFF

_USERNAME_RE = re.compile(r"^[a-zA-Z0-9_]{4,32}$")
_PHONE_RE = re.compile(r"^\+?[0-9][0-9 \-()]{4,24}$")
# What a typed or pasted number may carry besides digits: spaces, dots,
# brackets, ASCII and Unicode dashes, and the invisible direction marks
# (LRM, RLM, ZWNJ, isolates) that numbers copied out of right-to-left text pick up.
_PHONE_SEPARATORS = re.compile(r"[\s.()\-‐-―−​-‏⁦-⁩]")
_DIGITS = str.maketrans(
    "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩",
    "01234567890123456789",
)
_INT_RE = re.compile(r"^-?\d+$")

#: Forces a reference to be read as a saved contact alias. Needed for a single
#: ASCII word such as `sara`, which is a username without it (DECISIONS,
#: 2026-11-27). Shell-safe, unlike a leading `~`, which zsh expands.
NAME_PREFIX = "name:"

#: Invisible characters a Persian keyboard or a copy/paste inserts: ZWNJ, ZWJ,
#: the two direction marks and a stray BOM. None of them changes the name.
_INVISIBLE = "\u200c\u200d\u200e\u200f\ufeff"
#: Arabic letter forms a Persian name is often typed with, to the Persian ones.
_ARABIC_TO_PERSIAN = {"\u064a": "\u06cc", "\u0649": "\u06cc", "\u0643": "\u06a9"}
#: Harakat, superscript alef, Quranic marks, and tatweel (U+0640).
_ARABIC_MARKS = re.compile(
    "[\u0640\u064b-\u065f\u0670\u06d6-\u06dc\u06df-\u06e4\u06e7\u06e8\u06ea-\u06ed]"
)
_NAME_TABLE = str.maketrans({**dict.fromkeys(_INVISIBLE, ""), **_ARABIC_TO_PERSIAN})


def normalize_name(text: str) -> str:
    """The lookup key for a contact alias: equal keys are the same wording.

    Unicode NFKC, casefold, ZWNJ/ZWJ and direction marks removed, Arabic ye
    and kaf mapped to the Persian letters, Arabic diacritics and tatweel
    dropped, whitespace collapsed. Deliberately no stemming and no fuzzy
    folding: two keys that differ by a letter are two different people until
    the user says otherwise.
    """
    folded = unicodedata.normalize("NFKC", text or "").casefold()
    folded = _ARABIC_MARKS.sub("", folded.translate(_NAME_TABLE))
    return " ".join(folded.split())


def _is_name_text(key: str) -> bool:
    return any(ch.isalnum() for ch in key)


class PeerRefError(ValueError):
    """A peer reference that cannot be parsed at all.

    Raised as a plain ValueError subclass so that `models/` keeps importing
    nothing from tlgr; `core.errors.classify` maps it to USAGE.
    """


class PeerRef(Model):
    """How a peer is *addressed* on input.

    `raw` is exactly what the user typed, kept so that an error message can
    quote it back; `kind` and `value` are the normalised form the resolver
    actually uses.
    """

    raw: str
    kind: PeerRefKind
    value: str | int


UserRef = PeerRef
"""Same shape, narrower parser (`parse_user_ref`): channel ids are refused."""


class Photo(Model):
    id: int
    has_video: bool = False
    stripped_thumb_b64: str | None = None
    dc_id: int | None = None


class Peer(Model):
    """How a peer is *identified* on output.

    `id` is always the marked id and `raw_id`/`kind` sit next to it, so no
    consumer ever has to parse the sign to learn what it is holding (COR-10).
    """

    id: int
    raw_id: int
    kind: PeerKind
    title: str = ""
    username: str | None = None
    usernames: list[str] = []
    is_self: bool = False


class User(Model):
    id: int
    raw_id: int
    kind: Literal["user", "bot"] = "user"
    first_name: str | None = None
    last_name: str | None = None
    title: str = ""
    username: str | None = None
    usernames: list[str] = []
    phone: str | None = None
    is_self: bool = False
    is_contact: bool = False
    is_mutual_contact: bool = False
    is_deleted: bool = False
    is_bot: bool = False
    is_verified: bool = False
    is_scam: bool = False
    is_fake: bool = False
    is_premium: bool = False
    is_support: bool = False
    is_blocked: bool | None = None
    restricted: bool = False
    restriction_reason: list[str] = []
    lang_code: str | None = None
    status: str | None = None
    status_expires: str | None = None
    last_seen: str | None = None
    stories_hidden: bool = False
    emoji_status_id: int | None = None
    photo: Photo | None = None
    # Full-profile fields: only populated when the op fetched users.getFullUser.
    bio: str | None = None
    birthday: str | None = None
    common_chats_count: int | None = None
    personal_channel_id: int | None = None
    business_hours: dict[str, Any] | None = None
    min: bool = False


class Rights(Model):
    """Flattened ChatAdminRights / ChatBannedRights.

    `True` means *allowed*, everywhere, including for banned rights. Telegram
    stores banned rights inverted (`send_messages=True` means "cannot send");
    normalising once here is the difference between one confusing field and a
    confusing field per caller.
    """

    change_info: bool | None = None
    post_messages: bool | None = None
    edit_messages: bool | None = None
    delete_messages: bool | None = None
    ban_users: bool | None = None
    invite_users: bool | None = None
    pin_messages: bool | None = None
    add_admins: bool | None = None
    manage_call: bool | None = None
    manage_topics: bool | None = None
    post_stories: bool | None = None
    edit_stories: bool | None = None
    delete_stories: bool | None = None
    manage_direct_messages: bool | None = None
    manage_ranks: bool | None = None
    anonymous: bool | None = None
    other: bool | None = None
    view_messages: bool | None = None
    send_messages: bool | None = None
    send_media: bool | None = None
    send_photos: bool | None = None
    send_videos: bool | None = None
    send_audios: bool | None = None
    send_voices: bool | None = None
    send_roundvideos: bool | None = None
    send_docs: bool | None = None
    send_stickers: bool | None = None
    send_gifs: bool | None = None
    send_games: bool | None = None
    send_inline: bool | None = None
    send_polls: bool | None = None
    send_plain: bool | None = None
    send_reactions: bool | None = None
    embed_links: bool | None = None
    edit_rank: bool | None = None
    until: str | None = None
    until_unix: int | None = None


class Chat(Model):
    id: int
    raw_id: int
    kind: PeerKind
    title: str = ""
    username: str | None = None
    usernames: list[str] = []
    is_creator: bool = False
    is_admin: bool = False
    is_broadcast: bool = False
    is_forum: bool = False
    is_gigagroup: bool = False
    is_verified: bool = False
    is_scam: bool = False
    is_fake: bool = False
    is_restricted: bool = False
    noforwards: bool = False
    join_to_send: bool | None = None
    join_request: bool | None = None
    signatures: bool | None = None
    slowmode_seconds: int | None = None
    slowmode_next_send: str | None = None
    participants_count: int | None = None
    online_count: int | None = None
    photo: Photo | None = None
    date: str | None = None
    left: bool = False
    # Full-chat fields: only from channels.getFullChannel / messages.getFullChat.
    about: str | None = None
    pinned_message_id: int | None = None
    linked_chat_id: int | None = None
    migrated_from_chat_id: int | None = None
    available_reactions: list[str] | None = None
    default_rights: Rights | None = None
    my_rights: Rights | None = None
    ttl_period: int | None = None
    stats_dc: int | None = None
    can_view_participants: bool | None = None
    hidden_prehistory: bool | None = None
    antispam: bool | None = None


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------


def _strip_scheme(text: str) -> str | None:
    """Return the path/query part of a t.me or tg:// reference, else None."""
    low = text.lower()
    for prefix in ("https://", "http://"):
        if low.startswith(prefix):
            text = text[len(prefix) :]
            low = text.lower()
    if low.startswith("tg://"):
        return text[len("tg://") :]
    for host in ("t.me/", "telegram.me/", "telegram.dog/"):
        if low.startswith(host):
            return text[len(host) :]
    return None


def _query_value(query: str, key: str) -> str | None:
    for part in query.split("&"):
        name, _, value = part.partition("=")
        if name.lower() == key:
            return value
    return None


def _parse_link(rest: str, raw: str) -> PeerRef:
    """Classify the part of a t.me/tg:// reference after the host."""
    head, _, query = rest.partition("?")
    head = head.strip("/")

    # tg://resolve?domain=x  /  tg://join?invite=hash
    if query and head.lower() in ("resolve", "join", "privatepost", "openmessage"):
        verb = head.lower()
        if verb == "resolve":
            domain = _query_value(query, "domain")
            if domain:
                return PeerRef(raw=raw, kind="username", value=domain.lower())
        elif verb == "join":
            invite = _query_value(query, "invite")
            if invite:
                return PeerRef(raw=raw, kind="invite", value=invite)
        elif verb == "privatepost":
            channel = _query_value(query, "channel")
            if channel and _INT_RE.match(channel):
                return PeerRef(raw=raw, kind="id", value=_mark_channel(int(channel)))
        elif verb == "openmessage":
            user = _query_value(query, "user_id")
            if user and _INT_RE.match(user):
                return PeerRef(raw=raw, kind="id", value=int(user))
        return PeerRef(raw=raw, kind="link", value=rest)

    segments = [s for s in head.split("/") if s]
    if not segments:
        raise PeerRefError(f"{raw!r} is not a usable Telegram reference")

    first = segments[0]
    if first.startswith("+") or first.lower() == "joinchat":
        # t.me/+AbCdEf  and the older t.me/joinchat/AbCdEf
        invite = first[1:] if first.startswith("+") else (segments[1] if len(segments) > 1 else "")
        if not invite:
            raise PeerRefError(f"{raw!r} has no invite hash")
        # A `+` followed by digits only is a phone link, not an invite hash.
        if first.startswith("+") and invite.isdigit():
            return PeerRef(raw=raw, kind="phone", value="+" + invite)
        return PeerRef(raw=raw, kind="invite", value=invite)

    if first.lower() == "c" and len(segments) > 1 and _INT_RE.match(segments[1]):
        # t.me/c/<internal channel id>/<message id>
        return PeerRef(raw=raw, kind="id", value=_mark_channel(int(segments[1])))

    if first.lower() == "s" and len(segments) > 1:
        first = segments[1]  # t.me/s/<username> is the preview view of a channel

    if _USERNAME_RE.match(first):
        return PeerRef(raw=raw, kind="username", value=first.lower())

    return PeerRef(raw=raw, kind="link", value=rest)


def _mark_channel(raw_id: int) -> int:
    """Turn an unmarked channel id into the marked form Telegram links use."""
    return _CHANNEL_MARK - abs(raw_id) if raw_id > 0 else raw_id


class PhoneNumberError(PeerRefError):
    """A typed phone number that is not in international (E.164) form."""


def parse_e164(text: str) -> str:
    """A phone number a person typed, as `+<country code><number>`, or an error.

    Strict on purpose. A number with no `+` has no country code, and adding
    one by prefixing `+` to the digits picks a country by accident: an
    Iranian `912 345 6789` typed without its trunk 0 becomes +91 (India), a
    US `212 555 1234` becomes +212 (Morocco), and the lookup or import then
    reaches a stranger. So only the international form is accepted: a
    leading `+`, a country code that does not start with 0, 7 to 15 digits
    in all. Spaces, dots, dashes and brackets are ignored, and Persian or
    Arabic-Indic digits count as digits. Local forms (`0912...`, `00 98...`,
    `8 999...`) are refused with a message saying how to write them.

    Phones the *server* returns come without a `+` and are always
    international; they do not go through here.
    """
    raw = (text or "").strip()
    if not raw:
        raise PhoneNumberError("a phone number is required")
    cleaned = _PHONE_SEPARATORS.sub("", raw.translate(_DIGITS))
    plus = cleaned.startswith("+")
    digits = cleaned[1:] if plus else cleaned
    if not digits.isascii() or not digits.isdigit():
        raise PhoneNumberError(f"{raw!r} is not a phone number")
    if not plus:
        if digits.startswith("00") and len(digits) > 2:
            raise PhoneNumberError(
                f"{raw!r} starts with the 00 international prefix; write it with a "
                f"leading + instead, for example +{digits[2:]}"
            )
        if digits.startswith("0"):
            raise PhoneNumberError(
                f"{raw!r} is a local number; drop the leading 0 and add the country "
                "code with a leading +, for example +98 912 345 6789 for Iran"
            )
        raise PhoneNumberError(
            f"{raw!r} has no country code; write it in international form with a "
            "leading + and the country code, for example +98 912 345 6789 or "
            "+1 212 555 1234 (local forms such as 8 999 ... are not guessed at)"
        )
    if digits.startswith("0"):
        raise PhoneNumberError(
            f"{raw!r}: a country code never starts with 0; if this is a local "
            "number, drop the 0 and put the country code after the +"
        )
    if not 7 <= len(digits) <= 15:
        raise PhoneNumberError(
            f"{raw!r} has {len(digits)} digits; an international number has 7 to 15, "
            "country code included"
        )
    return "+" + digits


def parse_peer_ref(text: str) -> PeerRef:
    """Classify a chat/user reference. Syntax only — nothing is resolved here.

    Accepts `@username`, a marked or raw id (including the `-100…` channel
    form, and negative ids that need a `--` separator on the command line),
    `+phone`, `me`/`saved`, and t.me / tg:// links and invites. Anything else
    with a letter in it is a contact alias (`kind="name"`, `value` the
    normalized key); `name:<text>` forces that reading.
    """
    raw = text.strip()
    if not raw:
        raise PeerRefError("empty peer reference")

    low = raw.lower()
    if low in ("me", "self"):
        return PeerRef(raw=raw, kind="self", value="me")
    if low in ("saved", "savedmessages", "saved_messages"):
        return PeerRef(raw=raw, kind="saved", value="saved")

    link_rest = _strip_scheme(raw)
    if link_rest is not None:
        return _parse_link(link_rest, raw)

    if raw.startswith("@"):
        name = raw[1:]
        if not _USERNAME_RE.match(name):
            raise PeerRefError(f"{raw!r} is not a valid username")
        return PeerRef(raw=raw, kind="username", value=name.lower())

    if _INT_RE.match(raw):
        value = int(raw)
        if value == 0:
            raise PeerRefError("0 is not a peer id")
        return PeerRef(raw=raw, kind="id", value=value)

    if raw.startswith("+") and _PHONE_RE.match(raw):
        return PeerRef(raw=raw, kind="phone", value=parse_e164(raw))

    if _USERNAME_RE.match(raw):
        # A bare username is accepted because half the world types it that way.
        return PeerRef(raw=raw, kind="username", value=raw.lower())

    return _parse_name(raw)


def _parse_name(raw: str) -> PeerRef:
    """Free text that is no other kind of reference: a saved contact alias.

    Only reached once every handle form has failed, so a bare ASCII word that
    is a valid username stays a username; `name:` forces this branch. Text
    that is clearly a malformed handle (`@x`, `+abc`, a URL) is still a parse
    error rather than a name nobody could have saved.
    """
    explicit = raw[: len(NAME_PREFIX)].lower() == NAME_PREFIX
    text = raw[len(NAME_PREFIX) :] if explicit else raw
    if not explicit and (raw.startswith(("@", "+")) or "://" in raw):
        raise PeerRefError(f"{raw!r} is not a chat, user, id, phone or link")
    key = normalize_name(text)
    if not _is_name_text(key):
        if explicit:
            raise PeerRefError(f"{raw!r} names no contact alias")
        raise PeerRefError(f"{raw!r} is not a chat, user, id, phone, link or contact alias")
    return PeerRef(raw=raw, kind="name", value=key)


def is_bare_username(ref: PeerRef) -> bool:
    """True when *ref* is a username typed without `@` or a link.

    The one spelling that could also be meant as a contact alias, which is
    why the resolver checks it against the alias store before resolving it.
    """
    return ref.kind == "username" and bool(_USERNAME_RE.match(ref.raw.strip()))


def parse_user_ref(text: str) -> PeerRef:
    """`parse_peer_ref` restricted to things that can name a user.

    A channel or group id here is almost always a copy/paste mistake, and
    saying so is more useful than letting the resolver fail with
    PEER_ID_INVALID three layers later.
    """
    ref = parse_peer_ref(text)
    if ref.kind == "id" and isinstance(ref.value, int) and ref.value < 0:
        raise PeerRefError(
            f"{ref.raw!r} is a group or channel id; this argument wants a user "
            "(@username, numeric user id, +phone or 'me')"
        )
    if ref.kind == "invite":
        raise PeerRefError(f"{ref.raw!r} is a chat invite link; this argument wants a user")
    return ref


def parse_message_link(text: str) -> tuple[PeerRef, int] | None:
    """Split a t.me message link into its chat and message id, or None.

    This is what lets a `<chat> <msg-id>` pair be given as a single pasted
    link anywhere in the CLI (STYLE §2).
    """
    rest = _strip_scheme(text.strip())
    if rest is None:
        return None
    head, _, query = rest.partition("?")
    segments = [s for s in head.strip("/").split("/") if s]

    if head.lower().strip("/") == "privatepost" and query:
        channel = _query_value(query, "channel")
        post = _query_value(query, "post")
        if channel and post and _INT_RE.match(channel) and _INT_RE.match(post):
            return PeerRef(raw=text, kind="id", value=_mark_channel(int(channel))), int(post)
        return None

    if len(segments) >= 3 and segments[0].lower() == "c" and _INT_RE.match(segments[1]):
        if _INT_RE.match(segments[2]):
            ref = PeerRef(raw=text, kind="id", value=_mark_channel(int(segments[1])))
            return ref, int(segments[2])
        return None

    if len(segments) >= 2 and _USERNAME_RE.match(segments[0]) and _INT_RE.match(segments[1]):
        return PeerRef(raw=text, kind="username", value=segments[0].lower()), int(segments[1])

    return None
