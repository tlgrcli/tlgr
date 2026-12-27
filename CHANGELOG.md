# Changelog

All notable changes to tlgr are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); the project follows
semantic versioning at the CLI surface, which means the JSON shapes and exit
codes documented in `AGENT.md` are the public API.

## [Unreleased]

### Added

- **Save your app credentials once: `tlgr auth api set`.** Every login needs
  an `api_id`/`api_hash` from my.telegram.org, and tlgr used to ask for them
  again for every account you added. Now you register one app, save it, and
  every later `auth send-code`, `auth qr`, `account add` and `account import`
  uses it without `--api-id`:

  ```bash
  tlgr auth api set          # at a terminal: walks you through my.telegram.org, hides the hash
  tlgr auth api set 1234567 --api-hash-env TLGR_API_HASH   # scripted
  tlgr auth api get          # what is saved, hash masked; register_url when nothing is
  tlgr auth api unset        # forget it
  ```

  The pair lives in `~/.tlgr/api.json` at 0600. Flags on a login still win.
  Each login keeps copying the pair into the account's own `config.json`, so
  changing the default later never moves an existing account to another app.
  An account with no credentials of its own now falls back to the default
  instead of refusing to start.

- **tlgr refuses the api_ids of Telegram's own apps.** Telegram Desktop,
  Android, iOS, macOS, Web and Telegram X credentials are published in build
  files and get copied into third-party tools. Logging in with them breaks
  Telegram's API terms and gets accounts banned, so `auth api set` and every
  login now stop with exit 2 and say where to register instead. A hash that
  is not 32 hex characters is refused the same way, before it can surface as
  a confusing `API_ID_INVALID`.

- **`[daemon] catch_up_interval`: a periodic catch-up.** Off by default
  (`0`). When set, each online account asks for missed updates (one
  `getDifference`) every that many seconds, which bounds how late an update
  missed on a flaky network can reach `watch`, webhooks and jobs. Values
  below 30 are raised to 30.

- **People by name: `contact alias set|list|remove`.** Save what the user
  calls someone (`tlgr contact alias set "Sara" @sara_a`), then use
  `name:Sara`, or a non-ASCII or multi-word name as is, anywhere a chat or
  user is accepted, gateway job filters included. Only the exact saved
  wording resolves (case, Unicode width, ZWNJ, Arabic/Persian ye and kaf,
  diacritics and spacing are normalized); anything else exits 2 with the new
  code `PEER_NEEDS_USER`, sends nothing, and lists lookalike aliases and
  contacts in `error.details.candidates` so the agent can ask the user, save
  the answer and retry once. Aliases are per account and owner-only;
  repointing needs `--replace`. A bare ASCII word that is a valid username
  still means that username; if it is also a saved alias it is refused as
  ambiguous rather than guessed. See `AGENT.md`, "People by name".
- **`error.details`:** an optional structured object on errors a caller acts
  on. Absent unless set, so the existing error shape is unchanged.

- **`tlgr batch`: many operations from one process.** Reads JSONL
  (`{"op": "message.send", "params": {...}, "account": "...", "id": ...}`)
  from stdin or a file, runs the lines in order over the existing transport,
  and streams one result per line: the `--json` envelope plus `line`, the
  echoed `id` and the `exit_code` the single command would have had. It
  removes the per-call Python start-up that bounded bulk scripts. Failures
  continue by default (`--stop-on-error` to stop); a spam flag or an
  unreachable daemon always stops the batch. Every guard of the single
  command applies per line (`--enable-commands`, daemon policy, `--dry-run`,
  `--yes` for destructive operations, `require_account`, the production-home
  guard). See `AGENT.md`, "Batch".
- **`tlgr.Client`, a Python library for bulk jobs.** `from tlgr import
  Client`, then `Client("work").op("message.send", {...})` as many times as
  you like: Python and the CLI are loaded once instead of once per
  operation, so a loop costs the daemon round trip and nothing else. It
  returns the `--json` envelope, raises the CLI's typed errors
  (`RateLimitError.wait_seconds`, `SpamFlagError`, ...), streams NDJSON, and
  keeps the CLI's guards (production home, `TLGR_ENABLE_COMMANDS`, and no
  account fallback at all). Importing it does not import the CLI, the
  registry or Telethon. See "Python Library" in `AGENT.md`.
- **`DaemonClient.op()` folds an NDJSON answer into one envelope** instead of
  failing with "a body that is not JSON", so calling a streaming operation
  without asking for a stream returns its result. Frames in an operation's
  own vocabulary (`daemon.logs`, `events.watch`) are kept as the result
  rather than folded to an empty list.
- **Job actions `react`, `read` and `view`.** `react` puts an emoji (one,
  a random pick from a list, or a weighted pick) on the message, replacing
  the account's previous reaction; it reads the chat up to that message
  first, so nobody sees a reaction on a message still shown unread, and an
  album gets one reaction. `read` marks the chat read up to the triggering
  message with the right RPC for the peer (forum topics included), coalesces
  per chat and waits a reading time on top of its delay; `mentions` and
  `reactions` clear those badges. `view` counts a channel view, or marks a
  voice or round note listened in a DM or group, and never consumes
  view-once media unless told to.
- **Job action `comment`.** Comments under the channel post that triggered
  the job, by replying to the post's copy in the linked discussion group,
  after typing in that thread. Same keys as `reply`; one comment per album;
  1 per 15 s and at most 60 an hour by default. `reply` could not do this: in
  a channel it is refused for a subscriber and publishes a post for an admin.
- **`message thread get <channel> <msg_id>`** names the discussion group and
  the thread root of a post, also when it has no comments yet.
- **Knobs on every action, or on the job as a default:** `delay` (a random
  delay from when the event arrived, which never blocks the bus), `percent`,
  `presence` (`leave`, `blip`, `session`, with optional `quiet_hours`),
  `on_takeover` (what to drop when you act in the chat yourself from another
  device) and `dry_run`.
- **`reply` shows "typing..." first** (about 40 characters a second, 2-15 s),
  on by default, `typing: false` to turn it off. Long form
  `reply: {text, typing, delay, filters, processors}`.
- **Pacing per account and action kind**, configurable in a top-level
  `pacing:` block of `jobs.yaml`, with cautious defaults (a reaction every
  4 s and at most 300 an hour; reads and views every 2 s; forwards and
  replies every 1.5 s). FLOOD_WAIT reschedules and slows the queue,
  transient errors retry with backoff, permanent ones are counted.
- **Pending actions survive restarts and crashes** in
  `accounts/<alias>/pending.json` and resume at their original due time.
  React, view and reply expire 24 h after the event (configurable); read and
  forward never do. A message replayed after a crash is not acted on twice.
- **Filters `sender_is_contact` and `chat_is_new`.**
- **`tlgr job queue`** lists pending actions with their due time, and
  `tlgr job queue cancel` drops them by id, `--chat`, `--job` or `--all`.
  `job list`, `job get` and `daemon status` report per-action counters:
  done, skipped, superseded, expired, pending and errors.

- **`chat poster list` can walk deeper than one call.** A single call stops
  at `--max-messages 20000` and at the operation deadline, so a longer
  history could not be harvested at all: a bigger number was refused and
  there was no way to continue a walk. The report now carries
  `next_before_id`; pass it back as `--before-id` and the next call resumes
  exactly below the last message counted, with no gap and no overlap. Keep
  going until `next_before_id` is absent. A flood-cut walk keeps its
  cursor, so the caller can wait out `flood_wait` and resume.

  The report also gains the window's edges (`newest_msg_id`,
  `oldest_msg_id` and their dates), `exhausted` (the walk reached the
  oldest message the account can see) and `total_messages` (Telegram's
  count for the whole chat). `oldest_date` is the true tail of the window,
  where the per-poster dates could only bound it.

  A resumed call is paced at one `GetHistory` a second whatever its own
  size, because it is part of a long walk. Before, only calls above 3000
  messages were paced, so a chain of small calls would have read history
  unthrottled.

### Changed

- **A `[policy]` typo stops the daemon instead of failing open.** Every
  `allow` / `deny` entry is checked against the operation registry (ids,
  aliases, groups, `x.*` globs and `*:<class>`), and an unknown key in
  `[policy]` is an error. Either one stops the daemon from starting, fails
  `tlgr daemon reload` (the running policy stays), and is reported by
  `tlgr config validate`, with a suggestion: `deny = ["mesage.delete"]` used
  to deny nothing. Other sections stay lenient about unknown keys.
- **`*:read` no longer includes credentials.** Operations that print or mint
  something granting access (`account export`, `auth code list`,
  `auth autologin-url get`, `user link`, `bot token export`,
  `account password temp`, `webhook get`) are tagged `bearer-credential` and
  form the new `*:credential` class. Allow them by name, group,
  `*:credential` or `*`. A registry lint keeps new ones tagged.
- **`--enable-commands` understands class entries.** The CLI check now uses
  the daemon's matcher, so `--enable-commands '*:read'` allows reads instead
  of blocking everything.
- **Files under the tlgr home are never uploaded or sent as text.** Uploads
  and every flag that reads a file as message content (`--caption-file`,
  `--vcard`, `--areas`, call and bot payload files, ...) refuse a path inside
  the tlgr home, symlinks resolved, with exit 6; `downloads/` is exempt.
- **Human and `--plain` output strip terminal escape sequences** (C0/C1
  controls, ESC and OSC sequences with their payloads, bidi overrides) from
  text other people wrote. `--json` is unchanged.

- **Telethon 1.46 (API layer 233) is required.** It was `~=1.44.0`, layer 227.
  `git pull` alone is not enough for an existing install: the dependency has to
  be reinstalled (`docs/UPGRADING.md`). Session files carry over unchanged.
  - Telegram replaced every keyboard button class. Reading, pressing and
    writing buttons works as before, with the same JSON. A `--keyboard` file
    that puts a reply-keyboard button on an inline keyboard (or the reverse)
    is now refused by name, where Telegram used to reject the send. A button
    the bot disabled has `type: "disabled"`.
  - New event types: `message_ephemeral`, `message_widget`,
    `dialog_forum_edited`, `bot_widget_query` and `account_wallet`.
    `bot_stars_subscription` and `bot_ephemeral_callback` are now received.
  - A community in the chat list no longer matters: Telethon 1.46 stops the
    dialog walk with an error there, so tlgr steps over the row.
  - `chat setting set --forum` keeps the forum's sidebar layout, and
    `chat setting get` reports it as `forum_sidebar`.
  - Refusals say whose gap it is. Communities, welcome and ephemeral messages,
    rich bodies and the join web view are "not implemented yet" in tlgr, no
    longer "Telethon cannot".
- **Every job action now runs through the op layer and is paced.** `forward`
  and `reply` used to call Telethon directly from the bus handler; they now
  run as `message.forward`, `message.send` and `media.upload` operations, so
  a job obeys the policy allow/deny list, the rate limiter and the flood
  budget like the CLI does. Their meaning is unchanged: a native forward
  (with `drop_author`), or with processors a re-send of the processed text
  or media caption; a reply to the matched message with processors applied.
  Forwards on one account are now spaced at least 1.5 s apart, a
  link-preview post is re-sent as text instead of failing, and an album gets
  one reply instead of one per photo.
- **`jobs.yaml` is validated strictly.** An unknown key, a bad duration, a
  percent outside 0-100 or an unknown presence mode is reported with the
  job's name and the action's position, by `job add`, `job reload
  --validate-only` and `config validate`. A broken job is skipped at load
  while the others run, and a job whose edit broke it keeps running on
  `job reload`.
- **`job get` runs in the daemon** so it can report live counters, and
  `job disable` also drops what the job had queued.

### Fixed

- **`--all` walks every page.** Outside `chat list` and `contact blocked
  list` it returned the first page only, for example in `message list`,
  `message search` and `search global`. The daemon now runs the operation again
  from each cursor, one rate-limited request at a time, and `--limit` is the
  page size. `search post` can spend Stars, so it still reads one page. So do
  the lists that answer `has_more` without a cursor, such as `draft list`.
  `message list --after-id` now also holds from the second page on.

- **`bot edit --remove-photo` removes the bot's photo.** It sent
  `photos.deletePhotos`, which only reaches the calling account's own photos,
  so the bot kept its photo and the command still reported success. It now
  sends `photos.updateProfilePhoto` with `bot=` and an empty photo, reads the
  bot back, and fails (exit 1) if the same photo is still there. A bot with no
  photo gets a warning and no request. (#76)

- **`API_ID_INVALID` and `API_ID_PUBLISHED_FLOOD` name the fix.** Both used
  to exit 1 with no hint. They are now `CONFIG_ERROR` (exit 10) and point at
  `tlgr auth api get` / `tlgr auth api set`.

- **Secret flag errors spell the flag the way you typed it.** A missing
  variable said `--api_hash-env names X`; it now says `--api-hash-env`.

- **Updates missed during a connection drop arrive right after the
  reconnect.** The catch-up hook wrapped `client._handle_auto_reconnect`, but
  Telethon's sender keeps the method it was given at construction, so the
  hook never ran and missed messages waited up to 15 minutes for Telethon's
  no-updates timer. It now wraps the callback the sender calls. The client
  was also built with `connection_retries=None`, which Telethon reads as
  retry forever once a second: the supervisor's backoff never ran, a drop
  never showed as `degraded`, and a daemon started without network stayed
  in `starting`. Telethon now retries once and then hands the outage to the
  supervisor, which tears down the dead connection before reconnecting and
  catches up. Stopping an account that never connected no longer overwrites
  the session's saved update state with zeros (which made the next start
  skip everything missed while down). The full dialog sweep now runs in the
  background once the account is online, instead of holding a large account
  in `starting` for minutes after every restart.

- **`media storage clear --chat` stays inside the downloads directory.**
  `--chat /` or `--chat ../..` was joined onto the root and walked, deleting
  files anywhere the user could write. It now takes one directory name and
  refuses anything that leads out of the root, symlinks included. It also
  refuses to run at all when the downloads directory or the tlgr home
  resolves to `/`, your home directory or one of its parents, or when the
  downloads directory is not inside the tlgr home; resolves every file right
  before deleting it and skips any whose real path is outside the root
  (`skipped_outside`); and reports files it could not delete
  (`failed_files`, `failures`) instead of silently ignoring them.
- **An upload failure reports its real error.** The "sending a file..."
  broadcast swallowed errors from the upload it wrapped and failed with a
  GENERIC "generator didn't stop after athrow()" (exit 1) instead.

- **Comments on an album go to the right message.** `message send
  --comment-to`, `message thread list` and `message thread disable` took the
  album's last copy in the discussion group for the thread root; it is the
  first. A post without comments now says so instead of "the message ID used
  in the peer was invalid", and `thread list` on a message that is not a
  channel post reads its replies instead of failing.
- **Slow mode in one chat no longer stalls a job's other chats.** It held the
  account's whole queue for that action and doubled its spacing; now only the
  message concerned waits.

- **The scheduled drawer is read whole, and `get --scheduled` finds its
  messages** (#71). `message list --scheduled` stopped at the first message
  whose id broke date order, so a drawer filled out of date order came back
  cut short (23 of 38, or 1 with `--reverse`), `-n` had no effect and the
  cursor returned the same page forever. `message get --scheduled` looked the
  id up in the ordinary history and always answered `NOT_FOUND`. Telethon's
  `iter_messages(scheduled=True)` applies history's id-order stop rule to a
  reply the server sorts by send time, and its ids path ignores `scheduled`.
  Both now use `messages.getScheduledHistory` / `getScheduledMessages`
  directly: the list is the whole drawer (at most 100) in one page, newest
  send time first (`--reverse` for oldest), with `--since`, `--until`,
  `--after-id` and `--before-id` applied locally. `message search
  --scheduled` filters the same drawer.

- **`tlgr daemon restart` completes, and the stopped daemon exits.** With a
  `tlgr watch` (or any `events.watch` stream) attached, a stop drained for
  the config's `drain_seconds` (30s) instead of the `--grace` the client
  asked for (10s), so the restart reported "did not stop within 10s"; then
  the IPC server waited aiohttp's 60s, twice, for the stream handler, which
  never noticed the bus had closed its subscription, and the process stayed
  up with every account stopped. Now live streams end with an `end` frame
  (`reason: shutdown`, as ARCHITECTURE §6.11 always said) as soon as the
  stop begins, the drain waits only for requests that finish on their own
  and never past the requested `drain_s`, a job action stuck on Telegram
  gets 2s and goes back to `pending.json`, a request the drain gives up on
  is answered `RETRYABLE` rather than dropped, and the server cleanup waits
  2s at most. A signal that arrives while a stop is under way exits at once.
  `daemon stop` waits the grace plus 15s for the teardown before falling
  back to SIGTERM.
- **`require_account` refuses a command without an explicit account.** It
  used to fall back to `[accounts] default` and then the active alias, and
  refused only when nothing resolved at all, so the rail passed on exactly
  the state it is meant to distrust. With it on, only `-a` (or its
  positional form) and `TLGR_ACCOUNT` count, and a command without one is
  refused locally with `ACCOUNT_REQUIRED`, exit 2, before anything reaches
  the daemon.
- **The default-account fallback reaches the daemon.** `run_op` resolved
  `[accounts] default` or the active alias and then sent `account: ""`, so
  every command relying on that fallback was refused by the daemon with
  `ACCOUNT_REQUIRED`. The resolved alias is now the one the request carries.
- **Webhook filters work.** Both halves of `[webhook.filters]` were dead.
  `chats` was checked against a list nothing ever filled, so setting it
  dropped every event that had a chat; `@name` entries are now resolved
  through the event's account and retried once a minute if that fails.
  The other keys (`chat_type`, `contains`, ...) were evaluated against the
  raw TL update, which the filters cannot read, so they raised or never
  matched. They now see the same Telethon event a gateway job does. Event
  types Telethon has no event for are not delivered while such a filter is
  set, and the daemon says so once per type.

- **Gateway jobs work again, and incoming updates reach the daemon at all.**
  Four faults stacked up, and each one alone was enough to stop every job:

  - The daemon attached its update handler before the account's client
    existed, so no incoming update reached the event bus. Jobs, webhooks and
    `watch` saw the daemon's own sends and nothing else. Every job stopped
    with `matched=0 skipped=0`.
  - The bus hands a job the raw TL update, but filters and actions read a
    Telethon event (`chat_id`, `is_private`, `reply()`). The job now builds
    that event the way a Telethon handler would, including
    `NewMessage(incoming=True)`, so an auto-reply never answers the
    account's own messages.
  - `filter_chat_id` skipped `@name` refs, expecting the gateway to resolve
    them, and nothing did, so `chat_id: "@channel"` never matched. Jobs now
    resolve them at start, and retry once a minute if the account was
    offline.
  - A restarted daemon started no jobs until `tlgr job reload`. It now
    starts them at boot.

- **Accounts no longer go "degraded" on every start** with `AttributeError:
  'MessageBox' object attribute 'apply_difference' is read-only`. Telethon's
  `MessageBox` declares `__slots__`, so the too-long hook now installs on a
  per-client subclass, and the account no longer burns a reconnect or runs
  without the hook.

- **`job list` reports `enabled` and `running` even when they are at their
  defaults.** Before, an enabled job that was not running showed `-` in both
  columns, the same as a disabled one.

- **`chat list` no longer loses a block of dialogs at a page boundary.** The
  dialog walk paired each row with its top message by message id alone, but
  only private chats share one id space: every channel and supergroup numbers
  its own messages, so two dialogs in one reply could have the same top
  message id and one overwrote the other. The row then previewed the wrong
  message and, on the last row of a page, the wrong message supplied the
  cursor's date, so the next page started from a different point in time and
  a contiguous run of dialogs was never returned, with `has_more: false`.
  Whether a reply collided depended on which chats had just been active, so
  the walk came back short on some calls and complete on the next. Messages
  are now matched by (channel, id), as Telethon does, and the cursor is built
  from one row's own date, id and peer.

## [2.0.1] — 2026-09-10

### Changed

- **The distribution is published as `tlgr-cli`.** PyPI refuses the name
  `tlgr` as too similar to an existing `tlgrm`, so the name on the index is
  `tlgr-cli`. Nothing else moves: the import package is still `tlgr`, the
  command is still `tlgr`, and every module path is unchanged. Only the
  install line differs.

  ```bash
  pipx install tlgr-cli      # was: pipx install git+https://github.com/tlgrcli/tlgr.git
  ```

  If you already run tlgr from a git or editable install, you do not need to
  do anything. Do not `pipx install tlgr-cli` alongside an existing `tlgr`
  pipx install: both provide the same `tlgr` command and the second one will
  collide with the first. `pipx uninstall tlgr` first, or keep the install
  you have.

## [2.0.0] — 2026-09-10

**Every command tlgr has is generated from the operation registry.** There is
no hand-written command left, no v1 route left and no `ClientWrapper` left;
the daemon serves `/v1/*` and nothing else. Feature parity against the
official clients is 1788 of 1797 catalogued behaviours (99.5 %), and **all 178
P0 behaviours** — the ones ARCHITECTURE §1.3 required before this release.
The nine that remain are individually waived and each names the MTProto method
this build has no request class for.

The foundation of v2: operations are defined once, as an `OperationSpec`, and
the command, its JSON Schema, its docs and its contract tests are generated
from that one definition. See `docs/design/ARCHITECTURE.md`.

The whole `message` group and `draft` are migrated — 43 operations, generated
from one registry — which is what makes the model worth trusting: it is proven
on the busiest group, not on a toy one. `tlgr/cli/message.py` and
`tlgr/cli/draft.py` are deleted rather than shadowed.

The `chat` and `folder` groups follow: 47 more operations covering the dialog
list, the per-chat settings and the chat folders.

Then the groups-and-channels group: 86 more operations covering members,
admins, invites, join requests, topics, the Manage screen, the admin log,
statistics, revenue and boosts. `tlgr/cli/legacy/chat.py` is deleted along
with the `/chat/create` and `/chat/members` IPC routes and
`ClientWrapper.create_chat` / `list_participants`; both v1 paths keep working
through the registry. Seven commands — `chat community create|list|set|ban`
and `chat welcome list|set|delete` — are registered and refuse with
`NOT_SUPPORTED` (exit 13) because they need MTProto layer 229 and Telethon
1.44 speaks 227.

`auth`, `account` and `passport` follow: 51 more operations covering logging
in, the Devices list, 2-step verification, connected websites, passkeys and
Telegram Passport. `tlgr/cli/legacy/account.py`, `completion.py` and `agent.py`
are deleted, not shadowed.

`media`, `sticker`, `gif` and `emoji` follow — 56 operations where v1 had two
(`media download` and `media upload`, one Telethon call each). The two v1
paths and their `dl`/`up` shortcuts still work; `tlgr/cli/legacy/media.py`,
the `/media/*` IPC routes and the two `ClientWrapper` methods behind them are
deleted rather than shadowed.

The update transport follows: `events`, `watch`, `daemon`, `sync`, `net`,
`proxy`, `config`, `job`, `webhook`, `export` and `agent` — 66 more
operations, 114 event types, and the `updates_sync_network` domain fully
accounted for.

Then `contact`, `user` and `resolve`: 38 operations covering the address book,
one person's profile, both blocklists, the phonebook and the reference
resolver every other group already leans on. `tlgr/cli/legacy/contact.py` and
`tlgr/cli/legacy/user.py` are deleted, along with their eight IPC routes and
the eight `ClientWrapper` methods behind them. The two semantics AGENT.md
freezes are unchanged: `user dialog-status` is still three-valued and still
exits 13 for "could not establish", and `user hide-stories` still reports
`already` and sends nothing when there is nothing to do.

`story` follows — 31 operations covering posting, the feed, viewers, albums,
the story blocklist, stealth mode and live stories, where v1 had exactly one
command (`user hide-stories`). That path still works, `--unhide` and bulk
peers included: `story hide` is now the single implementation of the toggle
and `user hide-stories` is a legacy path on it, so the two spellings cannot
drift apart.

`bot`, `inline`, `webapp` and `payment` follow — 79 operations where v1 had
none. The whole bot surface as a person uses it (profile cards, `/start` with a
hidden deep-link payload, slash commands, every kind of button, Telegram
Login), the whole surface a bot uses (answering queries, publishing commands,
the menu button, inline results, invoices), mini apps, and payments read
end to end. Nothing is deleted, because there was no v1 bot code to delete.

Three deliberate absences in that group are worth naming here.

* **tlgr never spends money.** `payments.sendPaymentForm`, `sendStarsForm`,
  `validateRequestedInfo` and `fulfillStarsSubscription` are not behind a flag
  or an environment variable — they are not on the surface at all.
  `payment form get` returns `payable_here: false` with the reason in the
  payload, and a test asserts the property against the registry rather than
  against a list of commands.
* **`webapp open` prints the mini-app URL and stops.** There is no `--open`:
  the URL carries the user's signed init data and is a credential.
* **A button that discloses something is not pressed without its flag.**
  `--share-phone`, `--share-geo`, `--poll`, `--peers`; without one, `bot press`
  prints what it would have sent and exits 2. A Pay button exits 6.

Five commands (`bot ephemeral send|delete`, `bot welcome list|set|delete`) are
registered and exit 13 `NOT_SUPPORTED`: they need API layer 229, which the
pinned Telethon does not speak. They exist so that "unavailable in this build"
is a different answer from "no such command".

`user dialog-status` gained the peer's read state — `read_outbox_max_id` (the
highest message of *ours* they have read), `unread_count` and `top_message` —
on every return path, `null` when nothing could be established and `0` on the
definitive negative. The server's dialog object always carried these and the op
threw them away, so the command could not answer "have they read our message?"
and answered it *wrongly by omission*: the key was simply absent, so a caller
reading it back got `null`, which is indistinguishable from "not read". `chat
list` has always reported the same field, so the two routes disagreed about the
same peer. No derived `they_read_it` boolean, on purpose: the comparison only
means "they saw our last message" when the last message is in fact ours, which
only the caller knows. The three keys are additions — nothing moved or was
renamed, and the three-valued contract and exit 13 are untouched.

One bug fix rides along: `message get --json` now actually prints
`reply_markup`. PR-1 declared the shape and nothing ever populated it, which
made its two keyboard-rendering P0 ids true only on paper — a caller could see
no button, so a caller could press none.

Last, the settings surface: `profile`, `privacy`, `notify`, `settings`,
`business`, `premium`, `stars`, `gift` and `giveaway` — 90 operations covering
Settings ▸ Edit Profile, Privacy and Security, Notifications and Sounds,
Telegram Business, Premium and boosts, Stars and the gift and giveaway
screens, where v1 had two commands (`profile get` and `profile update`). Both
still work.

Three of those two commands' behaviours were wrong and are now right.
`profile get` fetches `users.getFullUser`, so `bio` is the bio rather than the
`""` v1 reported for every account. `profile photo set` uploads the file and
sends raw `photos.uploadProfilePhoto`; v1 called
`client.upload_profile_photo()`, which Telethon 1.44 does not have, so the
command could never have worked. And a mute is computed from the wall clock:
v1 used the asyncio event loop's clock, whose origin is arbitrary, so "mute
for an hour" produced a timestamp in 1970 and muted nothing.

Two of Telegram's APIs in this group replace their whole payload —
`account.setPrivacy` replaces the ordered rule vector, and
`account.setGlobalPrivacySettings` replaces the constructor — so both commands
read first and write back complete. `privacy set --add-allow` and `--remove`
exist precisely so a script never has to re-state a list it did not mean to
touch.

The no-spend policy PR-10 set for the `payment` group holds across this one:
`premium gift send`, `business stars transfer`, `stars subscription refulfill`
and the paid halves of `gift upgrade`, `gift transfer` and `gift offer
approve` report the price and stop. A test walks the registry's source and
fails if anything in the group names `sendStarsForm`, `sendPaymentForm`,
`validateRequestedInfo` or `fulfillStarsSubscription`.

### Breaking

Every change below applies to **every** command: they are all generated from
the operation registry now. Earlier releases in this cycle carried a list of
which groups were migrated and a note that the hand-written ones behaved as
they did in v1 until their own PR; there are no hand-written ones left, so the
list is gone and the rules are universal.

No documented command path disappears. Every migrated operation declares its
v1 paths, so `tlgr send`, `tlgr msg list`, `tlgr message react` and the rest
still work; `tests/test_agentmd_compat.py` asserts it, and asserts that every
JSON key v1's `AGENT.md` documented is still there — except for the
thirteen changes in the table below, which is the whole list.

| # | Change | v1 | v2 | Migration |
|---|---|---|---|---|
| 1 | Timestamps | `"2025-03-06 12:00:00+00:00"` | `"2026-09-02T09:14:07Z"` + a `*_unix` sibling | RFC-3339 parses everywhere `str(datetime)` did not; `[defaults] legacy_dates = true` restores the old spelling for one minor release |
| 2 | `draft.list` (and `chat get`) ids | raw entity id (`123`) | marked id (`-100…123`), with `raw_id` beside it | this was COR-10, a bug: the raw id was ambiguous between a user and a channel. `raw_id` carries the old value |
| 3 | Default `parse_mode` | `md`, which silently ate `_`, `*` and backticks in ordinary text | `none` | `[defaults] parse_mode = "md"` restores it; `--parse md` is explicit (COR-21) |
| 4 | `--results-only` on a scalar result | printed a bare `2` for `message delete` | prints the result object | this was COR-18; `--select deleted` covers the scalar case |
| 5 | Error envelope | `{"error","code","exit_code"}` on stdout | `{"ok":false,"error":{…}}` with the same three keys inside `error` | `--results-only` emits the inner `error` object, byte-for-byte v1's shape |
| 6 | List envelopes: `message.list`, `message.search`, `message.forward`, `draft.list` | `{"messages":[…],"has_more":…}`, `{"forwarded":2,"ids":[…]}`, `{"drafts":[…]}` | `{"ok":true,"result":[…],"page":{…}}` | `--results-only` yields `Page[T]` = `{items, has_more, next_cursor, total}`. `message.forward` returns the forwarded messages, not just a count; `draft.set` returns the saved `Draft` instead of `{"draft": true}`; `draft.list` moved `chat_name`/`chat_username` into a nested `chat` |
| 7 | `message.edit` timestamp | `date` — the moment the message was *sent* | `edit_date` — the moment it was *edited*, which is what the field always held | rename only; `edited`, `id` and `chat_id` are unchanged, and `--select edit_date` reaches it |
| 8 | `chat.list` rows | `{"chats":[{"id","name","type","username","unread_count",…}]}` | `Page[Dialog]`, each row's peer nested under `chat` (`chat.id`, `chat.title`, `chat.kind`, `chat.username`) | `--results-only` yields `{items, has_more, next_cursor, total}`; `--select chat.id,unread_count` reaches the fields. `chats`, `inbox` and `catchup` keep working and now carry the same shape |
| 9 | `chat.poster.list` (`chat posters`) | each poster had `id`, `last_date`, `last_message_id` | `user_id` beside v1's `id`, and `date`/`date_unix`/`last_msg_id` | `posters`, `scanned_messages`, `distinct_posters`, `partial` and `flood_wait` are unchanged, and `id` is still emitted |
| 10 | `account add <phone>` | prompted for the api_id/api_hash and the code, and finished the login in one process | starts the login and returns the next command (`auth verify-code`) | a daemon cannot prompt and an agent has no `input()`. `--bot` still finishes in one call; credentials come from `--api-id` and `--api-hash-env`. See "Logging in" in `AGENT.md` |
| 11 | `account remove` | `{"removed": "work"}` — the alias as a string | `{"alias": "work", "removed": true, "server_logout": false}` | `--select alias` yields the old value. `removed` is now the answer to "did it happen", and `account logout` is the command that revokes the authorization server-side |
| 12 | `account switch` / `account rename` | `{"active": "work"}` / `{"old": …, "new": …}` | `{"ok": true, "account": "work", "already": …}` / the same plus `old`/`new` | `old` and `new` are unchanged on `rename`; `--select account` replaces `active` |
| 13 | An empty paginated result | `{"total": 0}` — a different shape from a non-empty page | `[]` under `result` (`{"items": [], …}` with `--results-only`) | this was a bug: `omit_defaults` dropped the empty `items` list, so "no results" and "some results" had different shapes. Nothing to migrate — the shape is now the one the non-empty case always had |

| 8 | `media.download` | `{path, msg_id}` for one file | `Page[Downloaded]`: `{items: [{msg_id, path, bytes, kind, …}], has_more}` | both v1 keys survive on every item; one invocation can now name several ids, an album or `--all`. `--results-only \| jq -r '.items[0].path'` is the one-file case |
| 9 | `media.upload` | `{id, chat_id}` | `{chat_id, msg_id, msg_ids, kind, …}` | rename only: `id` became `msg_id`, beside `msg_ids` for an album. `--select msg_id` reaches it |

Five more shapes changed in the update-transport groups, all of them list or
status envelopes:

| # | Change | v1 | v2 | Migration |
|---|---|---|---|---|
| 8 | `events.watch` | one line per new message, `{event_type, chat_id, data}` | the full envelope: `{seq, ts, account, type, payload, chat_id, sender_id, self_origin}`, plus `meta`/`end`/`heartbeat`/`gap`/`lag` control frames | `--results-only` prints v1's exact line shape and drops the control frames |
| 9 | `daemon.status` | `{running, pid, uptime_seconds, accounts, connections, disconnected, healthy, jobs}` | the same keys plus `ready`, `version`, `protocol`, `layer`, and a per-account state machine under `accounts` | `accounts` is a list of objects rather than of aliases; `connections` and `disconnected` are unchanged, and `--select connections` reaches the old shape |
| 10 | `job.list` | `{jobs: [...]}` | `Page[JobState]` | `--results-only` yields `{items, has_more, next_cursor, total}` |
| 11 | `config.list` | the raw TOML document | `Page[ConfigEntry]`, one row per key with `value`, `default` and `source`; secrets redacted | `--defaults` includes keys still at their default; `config get <key>` is the point lookup |
| 12 | `config.keys` | `{keys: {name: {section, key, description}}}` | `Page[ConfigKey]` with `type`, `default`, `scope`, `requires_restart` and `help` | key names gained a section prefix (`idle_timeout` → `daemon.idle_timeout`); both spellings are accepted by `config get`/`set`/`unset` |

Three more changed in the contact and user groups:

| # | Change | v1 | v2 | Migration |
|---|---|---|---|---|
| 10 | `contact.list`, `contact.search` | `{"contacts":[…],"has_more":…}` | `Page[Contact]` | `--results-only` yields `{items, has_more, next_cursor, total}`; every v1 row key (`id`, `name`, `username`, `phone`) is still there, and `phone` is now normalised to E.164 |
| 11 | `contact.add` | `{"added": true, "user_id": 123}` | the same two keys plus `imported`, `retry`, `popular_importers` and `reason` | additive. `reason` is filled when the import came back empty, because "no such account" and "the owner hides their number" are indistinguishable and v1 reported the first |
| 12 | `user.get` | `{"id","first_name","username","bio","is_bot","status","stories_hidden",…}` | the same keys, plus everything `users.getFullUser` carries | additive; `--select` reaches any of it. `--field` is gone: the global `--select bio --results-only` does the same thing on every command |

Two more in the groups-and-channels group:

| # | Change | v1 | v2 | Migration |
|---|---|---|---|---|
| 10 | `chat.member.list` (`chat members`) | `{"members":[{"id","first_name","last_name","username","is_bot"}]}` | `Page[Participant]`, each row keeping its `ChannelParticipant*` wrapper: `status`, `rank`, `date`, `inviter_id`, `promoted_by`, `kicked_by`, `admin_rights`, `banned_rights` | `--results-only` yields `{items, has_more, next_cursor, total}`; `id`, `username` and `is_bot` are unchanged, and `first_name`/`last_name` are joined into `name` (`--select name` reaches it). The dropped wrapper was why v1 could list members but not say whether one was banned or merely restricted |
| 11 | `chat.create` | `{"id","name","type"}` with `--type group\|channel` | `{"id","type","title","username","invite_link","added","missing"}` with `--type group\|supergroup\|channel\|forum` | `name` became `title` (`--select title`), and `--type group` still means the legacy basic group. `missing` names every seed member the server refused, instead of dropping them |

Two more in the settings group, which are the only two commands v1 had there:

| # | Change | v1 | v2 | Migration |
|---|---|---|---|---|
| 12 | `profile.get` | `{"id","first_name","last_name","username","phone"}` with `bio` always `""` | the same five keys, plus `bio`, `birthday`, `usernames`, `premium`, `personal_channel_id`, `emoji_status`, `color`, `stargifts_count`, `stars_rating` and the rest of `userFull` | additive, except that `bio` now carries the real value. `--no-full` skips the second round trip and omits `bio` entirely, which is how "not fetched" is told apart from "empty" |
| 13 | `profile.update` | echoed the whole updated profile | `{"changed": [...]}` plus only the fields it wrote | the command spans four RPCs and a report listing what you did not ask for is one nobody can act on. `profile get` reads the whole profile back |

`tlgr agent whoami --json` reports `output_schema_version: 2`, so an agent can
branch on the two sets without probing for each change.

The envelope those changes live in: `--json` prints
`{"ok": true, "op": …, "result": …, "page": {…}, "meta": {…}}` for a success
and `{"ok": false, "error": {…}}` — on **stdout**, with a one-line summary on
stderr — for a failure. *Migration:* `--results-only` prints the inner value
verbatim in both cases, which is v1's shape, and `--select` reaches a field by
dot path.

Two more, outside the documented output shapes:

- **`tlgr schema` reports `schema_version: 2`** and gains per-operation
  `request_schema`/`response_schema` (JSON Schema draft 2020-12) and a shared
  `$defs`. *Migration:* the `command` tree and the `example_response` key
  are unchanged in meaning, and the document is still printed bare when
  `--json` is not given. Examples are now generated from the operations
  themselves rather than a hand-maintained table, so several commands gained
  one and none is stale (COR-33).
- **A policy-blocked operation exits 6** (`PERMISSION_DENIED`) rather than 2,
  and the allowlist is matched by canonical operation id, so
  `--enable-commands message.list` also permits the `msg list` alias (SEC-04).
  Hand-written groups keep v1's exit 2 for now.

### Added

- **The settings surface: `profile`, `privacy`, `notify`, `settings`,
  `business`, `premium`, `stars`, `gift` and `giveaway`.** 90 operations. Six
  shapes are worth knowing before scripting against them:
  - **A privacy key is read-modify-written, always.** `account.setPrivacy`
    replaces the whole ordered vector, so `privacy set last-seen contacts`
    would wipe every exception if tlgr sent only what changed. The exception
    rules are written *before* the base rule, because the server applies the
    vector in order.
  - **`mute_until` is an absolute UNIX timestamp**, and `notify set --mute 2h`
    turns a duration into one from the wall clock. `forever` is Telegram's own
    sentinel (2³¹−1), not a tlgr convention.
  - **`settings get`/`settings set` address fifteen cloud keys by name**, and
    every row carries `accepts` — the exact token vocabulary its setter takes
    — so a read can be piped back into a write.
  - **A gift is addressed by a `ref`**: `msg:<id>` for one received in a
    private chat, `<peer>:<saved_id>` for one a channel holds, or a
    collectible slug (a `t.me/nft/` link is reduced to one). Every time gate
    the server publishes — `can_transfer_at`, `can_resell_at`, `can_export_at`,
    `can_craft_at` — is reported rather than collapsed into a boolean, because
    "not yet, and here is when" is a different answer from "never".
  - **`business bot set` grants no right you did not name.** There is no
    `--all`: a connected bot can read your messages, reply as you, rewrite
    your profile and move your Stars, and the reply enumerates exactly what
    was granted.
  - **The free/paid line runs through the gift commands.** Converting,
    crafting, a free transfer, a prepaid upgrade, listing a collectible for
    sale and declining an offer are performed; anything that needs a payment
    form signed is priced and refused with `refused_reason`.
- **The `story` group.** 31 operations covering the whole story surface:
  posting (with the audience vector, media areas, albums, reposts and a
  soundtrack), the stories bar, a peer's active/profile/archive/album grids,
  reading, reacting, replying, sharing, pinning, hiding, viewers, the
  story-only blocklist, stealth mode, hashtag and location search, statistics,
  a bulk export and live stories. Four of Telegram's shapes drive the design
  and are worth knowing before scripting against them:
  - **Reading a story and being seen watching it are different calls.**
    `story read` sends `stories.readStories`, which clears *your* unread ring
    and tells the poster nothing; `--register-view` is what calls
    `stories.incrementStoryViews` and puts you in their viewer list. It is
    opt-in because an agent that silently appears there is a privacy bug.
  - **The audience is an ordered vector**, `[base rule, allows…, disallows…]`,
    which is the only way `--privacy contacts --exclude @bob` can mean
    "contacts, except Bob". `--privacy selected` with no `--allow` is refused
    rather than posted to nobody, and channel stories ignore the vector.
  - **One id has three TL shapes.** A feed row can be a `storyItemSkipped`
    placeholder and a gone story a `storyItemDeleted`; both come back with
    `skipped: true` / `deleted: true` rather than as a story with no caption.
    `story list` hydrates placeholders by default.
  - **The feed pages on an opaque state, not an offset.**
    `stories.getAllStories` returns a `state` that the next call sends back
    with `next`; `--cursor` carries both, and `--refresh` re-sends the stored
    state and reports `already: true` when nothing changed.
- **`tlgr user hide-stories` is now `tlgr story hide`.** The v1 path, its
  `--unhide` flag and its four keys (`user_id`, `username`, `hidden`,
  `already`) are unchanged; `story unhide` is the canonical inverse and
  `--all` collapses the whole stories bar.
- **`story viewer list --csv PATH` and `story export`** are the two things the
  official clients have no button for: the viewer list as a file, and every
  story with its media on disk.
- **The content groups: `poll`, `reaction`, `todo`, `location` and `search`.**
  43 operations covering polls and quizzes, the whole reaction surface,
  checklists, places and live locations, and search outside a single chat.
  Three of Telegram's shapes drive most of the design and are worth knowing
  before scripting against them:
  - **A poll answer is opaque bytes, not an index.** `poll.answers[i].option`
    is assigned by the server, and `--shuffle` means the order a client shows
    is not the order the server stores. Every command that names an answer
    resolves the caller's index against a fresh copy of the poll, and hands
    the identifier back as `options[].option_b64`.
  - **`sendReaction` carries the whole desired set.** `reaction add` reads the
    reactions this account already has and resends them with the new one
    appended, so adding a second reaction no longer removes the first;
    `--replace` asks for the old behaviour explicitly.
  - **Global search pages on a triple.** `(offset_rate, offset_peer,
    offset_id)` goes into `--cursor` whole; a message id alone restarts the
    walk at the top of the first chat.
- **`tlgr message react` and `tlgr msg react` are now `reaction add`.** The
  operation moved group; the paths, and the `reacted`/`msg_id`/`emoji` keys,
  did not. `tlgr message unreact` is a new alias of `reaction remove`.
- **`tlgr message send --poll JSON` works**, and takes the same fields as
  `poll create` because it calls the same builder.
- **Star spending is never implicit.** `reaction pay` requires `--stars N`
  with no default, and `search post` does free price discovery (`--quota`)
  before refusing to fall through to a paid search without `--pay-stars N`.
- **`location preview`** renders a map thumbnail from the webfile data centre,
  and **`poll stats get`** follows the `STATS_MIGRATE` redirect to the stats
  DC — both through a borrowed sender, as Telethon's own `get_stats` does.
- **The `events`, `watch`, `daemon`, `sync`, `net`, `proxy`, `config`, `job`,
  `webhook`, `export` and `agent` groups, generated from the registry.** 66
  operations. `tlgr/cli/legacy/watch.py`, `daemon_cmd.py`, `job.py`,
  `config_cmd.py` and `agent.py` are deleted, along with the v1 `/daemon/*`
  and `/job/*` IPC routes.
- **The complete event taxonomy.** 114 types covering every one of the 163
  `Update*` constructors Telethon 1.44 can parse, plus the five Telegram has
  added since; four containers are listed internal with a reason, and a test
  checks the table against the installed Telethon so an upgrade that adds a
  constructor fails in the run that upgrades it. `tlgr events list` prints it,
  `tlgr events get <type>` prints one row with its payload and sequence box,
  and `docs/design/EVENTS.md` is the prose form.
- **`tlgr watch`, push-driven.** The daemon holds one `events.Raw` handler per
  account and a watcher is a bounded queue on the bus. Select by type, group,
  `raw:Constructor` or `all`; `--since <seq>` replays the ring buffer with a
  `gap` frame when it cannot reach that far back; `--exclude`, `--chat`,
  `--sender`, `--topic`, `--account all`, heartbeats, `lag` frames and
  `--print-cursor`.
- **`tlgr events replay`, `events decode`.** Replay a buffered range without
  following it, or decode a raw TL update — or an encrypted push payload,
  which `events decode --push` decrypts and classifies (`SESSION_REVOKE`
  means this session was terminated).
- **`tlgr sync status | catch-up | difference | reset | backfill`.** The
  update transport, made inspectable: pts/qts/seq, the per-channel table with
  `access_hash_known` (a channel without one is skipped by catch-up and looks
  idle rather than broken), an explicitly-run `getDifference` that does *not*
  advance the stored pts unless asked, a re-baseline for a corrupted state,
  and id-range backfill for a box that overflowed.
- **`tlgr net status | ping | dc list | dc nearest | usage get`.** Which DC,
  which transport, which proxy, and how far this host's clock has drifted — a
  drift over 30 s is warned about, because MTProto derives `msg_id` from local
  time and the server drops anything outside its window with no error.
- **`tlgr proxy add | list | set | remove | test | link`.** SOCKS5, HTTP and
  MTProxy, `tg://proxy` and `t.me/proxy` links both parsed, credentials in a
  0600 store and never in argv. `proxy test` probes through a throwaway
  in-memory session so it cannot become the account's update connection.
- **`tlgr config keys | list | get | set | unset | validate`** over a
  machine-readable catalogue of 34 documented keys with types, defaults and
  restart requirements, and **`config server get`, `config app get`,
  `config info get`, `config country list`, `config promo get`** for
  Telegram's own configuration. `config app get --frozen` surfaces the freeze
  fields that turn a bare `FROZEN_METHOD_INVALID` into an appeal link. The
  server's suggestion list stayed where the account group put it, as
  `account suggestion list`; PR-4 added `--chat` to it for the per-chat
  nudges.
- **`tlgr daemon status | reconnect | save-state | flood list | flood clear |
  dead-letter list | send | delete`.** `running`, `ready` and `healthy` are
  three answers to three questions; the flood store Telethon forgets on exit
  is listable and clearable; the dead-letter file is drainable.
- **`tlgr job add` without an editor.** Flags, `--from-file -`, or `--edit`
  for the v1 behaviour, and **`job test`**, which names every filter node and
  why it passed or rejected — the missing piece when a rule silently never
  fires.
- **`tlgr export start | status | end | message download | account download`.**
  Takeout as the mode it is: the session wraps every later call in
  `invokeWithTakeout`, and `TAKEOUT_INIT_DELAY` is reported as
  `RATE_LIMITED` with `retry_after` rather than slept through.
- **`tlgr agent capabilities`** separates what this build *cannot* do (the
  layer gap) from what this account may not reach (premium, bot, admin) from
  what tlgr *will not* do (fake a read receipt, suppress typing status,
  misrepresent presence, pass an integrity attestation, execute a payment) —
  with the reason for each.
- **`tlgr schema events | config | errors | exit-codes | all`**, and
  `tlgr agent exit-codes --errors`, which prints the RPC-error taxonomy with
  the field a regex error captures (`FLOOD_WAIT_42` is a wait of 42 seconds,
  not a distinct error).
- **A production-home guard.** A tlgr home carrying a `.production` marker is
  refused unless `TLGR_ALLOW_PRODUCTION_HOME=1`: two processes on one home
  share session files, and Telegram revokes an auth key it sees two clients
  on, so a development build pointed at a live home breaks it rather than
  degrading it.

- **The `message` group and `draft`, generated from the registry.** 43
  operations, 77 command paths, 30 aliases: alongside v1's ten `message`
  verbs and three `draft` verbs, the group gains `unpin`, `link`,
  `entity list`, `preview`, `compose`, `summarize`, `translate`,
  `transcribe`, `report`, `thread list`, `view get`, `read-receipt list`,
  `scheduled send`, `dice list`, `effect list`, `game *`, `paid set`,
  `fact-check set`, `sponsored *`, `suggested *`, `thread disable` and
  `tone *`. Everything a pinned Telethon (layer 227) cannot express is
  refused with `NOT_SUPPORTED` and a reason, never silently ignored.
- **The `chat` and `folder` groups, generated from the registry.** 47
  operations: v1's `chat list/open/catchup/unread/get/archive/mute/leave/
  typing/posters` keep their paths and gain `read`, `pin`, `clear`, `delete`,
  `set`, `notify get|set`, `ttl set`, `theme list|set`, `wallpaper set`,
  `translate`, `mention list`, `badge get`, `action-bar get`,
  `autoarchive set`, `promo list`, `saved list`, `report`, `import` and
  `secret *`; `folder` is new in full (`list`, `create`, `edit`, `add`,
  `remove`, `delete`, `reorder`, `join`, `share *`, `suggested list`,
  `update list`). `chat archive` gained `--undo`, `chat mute` gained
  durations that actually work (COR-01), and every list is a signed page.
  The four secret-chat commands that need end-to-end keys are registered and
  refuse with `NOT_SUPPORTED` (exit 13) rather than pretending.
- **The `auth`, `account` and `passport` groups, generated from the registry.**
  51 operations. Logging in is now a *sequence of commands* rather than one
  held-open process: `auth send-code` writes the pending login (phone,
  `phone_code_hash`, code type) to `<account>/login-state.json` at 0600 and
  `auth verify-code` finishes it from another process, so an unattended login
  works. `auth qr` streams QR tokens and re-exports each one as it expires;
  `auth recover`, `auth resend-code`, `auth tos`, `auth login-email set`,
  `auth code list` (read the login code Telegram delivered to chat 777000 —
  which is what makes scripted multi-account onboarding possible) and
  `auth reset-account` complete the flow.
- **`account session *`** — the Devices list, with the two deadlines nobody
  can derive by hand: `deny_deadline` (when an unconfirmed login stops being
  deniable because Telegram auto-confirms it) and
  `sensitive_actions_eligible_at` (what `SESSION_TOO_FRESH_X` counts down to).
  Terminate one, several, or all others; confirm or deny a new login; approve
  another device's QR login; set per-session call/secret-chat permissions and
  the account-wide inactive-session TTL.
- **`account password *`** — 2-step verification: status, set, change,
  remove, the 7-day reset, and a temporary payment password. The SRP loop is
  written once (`inputCheckPasswordEmpty`, then refetch on `SRP_ID_INVALID`,
  because an `srp_id` is single-use) and every sensitive operation reuses it.
  `password change` **refuses** when the account holds Telegram Passport
  documents unless `--keep-passport` acknowledges the loss, because the
  secure secret is encrypted under the password and Telethon's helper drops
  it silently.
- **`account website *`, `account passkey *`** — the connected-websites list
  is a *different* list from Devices and the one people forget; passkeys are
  auditable but never creatable from here, because the server only accepts
  the relying-party id `telegram.org`.
- **`account logout`** — v1 had no way to revoke an authorization: `account
  remove` deleted the local files and left the session alive in every other
  client's Devices list forever. Logout revokes it, keeps the returned
  `future_auth_token` (0600, capped at 20) for a code-less re-login, and
  keeps the alias; `account remove --logout` does both.
- **`account check`** — the distinction `daemon status` cannot make:
  `authorized` / `revoked` / `banned` / `deactivated` / `frozen` / `offline`,
  one row per account, reported rather than raised so one dead account cannot
  hide the health of the others. `frozen` carries Telegram's own appeal URL.
- **`account export` / `account import`** — a StringSession or a session file,
  in and out. The export is a bearer credential: it goes to a 0600 file unless
  `--stdout` says printing it is intended, and the reply warns that one auth
  key on two live connections earns `AUTH_KEY_DUPLICATED`.
- **`passport *`** — list the stored documents, read what a service is asking
  for, delete documents, verify a phone or email. `passport authorize` is
  registered and refuses with `NOT_SUPPORTED`: it needs a secure-value crypto
  stack (AES-256-CBC plus a SHA-512 KDF over the cloud password) that Telethon
  does not provide, and shipping a half-correct implementation of a format
  carrying identity documents is worse than not offering it.
- **The `media`, `sticker`, `gif` and `emoji` groups.** 56 operations where v1
  had two. `media download` gains ranged and resumable reads, parallel
  connections, server-hash verification, thumbnails (including the stripped and
  vector ones, which cost no request at all), profile photos, stories, web
  files, map previews, albums, `--all` and background transfers; `media upload`
  gains albums, every media kind, spoilers, self-destruct timers, video covers,
  paid media, `--no-send` and a pre-flight against the server's own limits.
  `media get` answers "what is this" without fetching a byte, `media list` and
  `media search` are the shared-media tabs, `media export` archives a chat with
  a resumable ledger, and `media transfer list/stop/retry` is the Downloads
  panel. `sticker`/`emoji` cover sets (install, archive, reorder, search) and
  packs you own (create, add, replace, reorder, delete); `gif` covers the saved
  shelf and the inline search bot.
- **A transfer is a thing with a lifetime.** `--background` hands a download or
  upload to the daemon and returns a job id; the transfer keeps its `.part`
  file when cancelled, and a retry re-fetches the source first because a queued
  transfer is holding an expired `file_reference`.
- **The `call`, `vc` and `conference` groups.** 45 operations covering 1:1
  calls, video chats, livestreams, RTMP, live stories and conference call
  links: ring, answer, decline, hang up, rate, the Calls tab with its service
  messages decoded, incoming-call streaming, video-chat creation and
  scheduling, recording, muting and moderation, invite and speaker links, RTMP
  credentials, the in-call chat, participants, and call links. **tlgr carries
  no audio or video** — there is no tgcalls binding behind any of it — so
  every shape that could be mistaken for participation reports `media:
  "none"`, and the operations that would need a real media engine
  (`vc join --params-json`, `vc video set --screen --on`, `call signal`) take a
  payload rather than inventing one. The one thing this does better than a GUI
  is `vc download`: it cannot play a livestream and it can record one.
  Conference joining, participant removal and in-call encryption need a signed
  `e2e.chain` block, which tlgr accepts from an external implementation
  (`--block`, `--public-key`) and refuses to fake — the refusal is a usage
  error naming the missing piece, not a failed RPC.
- **`tlgr agent parity`** — coverage of the pinned feature catalog by
  priority and domain, with every uncovered id either waived to a named PR or
  reported as a gap. `--uncovered` prints the full list; `docs/reference/PARITY.md`
  is the same report, generated. Neither number is hand-maintained.
- **Generated reference docs.** `docs/reference/message.md`, `draft.md`,
  `chat.md`, `folder.md`, `auth.md`, `account.md`, `passport.md`, `media.md`,
  `sticker.md`, `gif.md`, `emoji.md`, `agent.md` and `PARITY.md` come out of
  the registry via `make docs` / `make parity`;
  `tests/test_docs_fresh.py` fails the build on a stale page, so a flag cannot
  ship undocumented.
- `tlgr agent whoami` reports `output_schema_version: 2` (§12.4), so an agent
  can tell v1 output from v2 without probing for each changed shape.
- Global flags work anywhere on the line: `tlgr agent exit-codes --json` and
  `tlgr --json agent exit-codes` are both accepted. v1 rejected the first with
  exit 2 and "No such option" (UX-01).
- Click usage errors are reported as JSON in JSON mode, with `usage` and the
  offending `field` (UX-02).
- Human tables format their values: `-` for absent, `yes`/`no` for booleans,
  joined lists, local time by recency, dot paths as columns, `--columns`,
  `--wide`, `--no-header`, and `NO_COLOR` honoured (UX-03).
- Opaque cursors are versioned, bound to an operation, page kind and account,
  given an expiry and signed. A tampered or foreign cursor is a USAGE error
  instead of a silent restart from the beginning of the list.
- `||spoiler||` and `<tg-spoiler>` produce a real spoiler entity. Telethon
  1.44 drops both silently.
- `msgspec` models for every wire shape, importable without Telethon.
- Secrets are read from `--x-env`, `--x-stdin` or `--x-file`; a secret can no
  longer be passed as a bare argument.
- Tooling: `ruff`, `mypy` (strict on the v2 modules, now including the
  transport and the daemon core), a `Makefile`, and a CI matrix over Python
  3.10–3.14 on Linux and macOS.
- **Wire protocol v2.** `POST /v1/op`, `GET /v1/events`, `GET /v1/status` and
  `POST /v1/admin/*` over a 0600 Unix socket, with NDJSON streams, a version
  handshake and a race-free daemon start. The v1 routes are served by the same
  application and the same middleware chain, so every fix below applies to
  commands that have not migrated yet.
- **Supervised account sessions.** A dropped connection is a state, not an
  exception thrown at whoever was making a request: the daemon reconnects with
  capped jittered backoff, runs `catch_up()` after every reconnect and after a
  wall-clock jump, and persists update state every minute instead of only on a
  clean shutdown.
- **An event bus.** `GET /v1/events` delivers normalised events with a
  persisted, monotonic `seq`, replay via `since`, an explicit `gap` frame when
  the replay window has passed, heartbeats every 15 s, and a `lag` frame for a
  consumer that falls behind. See `docs/design/EVENTS.md`.
- **Per-account rate limiting.** Token buckets per operation class, flood-wait
  deadlines that survive a restart, local refusal of a send that slow mode or
  an owed flood wait would reject anyway, and a circuit breaker that stops
  sending on `PEER_FLOOD`/`FROZEN_*` while leaving reads working.
- **Signed webhooks.** `X-Tlgr-Signature: sha256=<hmac>` over the exact body,
  plus `X-Tlgr-Seq` and a per-delivery id.
- `SECURITY.md` documents the threat model and states plainly that the policy
  allowlist is a usability guard, not a sandbox.
- A systemd user unit (`tlgr daemon install --systemd`), and a launchd plist
  that no longer traps the daemon into never restarting.

### Fixed

- **`daemon status` could not say the daemon was down.** `DaemonStatus`
  inherited `omit_defaults=True`, and for a stopped daemon every field equals
  its default, so the result encoded to `{}`: human mode printed nothing,
  `--json` printed an empty object, and `status["running"]` raised a KeyError
  for the one caller the flag exists for. The offline result now fills in the
  socket it asked and the Telethon layer, so "not running" also says where it
  looked. `HealthSummary` behind `tlgr status` had the same shape and the same
  fix.
- **`chat.list` repeated its first page instead of paging.**
  `messages.getDialogs` resolves its cursor against `offset_peer`, and both
  places that built one used `access_hash=0`. A hashless peer does not
  resolve, so the server answered from the top of the list rather than from
  the cursor. `fetch_dialogs` now returns the entity map that every reply
  already carries, and both cursor builders use it. Measured on a live
  936-dialog account at 100 rows per page: 34 rows in one page before, 600+
  across six pages after. Two related enumeration limits remain and are noted
  in the code: the `fetch_all` walk in `_all_dialogs` has a separate stall,
  and `has_more` is computed after the type filter, so a filtered page can
  read as the last one.
- **A paginated operation with no rows answers `[]`, not `{}`.** `Page.items`
  defaults to an empty list and models omit defaults, so an empty page encoded
  to `{}` and the envelope left `result` as an empty *object* — `for row in
  result` then iterated dict keys and reported nothing wrong. Every paginated
  operation now answers with a list. No correct consumer could have depended
  on the old shape, so this is a fix rather than a breaking change.
- **`from tlgr.models import DraftCleared` raised ImportError.** The name was
  in `__all__` but never imported.

- `tlgr account add` left the Telethon session database world-readable (0644
  under a default umask) while `account import` chmod-ed it to 0600. A session
  file is a complete account credential; both paths now secure the database
  and every sqlite sibling Telethon creates.
- `account info` and `account sync` ignored the global `-a/--account` and
  acted on the *active* account instead — and `sync` writes, so a stored
  profile record was overwritten under an alias the caller never named. Every
  account operation now resolves the alias in one place: positional, then
  `-a`, then the active account.
- A test that forgot the `tlgr_home` fixture operated on the developer's real
  `~/.tlgr`. `tests/conftest.py` now points `TLGR_HOME` at a throwaway
  directory whenever it is unset.
- **`tlgr watch` no longer polls.** v1 asked the daemon for `chat list` every
  two seconds and then `message list` per chat — thirty round trips a minute
  whether or not anything happened — and could only ever report new messages.
  An edit, a deletion, a read receipt, a reaction and every service message
  were invisible.
- **`tlgr daemon status` distinguishes alive from working.** v1 reported the
  clients the daemon *held*, so a client whose connection had died was still
  listed and the daemon still called itself healthy (COR-13, COR-37).
- **A config key with a typo is an error, not a default.** v1 read the file
  with `raw.get(key, default)` at every call site, so a misspelled key or a
  wrong type silently did nothing.
- **An unknown event name is refused where it is written.** `jobs.yaml` and
  `webhook.toml` dropped a name they did not recognise, so a typo produced a
  job or a webhook that never fired and never said why.
- **An empty paginated result is `[]`.** It was the page object itself, which
  reads as one row of metadata.
- **`sync difference` matched the wrong TL class names**, so every reply
  looked like a slice and the probe looped.

- `.gitignore`'s blanket `*.yaml` rule was swallowing `.github/workflows`
  siblings, documentation YAML and test fixtures (PKG-04).
- Errors raised anywhere now map to the exit-code table in one place, so an
  unclassified failure can no longer arrive as a plausible-looking wrong exit
  (COR-06). On the v1 IPC surface an unrecognised failure is now `GENERIC`
  (exit 1) rather than `IPC_ERROR` (exit 12), which claimed the daemon
  connection had failed when it had not.
- **A Persian search query arrives.** Request bodies are JSON encoded with
  msgspec and query strings are built with `urlencode`, over `http.client`
  instead of a hand-written request line. Text containing non-ASCII
  characters, spaces, `#`, `&` or `+` reached the daemon corrupted or
  truncated before this (COR-04, COR-31, COR-32).
- **`chat mute <seconds>` actually mutes.** The deadline was built from the
  event loop's *monotonic* clock, so on a freshly started daemon `now + 3600`
  was a moment in 1970 — in the past — and every timed mute silently did
  nothing while reporting success. The effective `mute_until` is now returned
  (COR-01).
- **`--flood-wait-max` does something.** It reached the daemon and was
  ignored; it is now applied per request, on the generated commands and on the
  hand-written v1 routes (COR-15).
- **The daemon never picks an account for you.** v1 used "whichever alias came
  first out of a `set`", so a two-account user could send from the wrong
  identity with no signal. The CLI resolves the account (`-a` → `TLGR_ACCOUNT`
  → `[accounts] default` → active alias) and the daemon answers
  `ACCOUNT_REQUIRED` when it was not given one (COR-02).
- **Two `tlgr` commands cannot start two daemons.** The spawn is serialised
  behind a lock, readiness is an HTTP 200 rather than the socket file
  appearing, a live process's socket and pid file are never removed, and
  `PermissionError` from `kill(pid, 0)` is no longer read as "not running"
  (COR-14).
- **Two coroutines cannot open one session file.** `SessionManager` holds a
  per-alias lock with a double check, and the daemon holds a `flock` on the
  session file for the account's lifetime, so tlgr can no longer race itself
  into `AUTH_KEY_DUPLICATED` (COR-12).
- **A dead connection is reported as dead.** An account whose transport
  dropped is `degraded` and answers `RETRYABLE` (exit 8) with a hint; a
  revoked one is `needs_login` and answers `SESSION_ERROR` (exit 4).
  `Cannot send requests while disconnected` no longer reaches a user, and
  `tlgr daemon status` no longer reports a fully dead daemon as healthy
  (COR-13).
- **A slow webhook no longer makes every account deaf.** Delivery moved off
  the Telethon update loop onto a bounded worker pool; one unreachable
  endpoint could previously hold the loop for ~97 s (ROB-02). A payload that
  cannot be serialised is logged as a bug rather than retried three times and
  dead-lettered as a delivery failure (COR-07).
- **The daemon does not stop in the middle of your request.** Idle accounting
  counts in-flight requests, open event streams, file transfers, running jobs
  and an enabled webhook; `idle_timeout` is forced to 0 under launchd/systemd
  and with a webhook enabled, and shutdown drains in-flight work rather than
  cancelling it (COR-08, COR-11, COR-39).
- **The socket is `srw-------`.** It was `srwxrwxrwx`, with no authentication
  at all. The daemon sets `umask(0o077)` before creating anything, checks peer
  credentials on every connection, audits `~/.tlgr` at start and refuses to
  run on a world-readable session file (SEC-01).
- An account alias is validated before it becomes part of a path, and reading
  an account no longer creates its directory (SEC-02).
- The policy allowlist is enforced in the daemon, by canonical operation id,
  so an alias cannot be used to get past it (SEC-04).
- The access log is off, logs are 0600, rotating and redacted by allow-list —
  including after a rollover — and dead letters are 0600, rotated and capped
  (SEC-05, SEC-06).
- Every file carrying a secret is written through one `write_private()` that
  chmods before it renames, so nothing is briefly world-readable (SEC-07).
- A message that is not bound to a client — every message built from a raw
  `Updates` reply, including the one `message send` returns — reported empty
  text and no sender. Both are now derived.
- **`message search --cursor` returns the next page.** v1 restarted from the
  most recent match on every call, so a walk over a long result set looped
  forever. Cursors are opaque, signed and bound to the operation, page kind
  and account (COR-05).
- **`draft list` reports a marked chat id.** v1 printed the raw entity id, so
  a draft in a channel and a draft in a user chat could carry the same number;
  `raw_id` keeps the old value beside it (COR-10, for `draft` — `chat` follows
  in PR-3).
- **Flags that parsed and did nothing now do something.** `--dry-run` is
  enforced by the dispatcher for every mutating operation rather than by each
  command remembering to check it, and the confirmation prompt is derived from
  `destructive` on the spec (COR-16, COR-17).
- **A request body that does not fit its operation is a usage error naming the
  field**, decoded once by msgspec instead of by whichever `ctx.params` lookup
  ran first (COR-30). A peer reference on the wire is parsed by the same
  parser the CLI uses, so `/v1/op` and `tlgr` cannot disagree about what a
  `-100…` id means.
- **`agent whoami` answers without a daemon** and reports what it actually
  knows rather than a partly-filled shape (COR-34).
- Every timestamp in the new models goes through `core/timefmt`, so there is
  one format and one parser rather than a `str(datetime)` per call site
  (COR-35).
- An operation that legitimately finds nothing exits 3 (`EMPTY`) because its
  spec says so, not because a command remembered to check the length
  (COR-36).
- `GET /v1/status` reports `ready`, `version` and `protocol`, and the client
  performs a version handshake and restarts a stale daemon exactly once
  (COR-37, COR-38).
- One logging handler is installed instead of one per call, background task
  references are held so a task cannot be garbage-collected mid-flight, and
  the `ctx.params` bug is gone with the hand-written tree (COR-40, COR-41,
  COR-42).
- Webhook deliveries are signed (`X-Tlgr-Signature`), carry a monotonic
  `X-Tlgr-Seq` and a per-delivery id, and their dead-letter file is 0600 and
  rotated (SEC-08).

### Removed

- **`message.react` as an operation id.** It is `reaction.add`, and both v1
  paths still resolve to it. `models.ReactResult` went with it; the reaction
  group answers with `models.reaction.ReactionResult`, which adds `mine` — the
  full set of reactions this account holds after the call, which is what the
  next `sendReaction` has to resend.

- **The second implementation of the "Hide Stories" toggle.** `story hide`
  owns it, and `tlgr user hide-stories` is declared as its legacy path rather
  than kept as an operation of its own — one alias, one implementation.
  `tlgr user get` still reports `stories_hidden`.

- The dead `jobs.toml` job engine in `core/config.py` (`load_jobs`,
  `save_jobs`, `JobConfig`, `DestinationConfig`, …). It had no callers left;
  jobs are `jobs.yaml`, parsed by `gateway/config.py` (MNT-04).
- The `tqdm` dependency. It was pulled in for a progress bar that no command
  drew; a CLI whose output is meant to be parsed should not print one to
  stderr by default (MNT-04).
- `tlgr/cli/message.py` and `tlgr/cli/draft.py`, and their `EXAMPLE_RESPONSES`
  entries. The generated group replaces them outright — §12.4 forbids a group
  being defined in both places, and a start-up assertion enforces it.
- **The whole v1 surface.** `tlgr/cli/legacy/` (the hand-written command
  package), `tlgr/daemon/ipc.py` (the v1 route table), `tlgr/ipc_client.py`
  and `transport.legacy_request` (the shim those routes were reached
  through), and `tlgr/core/client.py` (`ClientWrapper`). Every documented v1
  command path is still invocable as a `legacy_paths` alias on the operation
  that replaced it, and `tests/test_agentmd_compat.py` walks the list. What is
  gone is the *second* way to reach Telegram: the daemon serves `/v1/*` only,
  so the peer-uid check, the policy allowlist, the version handshake, the
  flood budget and the §7.2 error classification apply to every command
  without exception.
- **`Daemon.status()`**, v1's `/daemon/status` body. Nothing has served it
  over HTTP since the update-transport groups landed; `daemon status` answers
  from the per-account state machine, which is where the COR-37 fix now lives.
- **The transport-level `flood_wait_max` default.** It existed because the
  hand-written commands did not thread the flag into their own request bodies
  (COR-15); every command threads it now.
