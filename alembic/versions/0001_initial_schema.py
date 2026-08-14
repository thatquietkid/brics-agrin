"""initial schema: postgis extension + weather_cache, soil_cache, diagnostic_records, advisory_records

Revision ID: 0001
Revises:
Create Date: 2026-08-15

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")

    op.create_table(
        "weather_cache",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("lat", sa.Numeric(9, 6), nullable=False),
        sa.Column("long", sa.Numeric(9, 6), nullable=False),
        sa.Column("grid_key", sa.Text(), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "idx_weather_cache_grid", "weather_cache", ["grid_key", "expires_at"]
    )

    op.create_table(
        "soil_cache",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("lat", sa.Numeric(9, 6), nullable=False),
        sa.Column("long", sa.Numeric(9, 6), nullable=False),
        sa.Column("grid_key", sa.Text(), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("idx_soil_cache_grid", "soil_cache", ["grid_key", "expires_at"])

    op.create_table(
        "diagnostic_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("image_path", sa.Text(), nullable=False),
        sa.Column("predicted_class", sa.Text(), nullable=True),
        sa.Column("confidence", sa.Numeric(5, 4), nullable=True),
        sa.Column("top3", postgresql.JSONB(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )

    op.create_table(
        "advisory_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("lat", sa.Numeric(9, 6), nullable=False),
        sa.Column("long", sa.Numeric(9, 6), nullable=False),
        sa.Column(
            "diagnostic_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("diagnostic_records.id"),
            nullable=True,
        ),
        sa.Column("context_payload", postgresql.JSONB(), nullable=False),
        sa.Column("advisory_text", sa.Text(), nullable=True),
        sa.Column("language", sa.Text(), server_default="en", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_table("advisory_records")
    op.drop_table("diagnostic_records")
    op.drop_index("idx_soil_cache_grid", table_name="soil_cache")
    op.drop_table("soil_cache")
    op.drop_index("idx_weather_cache_grid", table_name="weather_cache")
    op.drop_table("weather_cache")
    op.execute("DROP EXTENSION IF EXISTS postgis")
