"""Send a scan to Celery; run it in a thread when no worker is listening (local development)."""

from __future__ import annotations

import threading

from app.helpers.logger import get_logger
from app.jobs.deps_scan_job import deps_scan
from config.celery import celery_app

logger = get_logger(__name__)


def _worker_is_ready() -> bool:
    """True only if a running worker has this task registered."""
    try:
        replies = celery_app.control.inspect(timeout=0.5).registered() or {}
    except Exception:
        logger.warning("Celery broker unreachable", exc_info=True)
        return False
    return any(task.split(" ")[0] == deps_scan.name for tasks in replies.values() for task in tasks)


def dispatch_scan(scan_id: int) -> None:
    if _worker_is_ready():
        try:
            deps_scan.apply_async(kwargs={"scan_id": scan_id}, queue="default")
            return
        except Exception:
            logger.warning("Could not enqueue scan %s", scan_id, exc_info=True)
    logger.info("No Celery worker; running scan %s in the web process", scan_id)
    threading.Thread(target=deps_scan.run, args=(scan_id,), daemon=True).start()
