"""Who is currently uwulocked, persisted across restarts.

A JSON file is enough at this size: the whole dataset is a handful of records
per guild, reads happen on every message so they are served from memory, and
writes only happen on an explicit lock/unlock. If this ever grows beyond a few
guilds, swap the two file functions for a real store — nothing else touches
disk.

Writes go through a temp file and an atomic rename. Being killed mid-write is
routine for a container, and a half-written JSON file would mean the bot comes
back up having forgotten every lock.

A lock used to be nothing but a user ID in a set. It now carries a style, an
optional expiry and some bookkeeping, so `_load` upgrades the old shape on
read — an existing state volume must not lose its locks on deploy.
"""

import json
import logging
import os
import tempfile
import time

log = logging.getLogger("uwulock.state")

DEFAULT_STYLE = "uwu"


def _record(style=DEFAULT_STYLE, until=None, by=None, since=None, channel=None):
    """One lock. `until` is an epoch second, or None for indefinite."""
    return {
        "style": style,
        "until": until,
        "by": by,
        # Where the lock was announced, so a timed release can be announced
        # in the same place rather than silently.
        "channel": channel,
        "since": since if since is not None else time.time(),
        # Failed /uwuescape rolls, which nudge the odds up. Reset on unlock.
        "attempts": 0,
        "last_attempt": None,
    }


class LockStore:
    """A guild -> {user id: lock record} mapping backed by a JSON file."""

    def __init__(self, path):
        self.path = path
        self._locks = self._load()

    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as handle:
                raw = json.load(handle)
        except FileNotFoundError:
            return {}
        except (json.JSONDecodeError, OSError) as exc:
            # Losing the locks is annoying but recoverable; refusing to start
            # is worse, so log loudly and carry on empty.
            log.error("could not read lock state at %s: %s", self.path, exc)
            return {}

        # JSON object keys are always strings, and so are the IDs inside, which
        # is fine: they are only ever compared against str(id) or used as keys.
        migrated = 0
        locks = {}
        for guild, users in raw.items():
            if isinstance(users, list):
                # Pre-styles format: a bare list of user IDs.
                locks[guild] = {str(user): _record() for user in users}
                migrated += len(users)
                continue
            locks[guild] = {
                str(user): {**_record(), **rec} for user, rec in users.items()
            }
        if migrated:
            log.info("migrated %d lock(s) from the pre-styles format", migrated)
        return locks

    def _save(self):
        parent = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(parent, exist_ok=True)
        serialisable = {
            guild: users for guild, users in self._locks.items() if users
        }

        # NamedTemporaryFile in the same directory, because rename is only
        # atomic within a filesystem and /tmp may well be a different one.
        handle = tempfile.NamedTemporaryFile(
            "w", dir=parent, prefix=".uwulock-", suffix=".tmp",
            delete=False, encoding="utf-8",
        )
        try:
            with handle:
                json.dump(serialisable, handle, indent=2, sort_keys=True)
            os.replace(handle.name, self.path)
        except OSError as exc:
            log.error("could not write lock state to %s: %s", self.path, exc)
            try:
                os.unlink(handle.name)
            except OSError:
                pass

    def _live_record(self, guild_id, user_id, now=None):
        """The record if the lock is live, None if absent or already expired.

        Expiry is decided on read rather than by a timer, so a lock is never
        enforced past its deadline even if the sweeper is late or the bot was
        down when it should have fired.
        """
        record = self._locks.get(str(guild_id), {}).get(str(user_id))
        if record is None:
            return None
        until = record.get("until")
        if until is not None and (now if now is not None else time.time()) >= until:
            return None
        return record

    def is_locked(self, guild_id, user_id):
        """Hot path — called for every message the bot sees."""
        return self._live_record(guild_id, user_id) is not None

    def style_for(self, guild_id, user_id):
        """The style name to transform this user's messages with."""
        record = self._live_record(guild_id, user_id)
        return (record or {}).get("style", DEFAULT_STYLE)

    def record_for(self, guild_id, user_id):
        """The live lock record, or None."""
        return self._live_record(guild_id, user_id)

    def lock(self, guild_id, user_id, style=DEFAULT_STYLE, until=None,
             by=None, channel=None):
        """Returns False if the user was already locked, so callers can say so."""
        users = self._locks.setdefault(str(guild_id), {})
        if self._live_record(guild_id, user_id) is not None:
            return False
        users[str(user_id)] = _record(
            style=style, until=until, by=by, channel=channel
        )
        self._save()
        return True

    def unlock(self, guild_id, user_id):
        """Returns False if the user was not locked in the first place."""
        users = self._locks.get(str(guild_id))
        if not users or str(user_id) not in users:
            return False
        del users[str(user_id)]
        if not users:
            del self._locks[str(guild_id)]
        self._save()
        return True

    def set_style(self, guild_id, user_id, style):
        """Restyle a live lock. False if they are not locked."""
        record = self._live_record(guild_id, user_id)
        if record is None:
            return False
        record["style"] = style
        self._save()
        return True

    def note_attempt(self, guild_id, user_id, now=None):
        """Count a failed escape roll. Returns the new total."""
        record = self._live_record(guild_id, user_id)
        if record is None:
            return 0
        record["attempts"] = record.get("attempts", 0) + 1
        record["last_attempt"] = now if now is not None else time.time()
        self._save()
        return record["attempts"]

    def locked_in(self, guild_id):
        """Every live lock in one guild as (user id, record), newest last."""
        users = self._locks.get(str(guild_id), {})
        live = [
            (int(user), record)
            for user, record in users.items()
            if self._live_record(guild_id, user) is not None
        ]
        return sorted(live, key=lambda pair: (pair[1].get("since") or 0, pair[0]))

    def expired(self, now=None):
        """Every (guild id, user id) whose deadline has passed, for the sweeper."""
        now = now if now is not None else time.time()
        done = []
        for guild, users in self._locks.items():
            for user, record in users.items():
                until = record.get("until")
                if until is not None and now >= until:
                    done.append((int(guild), int(user), record))
        return done
