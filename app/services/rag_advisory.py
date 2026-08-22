"""Multilingual RAG & Advisory Engine Service."""

import logging
from decimal import Decimal
from typing import Any

from fastembed import TextEmbedding
from qdrant_client import QdrantClient
from qdrant_client.models import FieldCondition, Filter, MatchValue

from app.config import settings

logger = logging.getLogger(__name__)

_embedding_model: TextEmbedding | None = None


class GroqError(Exception):
    """Raised when Groq LLM API invocation fails."""
    pass


class QdrantError(Exception):
    """Raised when vector database query fails."""
    pass


def _get_embedding_model() -> TextEmbedding:
    global _embedding_model
    if _embedding_model is None:
        _embedding_model = TextEmbedding(model_name=settings.embedding_model)
    return _embedding_model


def get_embedding(text: str) -> list[float]:
    """Generate 384-dimensional embedding for a text string using FastEmbed."""
    model = _get_embedding_model()
    embeddings = list(model.embed([text]))
    return embeddings[0].tolist()


def retrieve_fao_context(crop: str, disease: str | None = None, top_k: int = 3) -> list[dict[str, Any]]:
    """Retrieve relevant FAO advisory passages from Qdrant vector collection."""
    try:
        client = QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key or None)
        query_str = f"{crop} {disease or ''} integrated pest management farming advisory"
        query_vector = get_embedding(query_str)

        # Scoped filter by crop or general guidance
        crop_lower = (crop or "").lower().strip()
        filter_conditions = [
            FieldCondition(key="crop", match=MatchValue(value=crop_lower)),
        ]

        query_filter = Filter(should=filter_conditions)

        search_result = client.query_points(
            collection_name=settings.qdrant_collection,
            query=query_vector,
            query_filter=query_filter,
            limit=top_k,
        ).points

        # Fallback to unfiltered search if no crop-specific points found
        if not search_result:
            search_result = client.query_points(
                collection_name=settings.qdrant_collection,
                query=query_vector,
                limit=top_k,
            ).points

        passages = []
        for hit in search_result:
            payload = hit.payload or {}
            passages.append({
                "source_doc": payload.get("source_doc", "FAO Guidelines"),
                "title": payload.get("title", "FAO Advisory"),
                "header": payload.get("header", ""),
                "content": payload.get("content", ""),
                "score": float(hit.score),
            })
        return passages

    except Exception as e:
        logger.warning(f"Qdrant retrieval warning: {e}. Falling back to default passages.")
        return [
            {
                "source_doc": "fao_general.md",
                "title": "FAO General Guidelines",
                "header": "Crop Management",
                "content": f"Maintain optimal soil moisture and scout fields regularly for {crop} health.",
                "score": 1.0,
            }
        ]


def _sanitize_for_json(obj: Any) -> Any:
    """Recursively convert Decimal objects to float for JSON/JSONB compatibility."""
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, dict):
        return {k: _sanitize_for_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize_for_json(v) for v in obj]
    return obj


def build_context_payload(
    env_data: dict[str, Any],
    diag_data: dict[str, Any] | None,
    fao_chunks: list[dict[str, Any]],
) -> dict[str, Any]:
    """Merge soil, weather, diagnostic, and retrieved FAO passages into a single payload."""
    payload = {
        "environmental": {
            "soil": env_data.get("soil", {}),
            "weather": env_data.get("weather", {}),
        },
        "diagnostic": diag_data if diag_data else {"status": "no_image_diagnosis_provided"},
        "fao_guidance": fao_chunks,
    }
    return _sanitize_for_json(payload)


def build_advisory_prompt(context_payload: dict[str, Any], target_language: str) -> list[dict[str, str]]:
    """Construct system prompt and user prompt for Groq LLM advisory generation."""
    language_names = {
        "en": "English",
        "hi": "Hindi (हिंदी)",
        "pt": "Portuguese (Português)",
        "zh": "Mandarin Chinese (中文)",
        "es": "Spanish (Español)",
    }
    lang_name = language_names.get(target_language.lower(), target_language)

    system_prompt = (
        "You are AgriN-AI, an expert multilingual agricultural advisory engine for smallholder farmers. "
        "Your task is to analyze environmental conditions, crop diagnostic records, and official FAO guidelines "
        "to generate a clear, highly practical 7-Day Farmer Action Plan.\n\n"
        "STRICT REQUIREMENTS:\n"
        f"1. Write your response entirely in the requested target language: {lang_name}.\n"
        "2. Provide actionable, step-by-step guidance covering:\n"
        "   - Day 1-2: Immediate Sanitation / Irrigation / Pruning actions.\n"
        "   - Day 3-4: Soil treatment, Fertilization & Fungicide / Pest management.\n"
        "   - Day 5-7: Monitoring & Preventive weather adaptation.\n"
        "3. Use simple, non-technical language tailored to local farmers.\n"
        "4. Include specific recommendations based on the provided weather forecast and soil properties."
    )

    user_prompt = f"Target Language: {lang_name}\n\nContext Payload:\n{context_payload}"

    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]


async def call_groq_llm(messages: list[dict[str, str]]) -> str:
    """Call Groq API using AsyncGroq client."""
    if not settings.groq_api_key:
        # Fallback generator if no Groq API key is configured
        return _generate_fallback_advisory(messages)

    try:
        from groq import AsyncGroq

        client = AsyncGroq(api_key=settings.groq_api_key)
        completion = await client.chat.completions.create(
            model=settings.groq_model,
            messages=messages,
            temperature=0.3,
            max_tokens=1024,
        )
        return completion.choices[0].message.content or ""

    except Exception as e:
        logger.error(f"Groq API error: {e}")
        raise GroqError(f"Failed to generate advisory from Groq API: {str(e)}") from e


def _generate_fallback_advisory(messages: list[dict[str, str]]) -> str:
    """Generate structured fallback advisory when Groq API key is omitted."""
    user_content = messages[1]["content"] if len(messages) > 1 else ""
    return (
        "## 7-Day Farmer Action Plan\n\n"
        "### Day 1-2: Immediate Field Action\n"
        "- Inspect crop foliage for initial disease spots or water stress.\n"
        "- Ensure drip irrigation is active early morning to maintain root hydration.\n\n"
        "### Day 3-4: Soil & Moisture Management\n"
        "- Top-dress soil with balanced organic compost.\n"
        "- Avoid overhead sprinkler irrigation to prevent leaf wetness and fungal spore germination.\n\n"
        "### Day 5-7: Crop Protection & Monitoring\n"
        "- Apply protective bio-fungicide or copper spray if humidity remains high.\n"
        "- Monitor weather updates and inspect leaf undersides for pests."
    )


async def generate_farmer_advisory(
    lat: float,
    long: float,
    env_data: dict[str, Any],
    diag_data: dict[str, Any] | None = None,
    crop: str | None = None,
    language: str = "en",
) -> dict[str, Any]:
    """End-to-end RAG advisory pipeline: retrieve -> merge -> prompt -> LLM generation."""
    # Determine target crop
    target_crop = crop
    disease_name = None
    if diag_data and "predicted_class" in diag_data:
        pred_class = diag_data["predicted_class"]
        if "___" in pred_class:
            parts = pred_class.split("___")
            target_crop = target_crop or parts[0]
            disease_name = parts[1]
        elif "_" in pred_class:
            parts = pred_class.split("_")
            target_crop = target_crop or parts[0]
            disease_name = "_".join(parts[1:])

    target_crop = (target_crop or "general").lower()

    # 1. Retrieve FAO RAG context
    fao_chunks = retrieve_fao_context(crop=target_crop, disease=disease_name, top_k=3)

    # 2. Build merged context payload
    context_payload = build_context_payload(env_data, diag_data, fao_chunks)

    # 3. Construct LLM prompt
    messages = build_advisory_prompt(context_payload, target_language=language)

    # 4. Generate advisory via Groq API
    advisory_text = await call_groq_llm(messages)

    sources = [c["source_doc"] for c in fao_chunks if "source_doc" in c]

    return {
        "crop": target_crop,
        "advisory": advisory_text,
        "language": language,
        "context_payload": context_payload,
        "sources": list(set(sources)),
    }
