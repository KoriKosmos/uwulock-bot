"""Who is currently uwulocked, persisted across restarts.

A JSON file is enough at this size: the whole dataset is a handful of user IDs
per guild, reads happen on every message so they are served from memory, and
writes only happen on an explicit lock/unlock. If this ever grows beyond a few
guilds, swap the two file functions for a real store — nothing else touches
disk.

Writes go through a temp file and an atomic rename. Being killed mid-write is
routine for a container, and a half-written JSON file would mean the bot comes
back up having forgotten every lock.
"""

import json
import logging
import os
import tempfile

log = logging.getLogger("uwulock.state")


class LockStore:
    """A guild -> set-of-user-ids mapping backed by a JSON file."""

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
        return {guild: set(users) for guild, users in raw.items()}

    def _save(self):
        parent = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(parent, exist_ok=True)
        serialisable = {
            guild: sorted(users) for guild, users in self._locks.items() if users
        }

        # NamedTemporaryFile in the same directory, because rename is only
        # atomic within a filesystem and /tmp may well be a different one.
        handle = tempfile.NamedTemporaryFile(
            "w", dir=parent, prefix=".uwulock-", suffix=".tmp",
            delete=False, encoding="utf-8",
        )
        try:
            with handle:
                json.dump(serialisable, handle, indent=2)
            os.replace(handle.name, self.path)
        except OSError as exc:
            log.error("could not write lock state to %s: %s", self.path, exc)
            try:
                os.unlink(handle.name)
            except OSError:
                pass

    def is_locked(self, guild_id, user_id):
        """Hot path — called for every message the bot sees."""
        return str(user_id) in self._locks.get(str(guild_id), ())

    def lock(self, guild_id, user_id):
        """Returns False if the user was already locked, so callers can say so."""
        users = self._locks.setdefault(str(guild_id), set())
        if str(user_id) in users:
            return False
        users.add(str(user_id))
        self._save()
        return True

    def unlock(self, guild_id, user_id):
        """Returns False if the user was not locked in the first place."""
        users = self._locks.get(str(guild_id))
        if not users or str(user_id) not in users:
            return False
        users.discard(str(user_id))
        if not users:
            del self._locks[str(guild_id)]
        self._save()
        return True

    def locked_in(self, guild_id):
        """Every locked user ID in one guild, as ints, for rendering a list."""
        return sorted(int(user) for user in self._locks.get(str(guild_id), ()))
