import pytest
from app.services.rag_advisory import (
    build_context_payload,
    build_advisory_prompt,
    retrieve_fao_context,
    _generate_fallback_advisory,
)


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
