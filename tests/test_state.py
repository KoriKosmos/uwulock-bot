"""Tests for the lock store, mostly around persistence and idempotence."""

import json

import pytest

from uwulock.state import LockStore


@pytest.fixture
def store(tmp_path):
    return LockStore(tmp_path / "state" / "locks.json")


def test_lock_then_query(store):
    assert store.lock(1, 42) is True
    assert store.is_locked(1, 42) is True
    assert store.is_locked(1, 43) is False
    assert store.is_locked(2, 42) is False


def test_locking_twice_reports_no_change(store):
    assert store.lock(1, 42) is True
    assert store.lock(1, 42) is False


def test_unlocking_someone_unlocked_reports_no_change(store):
    assert store.unlock(1, 42) is False
    store.lock(1, 42)
    assert store.unlock(1, 42) is True
    assert store.is_locked(1, 42) is False


def test_state_survives_a_reload(tmp_path):
    path = tmp_path / "locks.json"
    LockStore(path).lock(1, 42)
    assert LockStore(path).is_locked(1, 42) is True


def test_ids_compare_equal_across_int_and_str(store):
    store.lock(1, 42)
    assert store.is_locked("1", "42") is True


def test_empty_guilds_are_pruned_from_disk(tmp_path):
    path = tmp_path / "locks.json"
    store = LockStore(path)
    store.lock(1, 42)
    store.unlock(1, 42)
    assert json.loads(path.read_text()) == {}


def test_locked_in_returns_sorted_ints(store):
    store.lock(1, 99)
    store.lock(1, 11)
    assert store.locked_in(1) == [11, 99]


def test_corrupt_state_file_starts_empty_rather_than_crashing(tmp_path):
    path = tmp_path / "locks.json"
    path.write_text("{not json at all")
    store = LockStore(path)
    assert store.locked_in(1) == []
    # ...and the store is still usable afterwards.
    assert store.lock(1, 42) is True
