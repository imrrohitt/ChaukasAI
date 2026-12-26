"""remember GitHub's repository id so renames keep their history

Revision ID: 20261226_000005
Revises: 20261226_000004
"""

import sqlalchemy as sa
from alembic import op

revision = "20261226_000005"
down_revision = "20261226_000004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("deps_repositories", sa.Column("github_id", sa.BigInteger()))
    op.create_index("ix_deps_repositories_account_github", "deps_repositories", ["account_id", "github_id"])


def downgrade() -> None:
    op.drop_index("ix_deps_repositories_account_github", table_name="deps_repositories")
    op.drop_column("deps_repositories", "github_id")
