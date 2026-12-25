"""Chaukas Deps tables. Every row carries account_id so queries stay tenant-scoped."""

from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base_model import BaseModel
from app.models.types import PkType


def _account_fk() -> Mapped[int]:
    return mapped_column(PkType, ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)


class GithubConnection(BaseModel):
    __tablename__ = "github_connections"
    __table_args__ = (UniqueConstraint("account_id", "github_login", name="uq_github_connections_account_login"),)

    id: Mapped[int] = mapped_column(PkType, primary_key=True, autoincrement=True)
    account_id: Mapped[int] = _account_fk()
    connected_by_user_id: Mapped[Optional[int]] = mapped_column(
        PkType, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    github_login: Mapped[str] = mapped_column(String(100), nullable=False)
    github_id: Mapped[int] = mapped_column(PkType, nullable=False)
    account_type: Mapped[str] = mapped_column(String(30), nullable=False)
    avatar_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class DepsRepository(BaseModel):
    __tablename__ = "deps_repositories"
    __table_args__ = (UniqueConstraint("account_id", "full_name", name="uq_deps_repositories_account_name"),)

    id: Mapped[int] = mapped_column(PkType, primary_key=True, autoincrement=True)
    account_id: Mapped[int] = _account_fk()
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    default_branch: Mapped[str] = mapped_column(String(255), nullable=False)
    html_url: Mapped[str] = mapped_column(String(512), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    language: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    # Set when someone added this repository by link; cleared when removed (scan history stays).
    added_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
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


class AuditLog(BaseModel):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(PkType, primary_key=True, autoincrement=True)
    account_id: Mapped[int] = _account_fk()
    user_id: Mapped[Optional[int]] = mapped_column(PkType, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    target: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
