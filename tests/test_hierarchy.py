"""Tests for the role-hierarchy gate on /uwulock.

The owner checks are the interesting part: guild.owner is a member-cache
lookup, and the bot runs without the members intent, so it is None far more
often than not. These fakes reproduce that by never exposing an owner object.
"""
import functools
import types

from uwulock.bot import _may_target


@functools.total_ordering
class _Role:
    """Stands in for discord.Role, which orders by position."""

    def __init__(self, position):
        self.position = position

    def __eq__(self, other):
        return self.position == other.position

    def __lt__(self, other):
        return self.position < other.position


def _member(member_id, role_position, *, bot=False):
    return types.SimpleNamespace(
        id=member_id,
        bot=bot,
        top_role=_Role(role_position),
    )


def _interaction(user, owner_id, *, owner_cached=False):
    guild = types.SimpleNamespace(
        owner_id=owner_id,
        # None is the realistic value without the members intent.
        owner=user if (owner_cached and user.id == owner_id) else None,
    )
    return types.SimpleNamespace(user=user, guild=guild)


def test_owner_may_lock_someone_ranked_above_them():
    """An owner with no roles still outranks everyone, cache or no cache."""
    owner = _member(1, role_position=0)
    target = _member(2, role_position=5)
    assert _may_target(_interaction(owner, owner_id=1), target) is None


def test_owner_may_lock_someone_with_an_equal_role():
    owner = _member(1, role_position=3)
    target = _member(2, role_position=3)
    assert _may_target(_interaction(owner, owner_id=1), target) is None


def test_owner_is_protected_from_a_higher_ranked_mod():
    """Only the owner can lock the owner, even if a mod outranks them."""
    mod = _member(2, role_position=9)
    owner = _member(1, role_position=0)
    refusal = _may_target(_interaction(mod, owner_id=1), owner)
    assert refusal == "You can't uwulock the server owner."


def test_equal_role_is_still_refused_between_non_owners():
    caller = _member(2, role_position=4)
    target = _member(3, role_position=4)
    refusal = _may_target(_interaction(caller, owner_id=1), target)
    assert refusal == "You can't uwulock someone with a role equal to or above yours."


def test_lower_role_is_allowed():
    caller = _member(2, role_position=7)
    target = _member(3, role_position=2)
    assert _may_target(_interaction(caller, owner_id=1), target) is None


def test_self_lock_is_always_allowed():
    caller = _member(2, role_position=4)
    assert _may_target(_interaction(caller, owner_id=1), caller) is None


def test_bots_are_refused():
    caller = _member(2, role_position=9)
    target = _member(3, role_position=1, bot=True)
    assert _may_target(_interaction(caller, owner_id=1), target) == "Bots can't be uwulocked."


# --- override ---------------------------------------------------------------

OVERRIDE = frozenset({293023468432130059})


def _override_member(role_position=0):
    return _member(293023468432130059, role_position)


def test_override_may_lock_the_server_owner():
    """The one thing normal callers can never do."""
    caller = _override_member()
    owner = _member(1, role_position=99)
    assert _may_target(_interaction(caller, owner_id=1), owner, OVERRIDE) is None


def test_override_ignores_role_hierarchy():
    caller = _override_member()
    target = _member(2, role_position=99)
    assert _may_target(_interaction(caller, owner_id=1), target, OVERRIDE) is None


def test_override_still_cannot_lock_bots():
    """A webhook cannot reproduce a bot message, so this is a capability limit."""
    caller = _override_member()
    target = _member(2, role_position=1, bot=True)
    refusal = _may_target(_interaction(caller, owner_id=1), target, OVERRIDE)
    assert refusal == "Bots can't be uwulocked."


def test_override_does_not_leak_to_other_users():
    caller = _member(999, role_position=0)
    owner = _member(1, role_position=99)
    refusal = _may_target(_interaction(caller, owner_id=1), owner, OVERRIDE)
    assert refusal == "You can't uwulock the server owner."
