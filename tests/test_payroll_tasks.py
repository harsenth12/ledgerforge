
from datetime import date
from unittest.mock import MagicMock, patch

import pytest
from redis.exceptions import LockNotOwnedError

from app.tasks import process_bulk_payroll


@pytest.fixture(autouse=True)
def disable_celery_state_updates(monkeypatch):
    """Prevent Celery progress updates during unit tests."""
    monkeypatch.setattr(
        process_bulk_payroll,
        "update_state",
        lambda *args, **kwargs: None,
    )


def test_bulk_payroll_rejects_invalid_month():
    with pytest.raises(ValueError, match="YYYY-MM"):
        process_bulk_payroll.run("2026-13", 18)


def test_bulk_payroll_rejects_zero_months():
    with pytest.raises(ValueError, match="1 and 36"):
        process_bulk_payroll.run("2026-01", 0)


def test_bulk_payroll_rejects_more_than_36_months():
    with pytest.raises(ValueError, match="1 and 36"):
        process_bulk_payroll.run("2026-01", 37)


def test_bulk_payroll_rejects_invalid_month_format():
    with pytest.raises(ValueError, match="YYYY-MM"):
        process_bulk_payroll.run("January-2026", 18)


@pytest.mark.parametrize("months", [True, False])
def test_bulk_payroll_rejects_boolean_months(months):
    with pytest.raises(ValueError, match="1 and 36"):
        process_bulk_payroll.run("2026-01", months)


@patch("app.tasks.redis_client")
@patch("app.tasks.SessionLocal")
def test_bulk_payroll_skips_processed_run(mock_session, mock_redis):
    mock_lock = MagicMock()
    mock_lock.acquire.return_value = True
    mock_redis.lock.return_value = mock_lock

    db = MagicMock()
    mock_session.return_value.__enter__.return_value = db

    db.get.return_value = MagicMock(
        status="PROCESSED",
        period_start=date(2026, 1, 1),
        period_end=date(2026, 1, 31),
    )

    result = process_bulk_payroll.run("2026-01", 1)

    assert result["status"] == "completed"
    assert result["skipped"] == ["BULK-202601"]
    assert result["processed"] == []

    db.commit.assert_not_called()
    mock_lock.release.assert_called_once()


@patch("app.tasks.redis_client")
@patch("app.tasks.SessionLocal")
def test_bulk_payroll_rejects_existing_draft_items(
    mock_session,
    mock_redis,
):
    mock_lock = MagicMock()
    mock_lock.acquire.return_value = True
    mock_redis.lock.return_value = mock_lock

    db = MagicMock()
    mock_session.return_value.__enter__.return_value = db

    db.get.return_value = MagicMock(
        status="DRAFT",
        period_start=date(2026, 1, 1),
        period_end=date(2026, 1, 31),
    )

    db.query.return_value.filter.return_value.first.return_value = object()

    with pytest.raises(ValueError, match="existing payroll items"):
        process_bulk_payroll.run("2026-01", 1)

    mock_lock.release.assert_called_once()


@patch("app.tasks.redis_client")
@patch("app.tasks.SessionLocal")
def test_bulk_payroll_rejects_period_mismatch(
    mock_session,
    mock_redis,
):
    mock_lock = MagicMock()
    mock_lock.acquire.return_value = True
    mock_redis.lock.return_value = mock_lock

    db = MagicMock()
    mock_session.return_value.__enter__.return_value = db

    db.get.return_value = MagicMock(
        status="DRAFT",
        period_start=date(2026, 1, 2),
        period_end=date(2026, 1, 31),
    )

    with pytest.raises(ValueError, match="different payroll period"):
        process_bulk_payroll.run("2026-01", 1)

    mock_lock.release.assert_called_once()


@patch("app.tasks.redis_client")
def test_bulk_payroll_rejects_active_lock(mock_redis):
    mock_lock = MagicMock()
    mock_lock.acquire.return_value = False
    mock_redis.lock.return_value = mock_lock

    with pytest.raises(RuntimeError, match="currently being processed"):
        process_bulk_payroll.run("2026-01", 1)


@patch("app.tasks.process_payroll_run")
@patch("app.tasks.redis_client")
@patch("app.tasks.SessionLocal")
def test_bulk_payroll_processes_draft_run(
    mock_session,
    mock_redis,
    mock_process,
):
    mock_lock = MagicMock()
    mock_lock.acquire.return_value = True
    mock_redis.lock.return_value = mock_lock

    db = MagicMock()
    mock_session.return_value.__enter__.return_value = db

    db.get.return_value = MagicMock(
        status="DRAFT",
        period_start=date(2026, 1, 1),
        period_end=date(2026, 1, 31),
    )

    db.query.return_value.filter.return_value.first.return_value = None

    result = process_bulk_payroll.run("2026-01", 1)

    assert result["status"] == "completed"
    assert result["processed"] == ["BULK-202601"]
    assert result["skipped"] == []

    mock_process.assert_called_once_with(db, "BULK-202601")
    db.commit.assert_called_once()
    mock_lock.release.assert_called_once()


@patch("app.tasks.create_payroll_run")
@patch("app.tasks.process_payroll_run")
@patch("app.tasks.redis_client")
@patch("app.tasks.SessionLocal")
def test_bulk_payroll_creates_missing_run(
    mock_session,
    mock_redis,
    mock_process,
    mock_create,
):
    mock_lock = MagicMock()
    mock_lock.acquire.return_value = True
    mock_redis.lock.return_value = mock_lock

    db = MagicMock()
    mock_session.return_value.__enter__.return_value = db

    db.get.return_value = None

    mock_create.return_value = MagicMock(
        status="DRAFT",
        period_start=date(2026, 1, 1),
        period_end=date(2026, 1, 31),
    )

    db.query.return_value.filter.return_value.first.return_value = None

    result = process_bulk_payroll.run("2026-01", 1)

    mock_create.assert_called_once_with(
        db,
        run_id="BULK-202601",
        period_start=date(2026, 1, 1),
        period_end=date(2026, 1, 31),
    )

    mock_process.assert_called_once_with(db, "BULK-202601")
    db.commit.assert_called_once()

    assert result["processed"] == ["BULK-202601"]
    assert result["skipped"] == []


@patch("app.tasks.redis_client")
@patch("app.tasks.SessionLocal")
def test_bulk_payroll_rejects_finalized_run(
    mock_session,
    mock_redis,
):
    mock_lock = MagicMock()
    mock_lock.acquire.return_value = True
    mock_redis.lock.return_value = mock_lock

    db = MagicMock()
    mock_session.return_value.__enter__.return_value = db

    db.get.return_value = MagicMock(
        status="PAID",
        period_start=date(2026, 1, 1),
        period_end=date(2026, 1, 31),
    )

    with pytest.raises(ValueError, match="refusing to modify"):
        process_bulk_payroll.run("2026-01", 1)

    mock_lock.release.assert_called_once()


@patch("app.tasks.redis_client")
@patch("app.tasks.SessionLocal")
def test_bulk_payroll_handles_lock_not_owned(
    mock_session,
    mock_redis,
):
    mock_lock = MagicMock()
    mock_lock.acquire.return_value = True
    mock_lock.release.side_effect = LockNotOwnedError(
        "Lock ownership lost"
    )
    mock_redis.lock.return_value = mock_lock

    db = MagicMock()
    mock_session.return_value.__enter__.return_value = db

    db.get.return_value = MagicMock(
        status="PROCESSED",
        period_start=date(2026, 1, 1),
        period_end=date(2026, 1, 31),
    )

    result = process_bulk_payroll.run("2026-01", 1)

    assert result["status"] == "completed"
    assert result["skipped"] == ["BULK-202601"]

    mock_lock.release.assert_called_once()
