"""AccountUserRole join model (RBAC: which role a user has in an account)."""

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base_model import BaseModel
from app.models.types import PkType


class AccountUserRole(BaseModel):
    __tablename__ = "account_user_roles"

    id: Mapped[int] = mapped_column(PkType, primary_key=True, autoincrement=True)
    account_user_id: Mapped[int] = mapped_column(PkType, ForeignKey("account_users.id", ondelete="CASCADE"), nullable=False)
    role_id: Mapped[int] = mapped_column(PkType, ForeignKey("roles.id", ondelete="CASCADE"), nullable=False)
