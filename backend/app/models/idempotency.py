from datetime import datetime
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class IdempotencyRecord(Base):
    __tablename__ = "idempotency_records"

    id: Mapped[UUID] = mapped_column(
        sa.UUID(as_uuid=True),
        primary_key=True,
        server_default=sa.text("gen_random_uuid()"),
    )
    user_id: Mapped[UUID] = mapped_column(
        sa.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False, index=True
    )
    idempotency_key: Mapped[str] = mapped_column(sa.Text, nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(sa.Text, nullable=False)
    response_status_code: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    response_body: Mapped[dict[str, object]] = mapped_column(sa.JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), nullable=False,
        server_default=sa.text("now()"),
    )

    user: Mapped["User"] = relationship("User", back_populates="idempotency_records")

    __table_args__ = (
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_idempotency_user_key"),
    )

    def __repr__(self) -> str:
        return f"<IdempotencyRecord user_id={self.user_id} key={self.idempotency_key}>"
