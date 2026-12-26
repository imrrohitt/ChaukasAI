"""several GitHub accounts per workspace, and repositories added by link

Revision ID: 20261225_000003
Revises: 20261225_000002
"""

import sqlalchemy as sa
from alembic import op

revision = "20261225_000003"
down_revision = "20261225_000002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("uq_github_connections_account", "github_connections", type_="unique")
    op.create_unique_constraint(
        "uq_github_connections_account_login", "github_connections", ["account_id", "github_login"]
    )
    op.create_index("ix_github_connections_account_id", "github_connections", ["account_id"])
    op.add_column("deps_repositories", sa.Column("added_at", sa.DateTime(timezone=True)))
    op.add_column("deps_repositories", sa.Column("description", sa.String(500)))
    op.add_column("deps_repositories", sa.Column("language", sa.String(60)))


def downgrade() -> None:
    for column in ("language", "description", "added_at"):
        op.drop_column("deps_repositories", column)
    op.drop_index("ix_github_connections_account_id", table_name="github_connections")
    op.drop_constraint("uq_github_connections_account_login", "github_connections", type_="unique")
    # The old schema allows one connection per workspace: keep the oldest.
    op.execute(
        "DELETE FROM github_connections WHERE id NOT IN "
        "(SELECT MIN(id) FROM github_connections GROUP BY account_id)"
    )
    op.create_unique_constraint("uq_github_connections_account", "github_connections", ["account_id"])
