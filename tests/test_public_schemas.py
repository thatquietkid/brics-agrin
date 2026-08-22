import pytest
from pydantic import ValidationError

from app.schemas.public import DiseaseAlertRequest

BASE = {
    "crop": "tomato",
    "disease": "early blight",
    "location": {"lat": 28.61, "long": 77.20},
    "severity": "high",
}


def make_request(**overrides):
    payload = {**BASE, **overrides}
    return payload


class TestDiseaseAlertRequestValidation:
    def test_valid_minimal_request_builds(self):
        req = DiseaseAlertRequest(**make_request())

        assert req.crop == "tomato"
        assert req.notes is None
        assert req.image_url is None
        assert req.reported_at is None

    def test_severity_restricted_to_closed_set(self):
        for bad in ("severe", "extreme", ""):
            with pytest.raises(ValidationError):
                DiseaseAlertRequest(**make_request(severity=bad))

    def test_crop_and_disease_required_non_empty(self):
        with pytest.raises(ValidationError):
            DiseaseAlertRequest(**make_request(crop="   "))

        with pytest.raises(ValidationError):
            DiseaseAlertRequest(**make_request(disease=""))

    def test_length_caps_reject_oversized_fields(self):
        with pytest.raises(ValidationError):
            DiseaseAlertRequest(**make_request(crop="x" * 65))
        with pytest.raises(ValidationError):
            DiseaseAlertRequest(**make_request(disease="x" * 129))
        with pytest.raises(ValidationError):
            DiseaseAlertRequest(**make_request(notes="x" * 1001))

    def test_image_url_must_be_http_s(self):
        DiseaseAlertRequest(
            **make_request(image_url="https://example.com/leaf.jpg")
        )

        with pytest.raises(ValidationError):
            DiseaseAlertRequest(**make_request(image_url="ftp://example.com/leaf.jpg"))
        with pytest.raises(ValidationError):
            DiseaseAlertRequest(**make_request(image_url="not-a-url"))

    def test_location_bounds_enforced(self):
        with pytest.raises(ValidationError):
            DiseaseAlertRequest(
                **make_request(location={"lat": 95.0, "long": 10.0})
            )
        with pytest.raises(ValidationError):
            DiseaseAlertRequest(
                **make_request(location={"lat": 10.0, "long": -200.0})
            )

    def test_whitespace_trimmed_on_text_fields(self):
        req = DiseaseAlertRequest(
            **make_request(crop="  tomato ", disease=" early blight ", severity="HIGH")
        )

        assert req.crop == "tomato"
        assert req.disease == "early blight"
        assert req.severity == "high"
