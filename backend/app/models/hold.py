from datetime import datetime
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class Hold(Base):
    __tablename__ = "holds"

    id: Mapped[UUID] = mapped_column(
        sa.UUID(as_uuid=True),
        primary_key=True,
        server_default=sa.text("gen_random_uuid()"),
    )
    event_id: Mapped[UUID] = mapped_column(
        sa.UUID(as_uuid=True), sa.ForeignKey("events.id"), nullable=False, index=True
    )
    user_id: Mapped[UUID] = mapped_column(
        sa.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False, index=True
    )
    quantity: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    seat_numbers: Mapped[list[str]] = mapped_column(
        sa.JSON, nullable=False, default=list, server_default=sa.text("'[]'"),
    )
    status: Mapped[str] = mapped_column(
        sa.Text, nullable=False, default="ACTIVE", server_default="ACTIVE", index=True
    )
    expires_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), nullable=False,
        server_default=sa.text("now()"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), nullable=False,
        server_default=sa.text("now()"),
        onupdate=sa.text("now()"),
    )

    event: Mapped["Event"] = relationship("Event", back_populates="holds")
    user: Mapped["User"] = relationship("User", back_populates="holds")
    booking: Mapped["Booking | None"] = relationship(
        "Booking", back_populates="hold", uselist=False, cascade="all, delete-orphan"
    )

    __table_args__ = (
        sa.CheckConstraint("quantity > 0", name="ck_holds_quantity_positive"),
        sa.CheckConstraint(
            "status IN ('ACTIVE','CONFIRMED','CANCELLED','EXPIRED')",
            name="ck_holds_status_valid",
        ),
        sa.Index(
            "ix_holds_event_active_expiry",
            "event_id",
            "expires_at",
            postgresql_where=sa.text("status = 'ACTIVE'"),
        ),
        sa.Index("ix_holds_user_created", "user_id", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<Hold id={self.id} event_id={self.event_id} user_id={self.user_id} qty={self.quantity} status={self.status}>"
