from datetime import datetime
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, Numeric, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class AdvisoryRecord(Base):
    __tablename__ = "advisory_records"

    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    lat: Mapped[float] = mapped_column(Numeric(9, 6))
    long: Mapped[float] = mapped_column(Numeric(9, 6))
    diagnostic_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("diagnostic_records.id"), nullable=True
    )
    context_payload: Mapped[dict] = mapped_column(JSONB)
    advisory_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    language: Mapped[str] = mapped_column(Text, default="en", server_default="en")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
