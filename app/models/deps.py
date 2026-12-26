"""Chaukas Deps tables. Every row carries account_id so queries stay tenant-scoped."""

from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base_model import BaseModel
from app.models.types import PkType


def _account_fk() -> Mapped[int]:
    return mapped_column(PkType, ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)


class GithubToken(BaseModel):
    """A company's GitHub personal access token. Only the encrypted form is stored."""

    __tablename__ = "github_tokens"
    __table_args__ = (UniqueConstraint("account_id", "name", name="uq_github_tokens_account_name"),)

    id: Mapped[int] = mapped_column(PkType, primary_key=True, autoincrement=True)
    account_id: Mapped[int] = _account_fk()
    created_by_user_id: Mapped[Optional[int]] = mapped_column(
        PkType, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    token_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    token_hint: Mapped[str] = mapped_column(String(8), nullable=False)
    github_login: Mapped[str] = mapped_column(String(100), nullable=False)
    avatar_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    scopes: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)  # classic tokens only
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # active|invalid
    last_error: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    rate_limit: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    rate_remaining: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class GithubSource(BaseModel):
    """A GitHub user, organization or single repository the company connected, with or without a token."""

    __tablename__ = "github_sources"
    __table_args__ = (UniqueConstraint("account_id", "kind", "target", name="uq_github_sources_account_target"),)

    id: Mapped[int] = mapped_column(PkType, primary_key=True, autoincrement=True)
    account_id: Mapped[int] = _account_fk()
    token_id: Mapped[Optional[int]] = mapped_column(
        PkType, ForeignKey("github_tokens.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_by_user_id: Mapped[Optional[int]] = mapped_column(
        PkType, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # account|repository
    target: Mapped[str] = mapped_column(String(200), nullable=False)  # login or owner/name
    account_type: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)  # User|Organization
    avatar_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    sync_status: Mapped[str] = mapped_column(String(20), nullable=False)  # queued|syncing|completed|failed
    sync_error: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    sync_requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    synced_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    repo_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    truncated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class DepsRepository(BaseModel):
    __tablename__ = "deps_repositories"
    __table_args__ = (UniqueConstraint("account_id", "full_name", name="uq_deps_repositories_account_name"),)

    id: Mapped[int] = mapped_column(PkType, primary_key=True, autoincrement=True)
    account_id: Mapped[int] = _account_fk()
    # The source that brought this repository in. NULL: disconnected (scan history stays).
    source_id: Mapped[Optional[int]] = mapped_column(
        PkType, ForeignKey("github_sources.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # A token chosen for this repository alone; NULL means "use the source's token".
    token_id: Mapped[Optional[int]] = mapped_column(
        PkType, ForeignKey("github_tokens.id", ondelete="SET NULL"), nullable=True, index=True
    )
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    # GitHub's permanent id: a renamed repository keeps its scan history.
    github_id: Mapped[Optional[int]] = mapped_column(PkType, nullable=True)
    default_branch: Mapped[str] = mapped_column(String(255), nullable=False)
    html_url: Mapped[str] = mapped_column(String(512), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    language: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    is_private: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_fork: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    pushed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    synced_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class DepsScan(BaseModel):
    __tablename__ = "deps_scans"
    # One active scan per repository, enforced by the database.
    __table_args__ = (
        Index(
            "uq_deps_scans_active",
            "repository_id",
            unique=True,
            postgresql_where=text("status IN ('queued', 'running')"),
            sqlite_where=text("status IN ('queued', 'running')"),
        ),
    )

    id: Mapped[int] = mapped_column(PkType, primary_key=True, autoincrement=True)
    account_id: Mapped[int] = _account_fk()
    repository_id: Mapped[int] = mapped_column(
        PkType, ForeignKey("deps_repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    triggered_by_user_id: Mapped[Optional[int]] = mapped_column(
        PkType, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # queued|running|completed|failed
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    commit_sha: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    cooldown_days: Mapped[int] = mapped_column(Integer, nullable=False)
    score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    summary: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    # Report-only data: dependency edges, Scorecards and the remediation plan. NULL for older scans.
    details: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True, deferred=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class DepsPackage(BaseModel):
    """Saved package list: new advisories can be matched without reading the repo again."""

    __tablename__ = "deps_packages"

    id: Mapped[int] = mapped_column(PkType, primary_key=True, autoincrement=True)
    account_id: Mapped[int] = _account_fk()
    scan_id: Mapped[int] = mapped_column(
        PkType, ForeignKey("deps_scans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(214), nullable=False)
    specifier: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    resolved_version: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    line: Mapped[int] = mapped_column(Integer, nullable=False)
    pinned: Mapped[bool] = mapped_column(Boolean, nullable=False)
    hashed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    # "direct" is listed in the file; "transitive" is pulled in by another package (file_path is that file, line 0).
    relation: Mapped[str] = mapped_column(String(12), nullable=False, default="direct", server_default="direct")
    # Status, latest version, licence, source repository, Scorecard score and dependency paths.
    meta: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)


class DepsFinding(BaseModel):
    __tablename__ = "deps_findings"

    id: Mapped[int] = mapped_column(PkType, primary_key=True, autoincrement=True)
    account_id: Mapped[int] = _account_fk()
    scan_id: Mapped[int] = mapped_column(
        PkType, ForeignKey("deps_scans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    layer: Mapped[str] = mapped_column(String(20), nullable=False)  # malware|vulnerability|pin|hash|cooldown
    severity: Mapped[str] = mapped_column(String(10), nullable=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False)
    package: Mapped[Optional[str]] = mapped_column(String(214), nullable=True)
    version: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    line: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    fix: Mapped[str] = mapped_column(Text, nullable=False)
    vuln_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    fixed_version: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    epss: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    kev: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # CVSS, aliases, affected ranges, references and description of one advisory.
    advisory: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)


class AuditLog(BaseModel):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(PkType, primary_key=True, autoincrement=True)
    account_id: Mapped[int] = _account_fk()
    user_id: Mapped[Optional[int]] = mapped_column(PkType, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    target: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
