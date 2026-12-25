"""Join: account role ↔ global permission."""

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base_model import BaseModel
from app.models.types import PkType


class RolePermission(BaseModel):
    __tablename__ = "role_permissions"

    id: Mapped[int] = mapped_column(PkType, primary_key=True, autoincrement=True)
    role_id: Mapped[int] = mapped_column(PkType, ForeignKey("roles.id", ondelete="CASCADE"), nullable=False)
    permission_id: Mapped[int] = mapped_column(
        PkType, ForeignKey("permissions.id", ondelete="CASCADE"), nullable=False
    )
