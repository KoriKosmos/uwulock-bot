"""The bot itself: slash commands to lock, and the listener that does the work."""

import asyncio
import logging
import os
import random
import time

import discord
from discord import app_commands

from . import duration as duration_mod
from . import styles
from .relay import WebhookRelay
from .state import LockStore

log = logging.getLogger("uwulock.bot")

# Where the lock state lives. Overridable because in the container it has to
# sit on a mounted volume, not inside the image.
DEFAULT_STATE_PATH = "state/locks.json"

# How often the sweeper looks for locks that have run out. Expiry is enforced
# on read regardless, so this only controls how promptly a release is
# announced, not whether it happens.
SWEEP_SECONDS = 20

# /uwuescape: the roll a locked user can make to free themselves.
ESCAPE_BASE_CHANCE = 0.15
# Each failed roll adds this much, so a run of bad luck cannot last forever.
ESCAPE_PITY = 0.10
ESCAPE_MAX_CHANCE = 0.75
# Long enough that spamming the command is not a strategy.
ESCAPE_COOLDOWN = 300


def parse_override_ids(raw):
    """Parse UWULOCK_OVERRIDE_IDS into a set of user IDs.

    Comma-separated. Anyone listed bypasses every gate on the lock commands:
    the Manage Messages check, role hierarchy, and the owner protection.
    """
    if not raw:
        return frozenset()
    ids = set()
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            ids.add(int(part))
        except ValueError:
            log.warning("ignoring non-numeric override id %r", part)
    return frozenset(ids)


class UwuLockBot(discord.Client):
    def __init__(self, state_path=None, dev_guild_id=None, override_ids=None):
        intents = discord.Intents.default()
        # Privileged, and must also be ticked in the developer portal. Without
        # it every message arrives with empty content and the bot silently
        # reposts nothing.
        intents.message_content = True
        super().__init__(intents=intents)

        self.tree = app_commands.CommandTree(self)
        self.locks = LockStore(state_path or DEFAULT_STATE_PATH)
        self.relay = WebhookRelay(self)
        self.dev_guild_id = dev_guild_id
        self.override_ids = frozenset(override_ids or ())
        self._sweeper = None
        if self.override_ids:
            log.info("override configured for %d user(s)", len(self.override_ids))
        register_commands(self)

    async def setup_hook(self):
        # Global commands can take up to an hour to appear. Copying them to one
        # guild makes them available immediately, which is the difference
        # between a usable dev loop and guessing.
        if self.dev_guild_id:
            guild = discord.Object(id=self.dev_guild_id)
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
            log.info("commands synced to dev guild %s", self.dev_guild_id)
        else:
            await self.tree.sync()
            log.info("commands synced globally")

        self._sweeper = asyncio.create_task(self._sweep_expired())

    async def on_ready(self):
        log.info("connected as %s (%s)", self.user, self.user.id)

    async def _sweep_expired(self):
        """Release timed locks and say so where the lock was announced.

        The store already refuses to enforce an expired lock, so this loop is
        about the announcement and about not leaving dead records on disk. It
        deliberately never dies: one bad guild must not stop every other
        release, so failures are logged and the loop carries on.
        """
        await self.wait_until_ready()
        while not self.is_closed():
            try:
                for guild_id, user_id, record in self.locks.expired():
                    self.locks.unlock(guild_id, user_id)
                    log.info("timed lock on %s in %s expired", user_id, guild_id)
                    await self._announce_release(record, user_id)
            except Exception:  # noqa: BLE001 — a sweeper that dies is worse
                log.exception("sweep failed; continuing")
            await asyncio.sleep(SWEEP_SECONDS)

    async def _announce_release(self, record, user_id):
        """Best effort. A missing channel is not worth a stack trace."""
        channel_id = record.get("channel")
        if channel_id is None:
            return
        channel = self.get_channel(int(channel_id))
        if channel is None:
            return
        try:
            await channel.send(
                f"<@{user_id}>'s uwulock has run out. They are free.",
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except discord.HTTPException as exc:
            log.info("could not announce release in %s: %s", channel_id, exc)

    async def on_message(self, message):
        if not self._should_uwulock(message):
            return

        style = self.locks.style_for(message.guild.id, message.author.id)
        content = styles.apply_style(style, message.content)

        # Repost first. If it fails — no Manage Webhooks, webhook cap reached —
        # the original must survive, or the bot eats messages and says nothing.
        if not await self.relay.repost(message, content):
            return

        try:
            await message.delete()
        except discord.Forbidden:
            log.warning(
                "reposted in #%s but cannot delete originals (missing Manage "
                "Messages) — messages will appear twice",
                message.channel,
            )
        except discord.NotFound:
            pass  # Already gone; someone else deleted it first.

    def _should_uwulock(self, message):
        if message.guild is None:
            return False
        # webhook_id catches our own reposts. Without this the bot uwuifies its
        # own output forever.
        if message.webhook_id is not None or message.author.bot:
            return False
        if not self.locks.is_locked(message.guild.id, message.author.id):
            return False
        # Nothing to repost: system messages, sticker-only messages, polls.
        # Deleting those would destroy content the bot cannot reproduce.
        return bool(message.content or message.attachments)


def _may_target(interaction, member, override_ids=frozenset()):
    """Whether the caller is allowed to lock `member`. Returns a reason or None.

    Mirrors how Discord gates its own moderation actions: role hierarchy
    applies, so this cannot be used against someone who outranks you — unless
    the caller is in `override_ids`, who answer to neither hierarchy nor the
    owner protection.
    """
    if member.bot:
        return "Bots can't be uwulocked."
    # Checked before the owner branches on purpose: an override outranks the
    # server owner, so it has to win before the owner is protected.
    if interaction.user.id in override_ids:
        return None
    if member == interaction.user:
        return None  # Locking yourself is allowed. Enjoy.
    # Compare IDs, not Member objects: guild.owner is a member-cache lookup and
    # the members intent is off, so it is None unless the owner happens to be
    # cached. That silently dropped both of these branches.
    owner_id = interaction.guild.owner_id
    if interaction.user.id == owner_id:
        return None
    if member.id == owner_id:
        return "You can't uwulock the server owner."
    if member.top_role >= interaction.user.top_role:
        return "You can't uwulock someone with a role equal to or above yours."
    return None


# Built once at import: Discord wants the option list up front, and the
# registry is static.
STYLE_CHOICES = [
    app_commands.Choice(name=label, value=name)
    for name, label in styles.choices()
]


def _style_label(name):
    if name == styles.CHAOS:
        return "chaos"
    return styles.STYLES.get(name, styles.STYLES[styles.DEFAULT_STYLE]).label


def _describe_lock(user_id, record, now=None):
    """One line for /uwulocked: who, in what style, for how much longer."""
    line = f"- <@{user_id}> — {_style_label(record.get('style'))}"
    until = record.get("until")
    if until is None:
        return line
    left = until - (now if now is not None else time.time())
    return f"{line}, {duration_mod.humanise(left)} left"


def _escape_chance(attempts):
    """Odds of this roll succeeding, improving with each previous failure."""
    return min(ESCAPE_MAX_CHANCE, ESCAPE_BASE_CHANCE + ESCAPE_PITY * attempts)


def register_commands(bot):
    """Attach the slash commands to the bot's tree.

    Every command is gated on Manage Messages twice over: default_permissions
    hides it from members who lack the permission, and the runtime check
    re-verifies, because default_permissions is only a default — a server admin
    can override it in the integrations menu.
    """

    @bot.tree.command(
        name="uwulock",
        description="Uwuify everything a member says until they're unlocked.",
    )
    @app_commands.describe(
        member="Who to uwulock",
        style="How their messages get mangled. Defaults to uwu.",
        duration="How long, e.g. 30m, 2h, 1h30m. Leave out for indefinite.",
    )
    @app_commands.choices(style=STYLE_CHOICES)
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.guild_only()
    async def uwulock_cmd(
        interaction: discord.Interaction,
        member: discord.Member,
        style: app_commands.Choice[str] = None,
        duration: str = None,
    ):
        if (
            interaction.user.id not in bot.override_ids
            and not interaction.user.guild_permissions.manage_messages
        ):
            await interaction.response.send_message(
                "You need Manage Messages to use this.", ephemeral=True
            )
            return

        refusal = _may_target(interaction, member, bot.override_ids)
        if refusal:
            await interaction.response.send_message(refusal, ephemeral=True)
            return

        try:
            seconds = duration_mod.parse(duration)
        except duration_mod.BadDuration as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
            return

        style_name = style.value if style else styles.DEFAULT_STYLE
        until = time.time() + seconds if seconds else None

        if not bot.locks.lock(
            interaction.guild.id,
            member.id,
            style=style_name,
            until=until,
            by=interaction.user.id,
            channel=interaction.channel_id,
        ):
            await interaction.response.send_message(
                f"{member.display_name} is already uwulocked. "
                f"Use `/uwustyle` to change how.",
                ephemeral=True,
            )
            return

        log.info(
            "%s locked %s in guild %s (style=%s, for=%s)",
            interaction.user.id, member.id, interaction.guild.id,
            style_name, seconds,
        )
        detail = f" in **{_style_label(style_name)}**"
        if seconds:
            detail += f" for {duration_mod.humanise(seconds)}"
        # Public on purpose: an impersonation-shaped feature should not be
        # usable silently.
        await interaction.response.send_message(
            f"{member.mention} has been uwulocked{detail}. owo",
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @bot.tree.command(name="uwuunlock", description="Release a member from uwulock.")
    @app_commands.describe(member="Who to release")
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.guild_only()
    async def uwuunlock_cmd(interaction: discord.Interaction, member: discord.Member):
        if (
            interaction.user.id not in bot.override_ids
            and not interaction.user.guild_permissions.manage_messages
        ):
            await interaction.response.send_message(
                "You need Manage Messages to use this.", ephemeral=True
            )
            return

        if not bot.locks.unlock(interaction.guild.id, member.id):
            await interaction.response.send_message(
                f"{member.display_name} isn't uwulocked.", ephemeral=True
            )
            return

        log.info(
            "%s unlocked %s in guild %s",
            interaction.user.id, member.id, interaction.guild.id,
        )
        await interaction.response.send_message(
            f"{member.mention} has been released.",
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @bot.tree.command(
        name="uwustyle", description="Change how an already-locked member is mangled."
    )
    @app_commands.describe(member="Who to restyle", style="The new style")
    @app_commands.choices(style=STYLE_CHOICES)
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.guild_only()
    async def uwustyle_cmd(
        interaction: discord.Interaction,
        member: discord.Member,
        style: app_commands.Choice[str],
    ):
        if (
            interaction.user.id not in bot.override_ids
            and not interaction.user.guild_permissions.manage_messages
        ):
            await interaction.response.send_message(
                "You need Manage Messages to use this.", ephemeral=True
            )
            return

        # Restyling is as strong as locking — it decides what words come out
        # under someone's name — so it answers to the same hierarchy.
        refusal = _may_target(interaction, member, bot.override_ids)
        if refusal:
            await interaction.response.send_message(refusal, ephemeral=True)
            return

        if not bot.locks.set_style(interaction.guild.id, member.id, style.value):
            await interaction.response.send_message(
                f"{member.display_name} isn't uwulocked.", ephemeral=True
            )
            return

        log.info(
            "%s restyled %s to %s in guild %s",
            interaction.user.id, member.id, style.value, interaction.guild.id,
        )
        await interaction.response.send_message(
            f"{member.mention} is now **{_style_label(style.value)}**.",
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @bot.tree.command(
        name="uwuescape", description="Roll to free yourself. Odds improve as you fail."
    )
    @app_commands.guild_only()
    async def uwuescape_cmd(interaction: discord.Interaction):
        # Deliberately ungated: this is the one command a locked member is
        # meant to be able to reach, and it only ever affects themselves.
        record = bot.locks.record_for(interaction.guild.id, interaction.user.id)
        if record is None:
            await interaction.response.send_message(
                "You're not uwulocked. Nothing to escape.", ephemeral=True
            )
            return

        now = time.time()
        last = record.get("last_attempt")
        if last is not None and now - last < ESCAPE_COOLDOWN:
            wait = duration_mod.humanise(ESCAPE_COOLDOWN - (now - last))
            await interaction.response.send_message(
                f"Still catching your breath. Try again in {wait}.", ephemeral=True
            )
            return

        attempts = record.get("attempts", 0)
        chance = _escape_chance(attempts)
        if random.random() >= chance:
            attempts = bot.locks.note_attempt(
                interaction.guild.id, interaction.user.id, now=now
            )
            odds = round(_escape_chance(attempts) * 100)
            # Their own style, because being told you failed in the voice the
            # lock gave you is the joke working as intended.
            taunt = styles.apply_style(
                record.get("style"), "So close! Not this time."
            )
            await interaction.response.send_message(
                f"{taunt} (next roll: {odds}%)", ephemeral=True
            )
            return

        bot.locks.unlock(interaction.guild.id, interaction.user.id)
        log.info(
            "%s escaped in guild %s after %d failed roll(s)",
            interaction.user.id, interaction.guild.id, attempts,
        )
        rolls = "first try" if attempts == 0 else f"{attempts + 1} tries"
        await interaction.response.send_message(
            f"{interaction.user.mention} broke free on the {rolls}. Congratulations.",
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @bot.tree.command(
        name="uwulocked", description="List everyone currently uwulocked here."
    )
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.guild_only()
    async def uwulocked_cmd(interaction: discord.Interaction):
        locked = bot.locks.locked_in(interaction.guild.id)
        if not locked:
            await interaction.response.send_message(
                "Nobody is uwulocked here.", ephemeral=True
            )
            return

        lines = "\n".join(_describe_lock(user_id, record) for user_id, record in locked)
        await interaction.response.send_message(
            f"Currently uwulocked:\n{lines}",
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )


def run():
    """Entry point. Reads config from the environment and blocks forever."""
    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
    )

    token = os.environ.get("DISCORD_TOKEN")
    if not token:
        raise SystemExit("DISCORD_TOKEN is not set")

    dev_guild = os.environ.get("DEV_GUILD_ID")
    bot = UwuLockBot(
        state_path=os.environ.get("UWULOCK_STATE"),
        dev_guild_id=int(dev_guild) if dev_guild else None,
        override_ids=parse_override_ids(os.environ.get("UWULOCK_OVERRIDE_IDS")),
    )
    # log_handler=None keeps discord.py from installing its own handler on top
    # of the one configured above, which would double every line.
    bot.run(token, log_handler=None)
