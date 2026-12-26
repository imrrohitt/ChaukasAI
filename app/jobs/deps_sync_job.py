"""Chaukas Deps: fetch repositories of a GitHub source."""

from app.services.deps.sync_runner import run_sync
from config.celery import celery_app
from config.database import SessionLocal


@celery_app.task(name="niyam0.deps_sync")
def deps_sync(source_id: int) -> None:
    db = SessionLocal()
    try:
        run_sync(db, source_id)
    finally:
        db.close()
