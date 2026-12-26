"""Send sync and scan jobs to Celery; run them in a small thread pool when no worker is listening."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor

from app.helpers.logger import get_logger
from app.jobs.deps_scan_job import deps_scan
from app.jobs.deps_sync_job import deps_sync
from config.celery import celery_app

logger = get_logger(__name__)

# Development fallback only. Two at a time, so "scan all" cannot swamp the web process.
_local = ThreadPoolExecutor(max_workers=2, thread_name_prefix="deps-local")


def registered_tasks() -> set[str]:
    """Task names that running workers have registered. Empty: no worker."""
    try:
        replies = celery_app.control.inspect(timeout=0.5).registered() or {}
    except Exception:
        logger.warning("Celery broker unreachable", exc_info=True)
        return set()
    return {task.split(" ")[0] for tasks in replies.values() for task in tasks}


_status: tuple[float, bool] = (0.0, False)


def worker_ready() -> bool:
    """For the screen's status light. Cached: asking the workers takes half a second and the page polls."""
    global _status
    if time.monotonic() - _status[0] > 10:
        _status = (time.monotonic(), {deps_scan.name, deps_sync.name} <= registered_tasks())
    return _status[1]


def _dispatch(task, key: str, ids: list[int]) -> None:
    on_worker = task.name in registered_tasks()
    for item in ids:
        if on_worker:
            try:
                task.apply_async(kwargs={key: item}, queue="default")
                continue
            except Exception:
                logger.warning("Could not enqueue %s %s", task.name, item, exc_info=True)
        logger.info("No Celery worker; running %s %s in the web process", task.name, item)
        _local.submit(task.run, item)


def dispatch_scans(scan_ids: list[int]) -> None:
    _dispatch(deps_scan, "scan_id", scan_ids)


def dispatch_sync(source_id: int) -> None:
    _dispatch(deps_sync, "source_id", [source_id])
