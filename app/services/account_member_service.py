"""List users in the current account."""

from sqlalchemy import or_, select

from app.models.account_user import AccountUser
from app.models.account_user_role import AccountUserRole
from app.models.role import Role
from app.models.user import User
from app.services.base_service import BaseService


class AccountMemberService(BaseService):
    def list_members(self, account_id: int, q: str | None = None, workspace_role_slug: str | None = None) -> dict:
        stmt = (
            select(User.id, User.name, User.email)
            .join(AccountUser, AccountUser.user_id == User.id)
            .where(
                AccountUser.account_id == account_id,
                AccountUser.status == "active",
                User.status == "active",
            )
        )
        wr = (workspace_role_slug or "").strip().lower()
        if wr:
            stmt = (
                stmt.join(AccountUserRole, AccountUserRole.account_user_id == AccountUser.id)
                .join(Role, Role.id == AccountUserRole.role_id)
                .where(Role.account_id == account_id, Role.slug == wr)
            )
        nq = (q or "").strip()
        if nq:
            like = f"%{nq}%"
            stmt = stmt.where(or_(User.name.ilike(like), User.email.ilike(like)))
        stmt = stmt.order_by(User.name.asc())
        rows = self.db.execute(stmt).all()
        return self.success([{"id": r.id, "name": r.name, "email": r.email} for r in rows])
