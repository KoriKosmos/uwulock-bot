# uwulock-bot

A small Discord bot that "uwulocks" a member: while someone is locked, the bot
deletes each message they send and immediately reposts it through a channel
webhook — same display name, same avatar — with the text uwuified.

The webhook is the whole trick. A normal bot reply would read as the bot
talking *about* someone; a webhook message renders as though they said it
themselves, which is the joke.

```
<Alice> Hello there, I love this channel!
   ↓
<Alice> Hewwo thewe, I wuv dis channyew! uwu
```

## Commands

| Command | What it does |
| --- | --- |
| `/uwulock <member>` | Locks a member. Announced publicly. |
| `/uwuunlock <member>` | Releases them. |
| `/uwulocked` | Lists everyone locked in the server (only you see it). |

All three require **Manage Messages**, and follow role hierarchy: you cannot
lock someone whose top role is equal to or above your own, and only the owner
can lock the owner. You can always lock yourself.

Anyone listed in `UWULOCK_OVERRIDE_IDS` skips all of that — Manage Messages,
hierarchy, and the owner protection — in every server the bot is in. Bots stay
unlockable even then, because a webhook cannot reproduce a bot message.

## What it deliberately does not do

- **Reposts never ping.** Mentions still render as mentions, but
  `allowed_mentions` is empty, so a locked user cannot be used to mass-ping.
- **Links, mentions, custom emoji and code blocks pass through untouched.**
  A uwuified URL stops resolving, which is broken rather than funny.
- **Nothing is deleted until the repost succeeds.** If the bot is missing
  Manage Webhooks, the original message just stays as it was.
- **Messages it cannot reproduce are left alone** — sticker-only messages and
  polls cannot be sent through a webhook, so they are not deleted either.

## Setting up the Discord application

1. Create an application at <https://discord.com/developers/applications>.
2. **Bot → Privileged Gateway Intents →** enable **Message Content Intent**.
   Without it every message arrives empty and the bot reposts nothing.
3. **Bot → Reset Token**, and copy it into `.env`.
4. Invite it with the `bot` and `applications.commands` scopes and these
   permissions: **Manage Webhooks**, **Manage Messages**, **Send Messages**,
   **Read Message History**.

## Deploying

```sh
cp .env.example .env      # then paste the token in
docker compose up -d --build
docker compose logs -f
```

Slash commands sync globally on first start, which Discord can take up to an
hour to propagate. Set `DEV_GUILD_ID` in `.env` to a server ID and they appear
in that server instantly instead.

State lives in the `uwulock_state` volume, so locks survive restarts, rebuilds
and `docker compose down`. To wipe it: `docker compose down -v`.

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `DISCORD_TOKEN` | — | Required. Bot token. |
| `DEV_GUILD_ID` | unset | Sync commands to one server instantly. |
| `UWULOCK_STATE` | `/data/locks.json` | Where locks are persisted. |
| `UWULOCK_OVERRIDE_IDS` | unset | Comma-separated user IDs that bypass every gate below. |
| `LOG_LEVEL` | `INFO` | `DEBUG` also logs the gateway; very noisy. |

## Development

```sh
pip install -r requirements-dev.txt
python -m pytest tests/ -q
python -m uwulock            # needs DISCORD_TOKEN in the environment
```

The layout is deliberately split so features can be added without touching the
plumbing:

| Module | Responsibility |
| --- | --- |
| `uwulock/uwuify.py` | Text transform. Pure functions, no Discord types. |
| `uwulock/state.py` | Who is locked, persisted to JSON. |
| `uwulock/relay.py` | Finding, caching and sending through webhooks. |
| `uwulock/bot.py` | Client, slash commands, the message listener. |

Adding another text transform means adding a module beside `uwuify.py` and a
choice of which to apply; nothing about the relay or the store has to change.
