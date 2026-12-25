"""create Chaukas Deps tables and audit log

Revision ID: 20261225_000002
Revises: 20260101_000001
"""

from alembic import op
import sqlalchemy as sa

revision = "20261225_000002"
down_revision = "20260101_000001"
branch_labels = None
depends_on = None

_TABLES = ("github_connections", "deps_repositories", "deps_scans", "deps_packages", "deps_findings", "audit_logs")


def _pk():
    return sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True)


def _fk(name, target, ondelete="CASCADE", nullable=False):
    return sa.Column(name, sa.BigInteger(), sa.ForeignKey(target, ondelete=ondelete), nullable=nullable)


def _ts(name, nullable=False):
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "github_connections",
        _pk(),
        _fk("account_id", "accounts.id"),
        _fk("connected_by_user_id", "users.id", "SET NULL", True),
        sa.Column("github_login", sa.String(100), nullable=False),
        sa.Column("github_id", sa.BigInteger(), nullable=False),
        sa.Column("account_type", sa.String(30), nullable=False),
        sa.Column("avatar_url", sa.String(512)),
        _ts("created_at"),
        sa.UniqueConstraint("account_id", name="uq_github_connections_account"),
    )
    op.create_table(
        "deps_repositories",
        _pk(),
        _fk("account_id", "accounts.id"),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("default_branch", sa.String(255), nullable=False),
        sa.Column("html_url", sa.String(512), nullable=False),
        _ts("created_at"),
        sa.UniqueConstraint("account_id", "full_name", name="uq_deps_repositories_account_name"),
    )
    op.create_table(
        "deps_scans",
        _pk(),
        _fk("account_id", "accounts.id"),
        _fk("repository_id", "deps_repositories.id"),
        _fk("triggered_by_user_id", "users.id", "SET NULL", True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("error", sa.Text()),
        sa.Column("commit_sha", sa.String(64)),
        sa.Column("cooldown_days", sa.Integer(), nullable=False),
        sa.Column("score", sa.Integer()),
        sa.Column("summary", sa.JSON(), nullable=False),
        _ts("created_at"),
        _ts("started_at", True),
        _ts("finished_at", True),
    )
    # One active scan per repository, enforced by the database.
    op.create_index(
        "uq_deps_scans_active",
        "deps_scans",
        ["repository_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('queued', 'running')"),
    )
    op.create_table(
        "deps_packages",
        _pk(),
        _fk("account_id", "accounts.id"),
        _fk("scan_id", "deps_scans.id"),
        sa.Column("name", sa.String(214), nullable=False),
        sa.Column("specifier", sa.String(255), nullable=False),
        sa.Column("resolved_version", sa.String(100)),
        sa.Column("file_path", sa.String(512), nullable=False),
        sa.Column("line", sa.Integer(), nullable=False),
        sa.Column("pinned", sa.Boolean(), nullable=False),
        sa.Column("hashed", sa.Boolean(), nullable=False),
    )
    op.create_table(
        "deps_findings",
        _pk(),
        _fk("account_id", "accounts.id"),
        _fk("scan_id", "deps_scans.id"),
        sa.Column("layer", sa.String(20), nullable=False),
        sa.Column("severity", sa.String(10), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("package", sa.String(214)),
        sa.Column("version", sa.String(100)),
        sa.Column("file_path", sa.String(512), nullable=False),
        sa.Column("line", sa.Integer()),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("fix", sa.Text(), nullable=False),
        sa.Column("vuln_id", sa.String(100)),
        sa.Column("fixed_version", sa.String(100)),
        sa.Column("epss", sa.Float()),
        sa.Column("kev", sa.Boolean(), nullable=False),
    )
    op.create_table(
        "audit_logs",
        _pk(),
        _fk("account_id", "accounts.id"),
        _fk("user_id", "users.id", "SET NULL", True),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("target", sa.String(255), nullable=False),
        _ts("created_at"),
    )
    for table in _TABLES[1:]:
        op.create_index(f"ix_{table}_account_id", table, ["account_id"])
    op.create_index("ix_deps_scans_repository_id", "deps_scans", ["repository_id"])
    op.create_index("ix_deps_packages_scan_id", "deps_packages", ["scan_id"])
    op.create_index("ix_deps_findings_scan_id", "deps_findings", ["scan_id"])


def downgrade() -> None:
    for table in reversed(_TABLES):
        op.drop_table(table)
