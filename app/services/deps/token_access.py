"""Using a stored token inside jobs and services."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.deps import DepsRepository, GithubSource, GithubToken
from app.services.deps import token_vault
from app.services.deps.github_client import GithubClient, GithubError


def token_for(db: Session, source: GithubSource) -> GithubToken | None:
    """The source's token row. None means the source was connected without a token."""
    return _load(db, source.token_id, source.account_id)


def token_for_repository(db: Session, repo: DepsRepository, source: GithubSource) -> GithubToken | None:
    """The token mapped to this repository, otherwise the source's."""
    return _load(db, repo.token_id or source.token_id, source.account_id)


def _load(db: Session, token_id: int | None, account_id: int) -> GithubToken | None:
    if token_id is None:
        return None
    token = db.get(GithubToken, token_id)
    if not token or token.account_id != account_id:
        raise GithubError("The token for this source was removed", 409)
    return token


def secret(token: GithubToken | None) -> str | None:
    return token_vault.decrypt(token.token_encrypted) if token else None


def record_use(token: GithubToken | None, github: GithubClient) -> None:
    if not token:
        return
    token.status, token.last_error = "active", None
    token.last_used_at = datetime.now(timezone.utc)
    if github.rate_remaining is not None:
        token.rate_remaining, token.rate_limit = github.rate_remaining, github.rate_limit


def mark_invalid(token: GithubToken, reason: str) -> None:
    token.status, token.last_error = "invalid", reason[:500]
