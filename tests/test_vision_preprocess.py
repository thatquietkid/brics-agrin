import io
import numpy as np
import pytest
from PIL import Image

from app.services.vision_inference import preprocess_image


class TestPreprocessImage:
    def test_returns_correct_shape_and_dtype(self):
        img = Image.new("RGB", (300, 300), color=(123, 45, 67))
        buf = io.BytesIO()
        img.save(buf, format="JPEG")
        image_bytes = buf.getvalue()

        result = preprocess_image(image_bytes)

        assert isinstance(result, np.ndarray)
        assert result.shape == (1, 3, 224, 224)
        assert result.dtype == np.float32

    def test_normalization_matches_totensor(self):
        img = Image.new("RGB", (300, 300), color=(255, 0, 0))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        image_bytes = buf.getvalue()

        result = preprocess_image(image_bytes)

        expected = np.zeros((1, 3, 224, 224), dtype=np.float32)
        expected[0, 0, :, :] = 1.0
        np.testing.assert_allclose(result, expected, rtol=1e-5, atol=1e-5)

    def test_handles_png_format(self):
        img = Image.new("RGB", (300, 300), color=(50, 100, 150))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        image_bytes = buf.getvalue()

        result = preprocess_image(image_bytes)
        assert result.shape == (1, 3, 224, 224)

    def test_handles_webp_format(self):
        img = Image.new("RGB", (300, 300), color=(50, 100, 150))
        buf = io.BytesIO()
        img.save(buf, format="WEBP")
        image_bytes = buf.getvalue()

        result = preprocess_image(image_bytes)
        assert result.shape == (1, 3, 224, 224)