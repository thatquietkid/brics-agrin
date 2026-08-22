"""ONNX vision inference pipeline for leaf disease classification."""

import io
import json
import numpy as np
from pathlib import Path
from typing import Any

import onnxruntime as ort
from PIL import Image

from app.config import settings


_session: ort.InferenceSession | None = None
_class_names: list[str] | None = None


def _get_session() -> ort.InferenceSession:
    global _session
    if _session is None:
        _session = ort.InferenceSession(settings.vision_model_path, providers=["CPUExecutionProvider"])
    return _session


def _get_class_names() -> list[str]:
    global _class_names
    if _class_names is None:
        with open(settings.vision_labels_path, "r") as f:
            _class_names = json.load(f)
    return _class_names


def preprocess_image(image_bytes: bytes) -> np.ndarray:
    """Preprocess image bytes to model input tensor.

    Pipeline: Resize(256) -> ToTensor (HWC uint8 -> CHW float32 [0,1]).
    Output: float32 tensor of shape (1, 3, 256, 256), NCHW format.
    """
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    img = img.resize((224, 224), Image.Resampling.BILINEAR)

    img_array = np.array(img, dtype=np.float32) / 255.0
    img_array = np.transpose(img_array, (2, 0, 1))
    img_array = np.expand_dims(img_array, axis=0)

    return img_array.astype(np.float32)


def run_inference(input_tensor: np.ndarray) -> np.ndarray:
    """Run ONNX inference synchronously. Returns raw logits."""
    session = _get_session()
    input_name = session.get_inputs()[0].name
    logits = session.run(None, {input_name: input_tensor})[0]
    return logits


def postprocess_logits(logits: np.ndarray) -> list[dict[str, Any]]:
    """Convert logits to top-3 predictions with class names and confidence."""
    class_names = _get_class_names()

    exp_logits = np.exp(logits - np.max(logits, axis=1, keepdims=True))
    probs = exp_logits / np.sum(exp_logits, axis=1, keepdims=True)

    top3_indices = np.argsort(probs[0])[::-1][:3]
    top3_probs = probs[0][top3_indices]

    results = []
    for idx, prob in zip(top3_indices, top3_probs):
        results.append({
            "class": class_names[int(idx)],
            "confidence": float(prob),
        })
    return results


async def diagnose_image(image_bytes: bytes) -> dict[str, Any]:
    """Full inference pipeline: preprocess -> inference -> postprocess."""
    import asyncio

    input_tensor = preprocess_image(image_bytes)
    logits = await asyncio.to_thread(run_inference, input_tensor)
    top3 = postprocess_logits(logits)

    predicted_class = top3[0]["class"]
    confidence = top3[0]["confidence"]

    return {
        "predicted_class": predicted_class,
        "confidence": confidence,
        "top3": top3,
    }