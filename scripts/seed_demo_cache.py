"""Pre-warm weather_cache/soil_cache for the fixed demo coordinate set (Day 7).

Calls the real environmental aggregator fetchers against the configured
DATABASE_URL so seeded rows are byte-identical to live-fetched ones. Run this
before a demo (weather TTL is 3h, soil TTL is 30d) and after any
`docker compose down -v` wipe:

    python scripts/seed_demo_cache.py            # seed all six points
    python scripts/seed_demo_cache.py punjab sorriso
    python scripts/seed_demo_cache.py --list

Requires network access to SoilGrids/Open-Meteo and a reachable Postgres;
the script fails loudly rather than seeding fabricated data.
"""

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import select  # noqa: E402

from app.config import settings  # noqa: E402
from app.db import Base  # noqa: E402
from app.models.cache import SoilCache, WeatherCache  # noqa: E402
from app.services.environmental_aggregator import (  # noqa: E402
    DEFAULT_SOIL_DATA,
    OpenMeteoError,
    SoilGridsError,
    fetch_soil,
    fetch_weather,
    get_grid_key,
    upsert_soil_cache,
    upsert_weather_cache,
)

# Coordinates chosen where SoilGrids verifiably serves real data (2026-08-22
# probes): several nominally agricultural points return HTTP 200 with null
# means from SoilGrids, which the aggregator now treats as upstream failure.
DEMO_POINTS = [
    ("punjab", "Mansa, Punjab (IN)", 30.50, 75.50),
    ("madhyapradesh", "Vidisha, Madhya Pradesh (IN)", 23.31, 77.44),
    ("sorriso", "Primavera do Leste, Mato Grosso (BR)", -15.54, -54.34),
    ("hebei", "Quzhou County, Hebei (CN)", 36.76, 114.95),
    ("stavropol", "Stavropol Krai (RU)", 45.43, 40.20),
    ("freestate", "Hertzogville, Free State (ZA)", -28.09, 26.08),
]


async def seed_point(session_factory, name: str, label: str, lat: float, long: float) -> bool:
    grid_key = get_grid_key(lat, long)
    print(f"[{name}] {label} @ ({lat}, {long}) grid_key={grid_key}")
    try:
        soil = await fetch_soil(lat, long)
        weather = await fetch_weather(lat, long)
    except SoilGridsError as exc:
        print(f"[{name}] FAILED to fetch soil (not seeding): {exc}")
        return False
    except OpenMeteoError as exc:
        print(f"[{name}] FAILED to fetch weather (not seeding): {exc}")
        return False

    if soil == DEFAULT_SOIL_DATA:
        print(
            f"[{name}] REFUSING to seed: soil payload is byte-identical to the "
            "static defaults — looks like substituted data, not measurements."
        )
        return False

    with session_factory() as db:
        upsert_soil_cache(db, lat, long, grid_key, soil)
        upsert_weather_cache(db, lat, long, grid_key, weather)
        soil_row = db.scalar(
            select(SoilCache).where(SoilCache.grid_key == grid_key)
        )
        weather_row = db.scalar(
            select(WeatherCache).where(WeatherCache.grid_key == grid_key)
        )
        assert soil_row is not None and weather_row is not None

    print(
        f"[{name}] seeded: soil pH={soil['ph']} texture={soil['texture']!r}; "
        f"weather mean={weather['temperature_c']}°C rain={weather['rainfall_mm']}mm"
    )
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "names",
        nargs="*",
        help="Optional subset of point names to seed (default: all)",
    )
    parser.add_argument(
        "--list", action="store_true", help="List demo points + grid keys and exit"
    )
    args = parser.parse_args()

    if args.list:
        for name, label, lat, long in DEMO_POINTS:
            print(f"{name:15s} {label:35s} grid_key={get_grid_key(lat, long)}")
        return 0

    selected = DEMO_POINTS
    if args.names:
        wanted = {n.lower().strip() for n in args.names}
        known = {p[0] for p in DEMO_POINTS}
        unknown = wanted - known
        if unknown:
            print(f"Unknown point name(s): {', '.join(sorted(unknown))}")
            print(f"Valid names: {', '.join(sorted(known))}")
            return 2
        selected = [p for p in DEMO_POINTS if p[0] in wanted]

    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import sessionmaker

    try:
        engine = create_engine(settings.database_url)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:
        print(f"Postgres not reachable at {settings.database_url}: {exc}")
        print("Start the stack first: docker compose up -d postgres")
        return 1

    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine)

    failures = 0
    for name, label, lat, long in selected:
        success = asyncio.run(seed_point(session_factory, name, label, lat, long))
        if not success:
            failures += 1

    if failures:
        print(f"Done with {failures}/{len(selected)} failure(s); cache NOT poisoned "
              "(failed points were skipped, not fabricated).")
        return 1
    print(f"All {len(selected)} demo point(s) seeded successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
