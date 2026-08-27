"""Reposting a message as its author, through a channel webhook.

Webhooks are the only way to put a message in a channel under someone else's
name and avatar. A bot message quoting the user would read as the bot talking
*about* them; a webhook message reads as though they said it, which is the
entire point of the feature.

Discord caps a channel at 15 webhooks, so the bot creates exactly one per
channel, named WEBHOOK_NAME, and reuses it forever after.
"""

import logging

import discord

log = logging.getLogger("uwulock.relay")

# Also how the bot recognises its own webhook on restart, so identify it
# clearly rather than leaving it as the default "Captain Hook".
WEBHOOK_NAME = "uwulock"

# Discord's hard cap on message content. Longer reposts are split rather than
# truncated — silently dropping the end of someone's message is worse than
# sending two.
MESSAGE_LIMIT = 2000

# Attachments above this are relinked rather than re-uploaded. The webhook
# upload limit depends on the guild's boost tier and there is no reliable way
# to ask for it, so this is the unboosted floor with room to spare.
ATTACHMENT_LIMIT = 8 * 1024 * 1024

# Nothing reposted through a webhook is allowed to ping. The text still *looks*
# like a mention, which is what matters for the joke, but a locked user cannot
# be used to mass-ping a server.
NO_PINGS = discord.AllowedMentions.none()


def _webhook_target(channel):
    """Threads cannot own webhooks; their parent channel does."""
    if isinstance(channel, discord.Thread):
        return channel.parent
    return channel


def split_content(text, limit=MESSAGE_LIMIT):
    """Break `text` into chunks under `limit`, preferring newline boundaries."""
    if not text:
        return []

    chunks = []
    while len(text) > limit:
        # Break at the last newline in range, or failing that the last space,
        # so a split does not land mid-word.
        split_at = text.rfind("\n", 0, limit)
        if split_at <= 0:
            split_at = text.rfind(" ", 0, limit)
        if split_at <= 0:
            split_at = limit
        chunks.append(text[:split_at])
        text = text[split_at:].lstrip("\n")
    if text:
        chunks.append(text)
    return chunks


class WebhookRelay:
    """Finds, creates and caches the per-channel webhook used for reposts."""

    def __init__(self, bot):
        self.bot = bot
        # channel id -> Webhook. Only ever grows; a bot in enough channels to
        # make that matter has bigger problems.
        self._cache = {}

    async def _webhook_for(self, channel):
        """The bot's webhook in `channel`, reused or created. None on failure."""
        target = _webhook_target(channel)
        if target is None:
            return None

        cached = self._cache.get(target.id)
        if cached is not None:
            return cached

        try:
            existing = await target.webhooks()
        except discord.Forbidden:
            log.warning(
                "missing Manage Webhooks in #%s (%s); cannot repost",
                target, target.id,
            )
            return None
        except discord.HTTPException as exc:
            log.warning("could not list webhooks in #%s: %s", target, exc)
            return None

        # Match on both name and ownership: another bot may well have left a
        # webhook called "uwulock" behind, and editing someone else's is rude
        # and, more practically, not permitted.
        for webhook in existing:
            if webhook.name == WEBHOOK_NAME and webhook.user == self.bot.user:
                self._cache[target.id] = webhook
                return webhook

        try:
            webhook = await target.create_webhook(
                name=WEBHOOK_NAME, reason="uwulock message relay"
            )
        except discord.Forbidden:
            log.warning("not allowed to create a webhook in #%s", target)
            return None
        except discord.HTTPException as exc:
            # Most likely the 15-webhook cap.
            log.warning("could not create a webhook in #%s: %s", target, exc)
            return None

        self._cache[target.id] = webhook
        return webhook

    def forget(self, channel_id):
        """Drop a cached webhook — it was deleted underneath us."""
        self._cache.pop(channel_id, None)

    async def _collect_files(self, message):
        """Re-upload what we can; return the rest as links to append."""
        files, relinked = [], []
        for attachment in message.attachments:
            if attachment.size > ATTACHMENT_LIMIT:
                relinked.append(attachment.url)
                continue
            try:
                files.append(await attachment.to_file())
            except discord.HTTPException as exc:
                log.warning("could not re-upload %s: %s", attachment.filename, exc)
                relinked.append(attachment.url)
        return files, relinked

    async def repost(self, message, content):
        """Send `content` to the message's channel as the message's author.

        Returns True if anything was sent, so the caller knows whether it is
        safe to delete the original.
        """
        webhook = await self._webhook_for(message.channel)
        if webhook is None:
            return False

        files, relinked = await self._collect_files(message)
        if relinked:
            content = "\n".join([content, *relinked]).strip()

        chunks = split_content(content)
        if not chunks and not files:
            return False

        author = message.author
        # send() rejects thread= for a non-thread channel, so only pass it when
        # the message really is in one.
        thread = (
            message.channel
            if isinstance(message.channel, discord.Thread)
            else discord.utils.MISSING
        )

        # Attachments ride along with the final chunk so they appear after the
        # full text rather than interrupting it.
        for index, chunk in enumerate(chunks or [""]):
            is_last = index == len(chunks or [""]) - 1
            try:
                await webhook.send(
                    content=chunk or discord.utils.MISSING,
                    username=author.display_name,
                    avatar_url=author.display_avatar.url,
                    files=files if is_last else [],
                    thread=thread,
                    allowed_mentions=NO_PINGS,
                    wait=True,
                )
            except discord.NotFound:
                # Someone deleted the webhook. Drop it and let the next message
                # make a new one; this one is lost.
                self.forget(_webhook_target(message.channel).id)
                log.info("webhook vanished in #%s, will recreate", message.channel)
                return index > 0
            except discord.HTTPException as exc:
                log.warning("repost failed in #%s: %s", message.channel, exc)
                return index > 0
        return True
