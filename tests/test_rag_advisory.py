import pytest
from decimal import Decimal
from app.services.rag_advisory import (
    build_context_payload,
    build_advisory_prompt,
    retrieve_fao_context,
    _generate_fallback_advisory,
    _sanitize_for_json,
)


class TestSanitizeForJson:
    def test_decimal_converted_to_float(self):
        assert _sanitize_for_json(Decimal("0.9876")) == 0.9876
        assert isinstance(_sanitize_for_json(Decimal("0.9876")), float)

    def test_nested_structures_sanitized(self):
        payload = {
            "confidence": Decimal("0.92"),
            "nested": {"score": Decimal("1.5"), "items": [Decimal("2.5"), "text"]},
        }
        result = _sanitize_for_json(payload)
        assert isinstance(result["confidence"], float)
        assert isinstance(result["nested"]["score"], float)
        assert isinstance(result["nested"]["items"][0], float)
        assert result["nested"]["items"][1] == "text"

    def test_non_decimal_passthrough(self):
        obj = {"a": 1, "b": "x", "c": [1.5, None, True], "d": {"e": "f"}}
        assert _sanitize_for_json(obj) == obj

    def test_build_context_payload_strips_decimals(self):
        env_data = {"soil": {"ph": 6.5}, "weather": {"temp": 24}}
        diag_data = {"predicted_class": "Squash___Powdery_mildew", "confidence": Decimal("0.9876")}
        fao_chunks = [{"source_doc": "squash.md", "content": "Apply sulfur", "score": Decimal("0.9")}]

        payload = build_context_payload(env_data, diag_data, fao_chunks)

        def _assert_no_decimals(obj):
            assert not isinstance(obj, Decimal)
            if isinstance(obj, dict):
                for v in obj.values():
                    _assert_no_decimals(v)
            elif isinstance(obj, list):
                for v in obj:
                    _assert_no_decimals(v)

        _assert_no_decimals(payload)


class TestRAGAdvisoryService:
    def test_build_context_payload(self):
        env_data = {"soil": {"ph": 6.5}, "weather": {"temp": 24}}
        diag_data = {"predicted_class": "Tomato___Early_blight", "confidence": 0.92}
        fao_chunks = [{"source_doc": "tomato.md", "content": "Prune infected leaves"}]

        payload = build_context_payload(env_data, diag_data, fao_chunks)
        assert "environmental" in payload
        assert "diagnostic" in payload
        assert payload["diagnostic"]["predicted_class"] == "Tomato___Early_blight"
        assert len(payload["fao_guidance"]) == 1

    def test_build_advisory_prompt(self):
        payload = {"environmental": {}, "diagnostic": {}}
        messages = build_advisory_prompt(payload, target_language="hi")

        assert len(messages) == 2
        assert messages[0]["role"] == "system"
        assert "Hindi" in messages[0]["content"]
        assert messages[1]["role"] == "user"

    def test_retrieve_fao_context(self):
        chunks = retrieve_fao_context(crop="tomato", disease="early_blight", top_k=2)
        assert isinstance(chunks, list)
        assert len(chunks) > 0
        assert "source_doc" in chunks[0]
        assert "content" in chunks[0]

    def test_fallback_advisory_generation(self):
        messages = [{"role": "system", "content": "test"}, {"role": "user", "content": "test"}]
        text = _generate_fallback_advisory(messages)
        assert "7-Day Farmer Action Plan" in text
        assert "Day 1-2" in text
