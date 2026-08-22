import io
import numpy as np
import pytest
from PIL import Image

from app.services.vision_inference import (
    _get_session,
    run_inference,
    postprocess_logits,
    diagnose_image,
)


class TestVisionInference:
    def test_model_loads_and_returns_38_logits(self):
        session = _get_session()
        input_name = session.get_inputs()[0].name
        assert input_name in ["input", "pixel_values"]

        dummy_input = np.random.randn(1, 3, 224, 224).astype(np.float32)
        logits = session.run(None, {input_name: dummy_input})[0]

        assert logits.shape == (1, 38)

    def test_run_inference_returns_logits(self):
        dummy_input = np.random.randn(1, 3, 224, 224).astype(np.float32)
        logits = run_inference(dummy_input)

        assert isinstance(logits, np.ndarray)
        assert logits.shape == (1, 38)

    def test_postprocess_logits_returns_top3_with_confidence(self):
        logits = np.random.randn(1, 38).astype(np.float32)
        top3 = postprocess_logits(logits)

        assert isinstance(top3, list)
        assert len(top3) == 3
        for item in top3:
            assert "class" in item
            assert "confidence" in item
            assert isinstance(item["class"], str)
            assert isinstance(item["confidence"], float)
            assert 0.0 <= item["confidence"] <= 1.0

        confidences = [item["confidence"] for item in top3]
        assert confidences == sorted(confidences, reverse=True)

    def test_postprocess_logits_class_names_from_labels(self):
        logits = np.zeros((1, 38), dtype=np.float32)
        logits[0, 37] = 10.0
        top3 = postprocess_logits(logits)

        assert top3[0]["class"] == "Tomato___healthy"

    @pytest.mark.asyncio
    async def test_diagnose_image_returns_full_dict(self):
        img = Image.open("tests/fixtures/tomato_healthy.jpg")
        buf = io.BytesIO()
        img.save(buf, format="JPEG")
        image_bytes = buf.getvalue()

        result = await diagnose_image(image_bytes)

        assert "predicted_class" in result
        assert "confidence" in result
        assert "top3" in result
        assert isinstance(result["top3"], list)
        assert len(result["top3"]) == 3
        assert 0.0 <= result["confidence"] <= 1.0
        assert result["predicted_class"] == result["top3"][0]["class"]