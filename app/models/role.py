"""Role model (scoped per account)."""

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base_model import BaseModel
from app.models.types import PkType


class Role(BaseModel):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(PkType, primary_key=True, autoincrement=True)
    account_id: Mapped[int] = mapped_column(PkType, ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
