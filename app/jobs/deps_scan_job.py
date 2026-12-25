"""Chaukas Deps scan job."""

from app.services.deps.scan_runner import run_scan
from config.celery import celery_app
from config.database import SessionLocal


@celery_app.task(name="niyam0.deps_scan")
def deps_scan(scan_id: int) -> None:
    db = SessionLocal()
    try:
        run_scan(db, scan_id)
    finally:
        db.close()
