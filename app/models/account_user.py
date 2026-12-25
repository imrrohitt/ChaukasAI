"""AccountUser join model (tenant membership)."""

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base_model import BaseModel
from app.models.types import PkType


class AccountUser(BaseModel):
    __tablename__ = "account_users"

    id: Mapped[int] = mapped_column(PkType, primary_key=True, autoincrement=True)
    account_id: Mapped[int] = mapped_column(PkType, ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[int] = mapped_column(PkType, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    status: Mapped[str] = mapped_column(String(50), nullable=False, server_default="active")
    invited_by: Mapped[Optional[int]] = mapped_column(PkType, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    joined_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
