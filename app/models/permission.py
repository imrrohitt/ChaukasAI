"""Global permission catalog row (resource + action)."""

from typing import Optional

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base_model import BaseModel
from app.models.types import PkType


class Permission(BaseModel):
    __tablename__ = "permissions"

    id: Mapped[int] = mapped_column(PkType, primary_key=True, autoincrement=True)
    resource: Mapped[str] = mapped_column(String(100), nullable=False)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    def key(self) -> str:
        return f"{self.resource}:{self.action}"
