"""dependency tree, package details and advisory details for the scan report

Revision ID: 20261226_000007
Revises: 20261226_000006
"""

import sqlalchemy as sa
from alembic import op

revision = "20261226_000007"
down_revision = "20261226_000006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("deps_scans", sa.Column("details", sa.JSON(), nullable=True))
    op.add_column("deps_packages", sa.Column("relation", sa.String(12), nullable=False, server_default="direct"))
    op.add_column("deps_packages", sa.Column("meta", sa.JSON(), nullable=True))
    op.add_column("deps_findings", sa.Column("advisory", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("deps_findings", "advisory")
    op.drop_column("deps_packages", "meta")
    op.drop_column("deps_packages", "relation")
    op.drop_column("deps_scans", "details")
