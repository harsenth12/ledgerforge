
import calendar
import re
from datetime import date

import redis
from app.celery_app import celery_app
from redis.exceptions import LockNotOwnedError

from app.config import settings
from app.database import SessionLocal
from app.models import PayrollRun, PayrollItem
from app.services.payroll_run_service import (
    create_payroll_run,
    process_payroll_run,
)


redis_client = redis.Redis.from_url(
    settings.redis_url,
    decode_responses=True,
)


def get_month_period(year: int, month: int):
    """Return the first and last date of a given month."""
    start = date(year, month, 1)
    end = date(
        year,
        month,
        calendar.monthrange(year, month)[1],
    )
    return start, end


@celery_app.task(bind=True, name="payroll.process_bulk")
def process_bulk_payroll(self, start_month: str, months: int = 18):
    """
    Process payroll for multiple consecutive months.

    Args:
        start_month: Starting month in YYYY-MM format.
        months: Number of months to process (1-36).

    Returns:
        Dictionary containing processed and skipped payroll runs.
    """

    # Validate starting month
    if not isinstance(start_month, str) or not re.fullmatch(
        r"\d{4}-(0[1-9]|1[0-2])",
        start_month,
    ):
        raise ValueError("start_month must use YYYY-MM format")

    # Validate month count
    if (
        isinstance(months, bool)
        or not isinstance(months, int)
        or not 1 <= months <= 36
    ):
        raise ValueError("Months must be between 1 and 36")

    start = date.fromisoformat(f"{start_month}-01")

    completed = []
    skipped = []

    for index in range(months):

        # Calculate current year and month
        month_number = start.month - 1 + index
        year = start.year + month_number // 12
        month = month_number % 12 + 1

        period_start, period_end = get_month_period(year, month)

        run_id = f"BULK-{year}{month:02d}"

        # Update task progress before processing
        self.update_state(
            state="PROGRESS",
            meta={
                "completed": index,
                "total": months,
                "current_month": f"{year}-{month:02d}",
                "status": "processing",
            },
        )

        # Acquire distributed Redis lock
        lock = redis_client.lock(
            f"ledgerforge:payroll-run:{run_id}",
            timeout=21600,
            blocking=False,
        )

        if not lock.acquire(blocking=False):
            raise RuntimeError(
                f"{run_id} is currently being processed "
                "by another job"
            )

        try:
            with SessionLocal() as db:

                # Retrieve existing payroll run
                run = db.get(PayrollRun, run_id)

                # Create run if it does not exist
                if run is None:
                    run = create_payroll_run(
                        db,
                        run_id=run_id,
                        period_start=period_start,
                        period_end=period_end,
                    )

                # Verify payroll period consistency
                if (
                    run.period_start != period_start
                    or run.period_end != period_end
                ):
                    raise ValueError(
                        f"{run_id} exists with a different "
                        "payroll period"
                    )

                # Process draft payroll
                if run.status == "DRAFT":

                    # Prevent duplicate payroll items
                    existing_item = (
                        db.query(PayrollItem)
                        .filter(
                            PayrollItem.run_id == run_id
                        )
                        .first()
                    )

                    if existing_item:
                        raise ValueError(
                            f"{run_id} contains existing payroll "
                            "items while still DRAFT. "
                            "Manual review required."
                        )

                    process_payroll_run(db, run_id)

                    db.commit()

                    completed.append(run_id)

                # Skip already processed payroll
                elif run.status == "PROCESSED":

                    skipped.append(run_id)

                # Protect finalized payroll runs
                else:
                    raise ValueError(
                        f"{run_id} is already {run.status}; "
                        "refusing to modify a finalized "
                        "payroll run."
                    )

        finally:
            # Always attempt to release the Redis lock
            try:
                lock.release()
            except LockNotOwnedError:
                pass

        # Update progress after processing
        self.update_state(
            state="PROGRESS",
            meta={
                "completed": index + 1,
                "total": months,
                "current_month": f"{year}-{month:02d}",
                "status": "processing",
            },
        )

    return {
        "status": "completed",
        "total_months": months,
        "processed": completed,
        "skipped": skipped,
    }
