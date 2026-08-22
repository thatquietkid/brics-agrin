"""Static bounding-box region registry for BRICS demo countries.

Coarse rectangles chosen for hackathon demo scope; they overlap neighboring
countries and carry no administrative precision (see implementation-plan-day6
S6.4 limitations).
"""

BRICS_REGIONS: dict[str, dict] = {
    "india": {
        "name": "India",
        "min_lat": 6.0,
        "max_lat": 36.0,
        "min_long": 68.0,
        "max_long": 98.0,
    },
    "brazil": {
        "name": "Brazil",
        "min_lat": -34.0,
        "max_lat": 6.0,
        "min_long": -74.0,
        "max_long": -32.0,
    },
    "china": {
        "name": "China",
        "min_lat": 18.0,
        "max_lat": 54.0,
        "min_long": 73.0,
        "max_long": 135.0,
    },
    "russia": {
        "name": "Russia",
        "min_lat": 41.0,
        "max_lat": 82.0,
        "min_long": 19.0,
        "max_long": 180.0,
    },
    "south_africa": {
        "name": "South Africa",
        "min_lat": -35.0,
        "max_lat": -22.0,
        "min_long": 16.0,
        "max_long": 33.0,
    },
}


def find_region(slug: str) -> dict | None:
    return BRICS_REGIONS.get(slug.strip().lower().replace("-", "_"))


def point_in_region(entry: dict, lat: float, long: float) -> bool:
    return (
        entry["min_lat"] <= lat <= entry["max_lat"]
        and entry["min_long"] <= long <= entry["max_long"]
    )


def region_for_point(lat: float, long: float) -> str | None:
    for slug, entry in BRICS_REGIONS.items():
        if point_in_region(entry, lat, long):
            return slug
    return None
