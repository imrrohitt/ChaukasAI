"""create identity, tenant, and company tables

Revision ID: 20260101_000001
Revises:
"""

from alembic import op
import sqlalchemy as sa

revision = "20260101_000001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "accounts",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("slug", sa.String(length=255), nullable=False, unique=True),
        sa.Column("plan", sa.String(length=50), nullable=True),
        sa.Column("status", sa.String(length=50), nullable=False, server_default="active"),
        sa.Column("settings", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "users",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("email", sa.String(length=255), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("avatar", sa.String(length=512), nullable=True),
        sa.Column("status", sa.String(length=50), nullable=False, server_default="active"),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "account_users",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("account_id", sa.BigInteger(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False, server_default="active"),
        sa.Column("invited_by", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_unique_constraint("uq_account_users_account_user", "account_users", ["account_id", "user_id"])
    op.create_index("ix_account_users_account_id", "account_users", ["account_id"])
    op.create_index("ix_account_users_user_id", "account_users", ["user_id"])

    op.create_table(
        "roles",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("account_id", sa.BigInteger(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_unique_constraint("uq_roles_account_slug", "roles", ["account_id", "slug"])
    op.create_index("ix_roles_account_id", "roles", ["account_id"])

    op.create_table(
        "permissions",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("resource", sa.String(length=100), nullable=False),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
    )
    op.create_unique_constraint("uq_permissions_resource_action", "permissions", ["resource", "action"])

    op.create_table(
        "role_permissions",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("role_id", sa.BigInteger(), sa.ForeignKey("roles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("permission_id", sa.BigInteger(), sa.ForeignKey("permissions.id", ondelete="CASCADE"), nullable=False),
    )
    op.create_unique_constraint("uq_role_permissions_role_permission", "role_permissions", ["role_id", "permission_id"])
    op.create_index("ix_role_permissions_role_id", "role_permissions", ["role_id"])
    op.create_index("ix_role_permissions_permission_id", "role_permissions", ["permission_id"])

    op.create_table(
        "account_user_roles",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("account_user_id", sa.BigInteger(), sa.ForeignKey("account_users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role_id", sa.BigInteger(), sa.ForeignKey("roles.id", ondelete="CASCADE"), nullable=False),
    )
    op.create_unique_constraint(
        "uq_account_user_roles_account_user_role",
        "account_user_roles",
        ["account_user_id", "role_id"],
    )
    op.create_index("ix_account_user_roles_account_user_id", "account_user_roles", ["account_user_id"])
    op.create_index("ix_account_user_roles_role_id", "account_user_roles", ["role_id"])

    op.create_table(
        "departments",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("account_id", sa.BigInteger(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_unique_constraint("uq_departments_account_name", "departments", ["account_id", "name"])
    op.create_index("ix_departments_account_id", "departments", ["account_id"])


def downgrade() -> None:
    op.drop_index("ix_departments_account_id", table_name="departments")
    op.drop_constraint("uq_departments_account_name", "departments", type_="unique")
    op.drop_table("departments")
    op.drop_index("ix_account_user_roles_role_id", table_name="account_user_roles")
    op.drop_index("ix_account_user_roles_account_user_id", table_name="account_user_roles")
    op.drop_constraint("uq_account_user_roles_account_user_role", "account_user_roles", type_="unique")
    op.drop_table("account_user_roles")
    op.drop_index("ix_role_permissions_permission_id", table_name="role_permissions")
    op.drop_index("ix_role_permissions_role_id", table_name="role_permissions")
    op.drop_constraint("uq_role_permissions_role_permission", "role_permissions", type_="unique")
    op.drop_table("role_permissions")
    op.drop_constraint("uq_permissions_resource_action", "permissions", type_="unique")
    op.drop_table("permissions")
    op.drop_index("ix_roles_account_id", table_name="roles")
    op.drop_constraint("uq_roles_account_slug", "roles", type_="unique")
    op.drop_table("roles")
    op.drop_index("ix_account_users_user_id", table_name="account_users")
    op.drop_index("ix_account_users_account_id", table_name="account_users")
    op.drop_constraint("uq_account_users_account_user", "account_users", type_="unique")
    op.drop_table("account_users")
    op.drop_table("users")
    op.drop_table("accounts")
