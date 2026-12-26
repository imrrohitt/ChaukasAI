"""a repository can be mapped to its own token

Revision ID: 20261226_000006
Revises: 20261226_000005
"""

import sqlalchemy as sa
from alembic import op

revision = "20261226_000006"
down_revision = "20261226_000005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("deps_repositories", sa.Column("token_id", sa.BigInteger()))
    op.create_foreign_key(
        "fk_deps_repositories_token", "deps_repositories", "github_tokens", ["token_id"], ["id"], ondelete="SET NULL"
    )
    op.create_index("ix_deps_repositories_token_id", "deps_repositories", ["token_id"])


def downgrade() -> None:
    op.drop_index("ix_deps_repositories_token_id", table_name="deps_repositories")
    op.drop_constraint("fk_deps_repositories_token", "deps_repositories", type_="foreignkey")
    op.drop_column("deps_repositories", "token_id")
