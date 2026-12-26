"""Fetch a source's repositories from GitHub into the database. Runs as a background job."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.helpers.logger import get_logger
from app.models.deps import DepsRepository, GithubSource
from app.services.deps import github_client, token_access
from app.services.deps.token_vault import VaultError

logger = get_logger(__name__)


def run_sync(db: Session, source_id: int) -> None:
    # Claim atomically so a redelivered task cannot sync the same source twice at once.
    claimed = db.execute(
        update(GithubSource)
        .where(GithubSource.id == source_id, GithubSource.sync_status == "queued")
        .values(sync_status="syncing", sync_error=None)
    ).rowcount
    db.commit()
    if not claimed:
        return

    source = db.get(GithubSource, source_id)
    token = None
    try:
        token = token_access.token_for(db, source)
        with github_client.build_http_client() as http:
            github = github_client.GithubClient(http, token_access.secret(token))
            _sync(db, source, token, github)
            token_access.record_use(token, github)
        source.sync_status = "completed"
        source.synced_at = datetime.now(timezone.utc)
        db.commit()
    except Exception as exc:
        db.rollback()
        known = isinstance(exc, (github_client.GithubError, VaultError))
        logger.exception("Sync of source %s failed", source_id)
        source = db.get(GithubSource, source_id)
        if not source:  # disconnected while syncing
            return
        source.sync_status = "failed"
        source.sync_error = str(exc)[:500] if known else "The sync failed unexpectedly. Please try again."
        if getattr(exc, "bad_token", False) and token:
            token_access.mark_invalid(token, str(exc))
        db.commit()


def _sync(db: Session, source: GithubSource, token, github: github_client.GithubClient) -> None:
    seen: set[int] = set()
    truncated = False
    if source.kind == "repository":
        data = github.get_repository(source.target)
        source.target = data["full_name"]  # follows a rename
        seen.add(save_repository(db, source, data))
        source.avatar_url = (data.get("owner") or {}).get("avatar_url")
    else:
        owner = github.get_account(source.target)
        source.account_type, source.avatar_url = owner.get("type", "User"), owner.get("avatar_url")
        pages = github.iter_repositories(source.target, source.account_type, token.github_login if token else None)
        for repos, _truncated in pages:
            for data in repos:
                seen.add(save_repository(db, source, data))
            source.repo_count = len(seen)
            db.commit()  # the screen shows the count while the sync is still running

    # Repositories GitHub no longer returns leave this source (their scan history stays).
    if not truncated:
        for repo in DepsRepository.where(db, account_id=source.account_id, source_id=source.id):
            # A mapped repository may be one this source cannot see (private, own token).
            if repo.id not in seen and repo.token_id is None:
                repo.source_id = None
    db.flush()
    source.truncated = truncated
    source.repo_count = db.execute(
        select(func.count()).select_from(DepsRepository).where(DepsRepository.source_id == source.id)
    ).scalar_one()


def save_repository(db: Session, source: GithubSource, data: dict) -> int:
    """Insert or refresh one repository and link it to this source."""
    for attempt in (1, 2):
        by_id = (
            DepsRepository.find_by(db, account_id=source.account_id, github_id=data["id"]) if data.get("id") else None
        )
        repo = by_id or DepsRepository.find_by(db, account_id=source.account_id, full_name=data["full_name"])
        if not repo:
            repo = DepsRepository(
                account_id=source.account_id, full_name=data["full_name"], created_at=datetime.now(timezone.utc)
            )
        current = db.get(GithubSource, repo.source_id) if repo.source_id else None
        # A repository seen by two sources stays with the one that has a token.
        if current is None or current.id == source.id or (current.token_id is None and source.token_id):
            repo.source_id = source.id
        repo.full_name = data["full_name"]
        repo.github_id = data.get("id") or repo.github_id
        repo.default_branch = data["default_branch"]
        repo.html_url = data["html_url"]
        repo.description = (data.get("description") or "")[:500] or None
        repo.language = data.get("language")
        repo.is_private = bool(data.get("private"))
        repo.is_fork = bool(data.get("fork"))
        repo.is_archived = bool(data.get("archived"))
        pushed = data.get("pushed_at")
        repo.pushed_at = datetime.fromisoformat(pushed.replace("Z", "+00:00")) if pushed else None
        repo.synced_at = datetime.now(timezone.utc)
        try:
            with db.begin_nested():
                db.add(repo)
                db.flush()
            return repo.id
        except IntegrityError:  # another source inserted it at the same moment
            if attempt == 2:
                raise
    raise AssertionError("unreachable")
