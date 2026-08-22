class TestRegionRegistry:
    def test_registry_contains_five_brics_regions_with_bboxes(self):
        from app.data.regions import BRICS_REGIONS

        assert set(BRICS_REGIONS) == {
            "india",
            "brazil",
            "china",
            "russia",
            "south_africa",
        }
        for slug, entry in BRICS_REGIONS.items():
            assert entry["name"], slug
            for bound in ("min_lat", "max_lat", "min_long", "max_long"):
                assert bound in entry, (slug, bound)

    def test_find_region_matches_slug_case_insensitively(self):
        from app.data.regions import find_region

        assert find_region("INDIA")["name"] == "India"
        assert find_region("South_Africa")["name"] == "South Africa"
        assert find_region("atlantis") is None


class TestRegionForPoint:
    def test_new_delhi_maps_to_india(self):
        from app.data.regions import region_for_point

        assert region_for_point(28.61, 77.20) == "india"

    def test_moscow_maps_to_russia(self):
        from app.data.regions import region_for_point

        assert region_for_point(55.75, 37.62) == "russia"

    def test_brasilia_maps_to_brazil(self):
        from app.data.regions import region_for_point

        assert region_for_point(-15.79, -47.88) == "brazil"

    def test_point_outside_all_regions_returns_none(self):
        from app.data.regions import region_for_point

        assert region_for_point(51.50, -0.12) is None

    def test_boundary_coordinates_are_inclusive(self):
        from app.data.regions import region_for_point

        india = BRICS_BOUNDS_INDIA
        assert region_for_point(india["min_lat"], 77.0) == "india"
        assert region_for_point(india["max_lat"], 77.0) == "india"


BRICS_BOUNDS_INDIA = {
    "min_lat": 6.0,
    "max_lat": 36.0,
    "min_long": 68.0,
    "max_long": 98.0,
}
