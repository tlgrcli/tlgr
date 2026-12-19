"""Comment action: comment under the channel post that triggered the job.

A comment is not a reply in the channel. When a channel has a linked
discussion group, Telegram copies every post into that group, and the post's
comments are the thread under the copy. Replying in the channel itself is
refused for a subscriber (CHAT_WRITE_FORBIDDEN) and publishes a new post for
an admin, so `reply` can never do this. The action:

1. asks where the post's comments live (`message.thread.get`, which is
   `messages.getDiscussionMessage`): the group, and the copy's id there;
2. shows "typing..." in that thread, for as long as `reply` would;
3. sends the text to the group as a reply to the copy.

The group has to be known before the send, not after: the scheduler tells
tlgr's own messages from yours by what it recorded sending in a chat, and a
comment echoed back from a group nothing was recorded for would read as a
manual takeover there.

Telegram makes the copy after the post goes out, so a job that is quick
enough asks for a thread that does not exist yet. The action therefore starts
a few seconds late, and while the post is under a minute old "no thread" means
"ask again". After that it is an error: the channel has no discussion group,
or comments are off for that post.

All of it runs as one step, unlike `reply`, because nothing is kept between
attempts: a retry looks the thread up again, so it cannot answer a copy that
has been deleted since. The comment queue waits out the typing, which its
spacing (`DEFAULT_PACING`) covers anyway.

The account does not have to be in the group, unless the group requires it
(CHAT_GUEST_SEND_FORBIDDEN, counted as an error). The action never joins a
group and never pays Stars to comment.
"""

from __future__ import annotations

import logging
import random
from typing import Any

from tlgr.actions import register_action
from tlgr.actions.base import MessageFacts, Outcome, Runtime
from tlgr.actions.reply import Reply
from tlgr.core.errors import classify
from tlgr.processors import ProcessorChain

log = logging.getLogger("tlgr.actions.comment")

#: Head start given to Telegram to copy the post into the discussion group.
COPY_DELAY_S = 5.0
#: How long after the post arrived a missing thread may still turn up.
COPY_GRACE_S = 60.0
COPY_RETRY_S = 10.0


@register_action("comment")
class Comment(Reply):
    """`reply`'s config, expiry and takeover rules; a different destination."""

    name = "comment"
    #: The official apps open an album's comments from its first message.
    album_to_caption = False

    def plan(
        self,
        facts: MessageFacts,
        params: dict[str, Any],
        chain: ProcessorChain | None,
        rng: random.Random,
    ) -> list[dict[str, Any]]:
        if facts.peer != "channel" or facts.service:
            return []
        return super().plan(facts, params, chain, rng)

    def extra_delay(self, facts: MessageFacts, params: dict[str, Any]) -> float:
        return COPY_DELAY_S

    async def execute(self, items: list[Any], rt: Runtime) -> Outcome:
        item = items[0]
        payload = item.payload
        try:
            thread = await rt.op(
                "message.thread.get", {"chat": str(item.chat_id), "msg_id": item.msg_id}
            )
        except Exception as exc:
            young = rt.now() - item.received_at < COPY_GRACE_S
            if young and classify(exc).code == "NOT_FOUND":
                return Outcome(status="later", due_at=rt.now() + COPY_RETRY_S)
            raise
        group, root = int(thread["discussion_chat_id"]), int(thread["root_id"])
        if payload.get("typing"):
            try:
                await rt.op(
                    "chat.typing",
                    {"chat": str(group), "topic": root, "duration": payload["typing_s"]},
                )
            except Exception as exc:
                # Only an indicator. If the group refuses the account, the
                # send below says so, and that is the error worth counting.
                log.debug("typing in %s failed: %s", group, exc)
        rt.begin_send(group)
        result = await rt.op(
            "message.send",
            {"chat": str(group), "text": payload["text"], "reply_to": root, "parse": "md"},
        )
        sent = (result or {}).get("id")
        if sent:
            rt.note_sent(group, [int(sent)])
        return Outcome()

    def describe(self, items: list[Any]) -> str:
        item = items[0]
        return f"comment on post {item.msg_id} in {item.chat_id}: {item.payload.get('text')!r}"
