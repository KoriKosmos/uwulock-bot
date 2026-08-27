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
| `/uwulock <member> [style] [duration]` | Locks a member. Announced publicly. |
| `/uwuunlock <member>` | Releases them. |
| `/uwustyle <member> <style>` | Changes how an already-locked member is mangled. |
| `/uwulocked` | Lists who is locked, in what style, with time left. |
| `/uwuescape` | Locked members roll to free themselves. |

All of them except `/uwuescape` require **Manage Messages**, and follow role hierarchy: you cannot
lock someone whose top role is equal to or above your own, and only the owner
can lock the owner. You can always lock yourself.

`/uwuescape` is deliberately ungated: it is the one command a locked member
is meant to reach, and it only ever affects themselves.

Anyone listed in `UWULOCK_OVERRIDE_IDS` skips all of that — Manage Messages,
hierarchy, and the owner protection — in every server the bot is in. Bots stay
unlockable even then, because a webhook cannot reproduce a bot message.

## Styles

A lock carries a style, chosen when it is set and changeable afterwards with
`/uwustyle`.

| Style | Sample |
| --- | --- |
| `uwu` | Hewwo thewe! I wuv dis channyew. uwu |
| `mock` | HeLlO THeRE! i LoVe tHiS cHAnNel. |
| `vapor` | Ｈｅｌｌｏ　ｔｈｅｒｅ！ |
| `clap` | Hello 👏 there! 👏 I 👏 love 👏 this 👏 channel. |
| `smol` | ʰᵉˡˡᵒ ᵗʰᵉʳᵉ! ⁱ ˡᵒᵛᵉ ᵗʰⁱˢ ᶜʰᵃⁿⁿᵉˡ. |
| `hulk` | HULK THINK MEETING AT THREE. HULK SMASH! |
| `batman` | I WILL FIND THEM... I'M BATMAN. |
| `cap` | That is a darn shame. Language! |
| `logan` | Ya are talkin' 'bout fightin' yer bub, awright? |
| `chaos` | A different one of the above for every message. |

The first five mangle spelling. The four character voices rewrite vocabulary
and cadence instead — Hulk drops articles and the copula, Cap softens
profanity and says *Language!* when he had to, Logan drops his g's — so a
line with nothing to rewrite comes back as it was, on purpose.

Every style routes through `protect.py`, so links, mentions, custom emoji and
code survive all of them. Adding one means writing the function and adding a
`Style` to `STYLES` in `styles.py`; nothing else changes.

## Timed locks and escaping

`/uwulock @someone 30m` releases them automatically. Durations look like
`30m`, `2h`, `1d` or `1h30m`, from 10 seconds up to 7 days; leave it out for
an indefinite lock. Expiry is decided whenever a lock is read, so a lock that
ran out while the bot was down comes back released rather than overstaying.

A locked member can `/uwuescape` to roll for their freedom — 15% at first,
climbing 10 points per failed roll to a 75% ceiling, with a five-minute
cooldown between attempts. It never reaches certainty: escaping is luck, not
patience.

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
| `uwulock/protect.py` | What no transform may touch: links, mentions, code. |
| `uwulock/uwuify.py` | The uwu transform. Pure functions, no Discord types. |
| `uwulock/styles.py` | The other transforms, and the registry naming them. |
| `uwulock/duration.py` | Parsing `1h30m`, rendering "29m left". |
| `uwulock/state.py` | Who is locked, in what style, until when. |
| `uwulock/relay.py` | Finding, caching and sending through webhooks. |
| `uwulock/bot.py` | Client, slash commands, the message listener. |

Adding another text transform means writing one function and adding a `Style`
to the registry in `styles.py`; nothing about the relay or the store has to
change.
