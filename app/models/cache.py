from datetime import datetime
from uuid import uuid4

from sqlalchemy import DateTime, Index, Numeric, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class WeatherCache(Base):
    __tablename__ = "weather_cache"
    __table_args__ = (Index("idx_weather_cache_grid", "grid_key", "expires_at"),)

    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    lat: Mapped[float] = mapped_column(Numeric(9, 6))
    long: Mapped[float] = mapped_column(Numeric(9, 6))
    grid_key: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict] = mapped_column(JSONB)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SoilCache(Base):
    __tablename__ = "soil_cache"
    __table_args__ = (Index("idx_soil_cache_grid", "grid_key", "expires_at"),)

    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    lat: Mapped[float] = mapped_column(Numeric(9, 6))
    long: Mapped[float] = mapped_column(Numeric(9, 6))
    grid_key: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict] = mapped_column(JSONB)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
