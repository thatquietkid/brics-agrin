from datetime import datetime
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, Numeric, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class PublicDiseaseAlert(Base):
    __tablename__ = "public_disease_alerts"

    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    submitted_by: Mapped[str] = mapped_column(Text)
    crop: Mapped[str] = mapped_column(Text)
    disease: Mapped[str] = mapped_column(Text)
    lat: Mapped[float] = mapped_column(Numeric(9, 6))
    long: Mapped[float] = mapped_column(Numeric(9, 6))
    grid_key: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    matches_known_taxonomy: Mapped[bool] = mapped_column(Boolean, default=False)
    reported_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
