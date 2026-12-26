"""company GitHub tokens, and connected sources with synced repositories

Revision ID: 20261226_000004
Revises: 20261225_000003
"""

import sqlalchemy as sa
from alembic import op

revision = "20261226_000004"
down_revision = "20261225_000003"
branch_labels = None
depends_on = None

Id = sa.BigInteger()


def _ts(name, nullable=True):
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "github_tokens",
        sa.Column("id", Id, primary_key=True, autoincrement=True),
        sa.Column("account_id", Id, sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by_user_id", Id, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("token_encrypted", sa.Text(), nullable=False),
        sa.Column("token_hint", sa.String(8), nullable=False),
        sa.Column("github_login", sa.String(100), nullable=False),
        sa.Column("avatar_url", sa.String(512)),
        sa.Column("scopes", sa.String(500)),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("last_error", sa.String(500)),
        _ts("expires_at"),
        sa.Column("rate_limit", sa.Integer()),
        sa.Column("rate_remaining", sa.Integer()),
        _ts("last_used_at"),
        _ts("created_at", False),
        sa.UniqueConstraint("account_id", "name", name="uq_github_tokens_account_name"),
    )
    op.create_index("ix_github_tokens_account_id", "github_tokens", ["account_id"])

    op.create_table(
        "github_sources",
        sa.Column("id", Id, primary_key=True, autoincrement=True),
        sa.Column("account_id", Id, sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_id", Id, sa.ForeignKey("github_tokens.id", ondelete="SET NULL")),
        sa.Column("created_by_user_id", Id, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("target", sa.String(200), nullable=False),
        sa.Column("account_type", sa.String(30)),
        sa.Column("avatar_url", sa.String(512)),
        sa.Column("sync_status", sa.String(20), nullable=False),
        sa.Column("sync_error", sa.String(500)),
        _ts("sync_requested_at", False),
        _ts("synced_at"),
        sa.Column("repo_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("truncated", sa.Boolean(), nullable=False, server_default=sa.false()),
        _ts("created_at", False),
        sa.UniqueConstraint("account_id", "kind", "target", name="uq_github_sources_account_target"),
    )
    op.create_index("ix_github_sources_account_id", "github_sources", ["account_id"])
    op.create_index("ix_github_sources_token_id", "github_sources", ["token_id"])

    op.add_column("deps_repositories", sa.Column("source_id", Id))
    op.create_foreign_key(
        "fk_deps_repositories_source", "deps_repositories", "github_sources", ["source_id"], ["id"], ondelete="SET NULL"
    )
    op.create_index("ix_deps_repositories_source_id", "deps_repositories", ["source_id"])
    for name in ("is_private", "is_fork", "is_archived"):
        op.add_column("deps_repositories", sa.Column(name, sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("deps_repositories", _ts("pushed_at"))
    op.add_column("deps_repositories", _ts("synced_at"))

    # Carry over what was connected before: accounts, then repositories added by link.
    # They arrive as "failed" with a note so the screen offers "Sync now".
    note = "'Press Sync to fetch the repositories.'"
    op.execute(
        "INSERT INTO github_sources (account_id, created_by_user_id, kind, target, account_type, avatar_url, "
        "sync_status, sync_error, sync_requested_at, created_at) "
        "SELECT account_id, connected_by_user_id, 'account', github_login, account_type, avatar_url, "
        f"'failed', {note}, created_at, created_at FROM github_connections"
    )
    op.execute(
        "INSERT INTO github_sources (account_id, kind, target, sync_status, sync_error, sync_requested_at, created_at) "
        f"SELECT account_id, 'repository', full_name, 'failed', {note}, added_at, added_at "
        "FROM deps_repositories WHERE added_at IS NOT NULL"
    )
    op.execute(
        "UPDATE deps_repositories r SET source_id = s.id FROM github_sources s "
        "WHERE s.account_id = r.account_id AND ((s.kind = 'repository' AND s.target = r.full_name) "
        "OR (s.kind = 'account' AND lower(s.target) = lower(split_part(r.full_name, '/', 1))))"
    )
    op.drop_column("deps_repositories", "added_at")
    op.drop_table("github_connections")


def downgrade() -> None:
    op.create_table(
        "github_connections",
        sa.Column("id", Id, primary_key=True, autoincrement=True),
        sa.Column("account_id", Id, sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("connected_by_user_id", Id, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("github_login", sa.String(100), nullable=False),
        sa.Column("github_id", Id, nullable=False),
        sa.Column("account_type", sa.String(30), nullable=False),
        sa.Column("avatar_url", sa.String(512)),
        _ts("created_at", False),
        sa.UniqueConstraint("account_id", "github_login", name="uq_github_connections_account_login"),
    )
    op.create_index("ix_github_connections_account_id", "github_connections", ["account_id"])
    # GitHub's numeric id is not kept in github_sources; 0 marks "unknown" until reconnected.
    op.execute(
        "INSERT INTO github_connections (account_id, connected_by_user_id, github_login, github_id, account_type, "
        "avatar_url, created_at) SELECT DISTINCT ON (account_id, target) account_id, created_by_user_id, target, 0, "
        "COALESCE(account_type, 'User'), avatar_url, created_at FROM github_sources WHERE kind = 'account'"
    )
    op.add_column("deps_repositories", _ts("added_at"))
    op.execute(
        "UPDATE deps_repositories r SET added_at = s.created_at FROM github_sources s "
        "WHERE s.id = r.source_id AND s.kind = 'repository'"
    )
    op.drop_index("ix_deps_repositories_source_id", table_name="deps_repositories")
    op.drop_constraint("fk_deps_repositories_source", "deps_repositories", type_="foreignkey")
    for name in ("source_id", "is_private", "is_fork", "is_archived", "pushed_at", "synced_at"):
        op.drop_column("deps_repositories", name)
    op.drop_table("github_sources")
    op.drop_table("github_tokens")
