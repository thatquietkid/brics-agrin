"""Script to ingest FAO Advisory documents, chunk them, compute embeddings, and seed Qdrant collection."""

import os
import sys
from pathlib import Path
from typing import Any

from fastembed import TextEmbedding
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

# Ensure app package is in path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.config import settings


def parse_crop_and_disease(header: str, content: str) -> tuple[str, str]:
    """Extract crop and disease identifier from header text."""
    header_lower = header.lower()
    content_lower = content.lower()

    crops = [
        "tomato", "potato", "corn", "maize", "grape", "apple",
        "pepper", "squash", "strawberry", "peach", "orange", "blueberry"
    ]
    detected_crop = "general"
    for c in crops:
        if c in header_lower or c in content_lower:
            detected_crop = "corn" if c == "maize" else c
            break

    diseases = [
        "early blight", "late blight", "bacterial spot", "yellow leaf curl",
        "mosaic virus", "common rust", "gray leaf spot", "northern leaf blight",
        "apple scab", "black rot", "cedar apple rust", "powdery mildew",
        "leaf scorch", "esca", "leaf mold", "septoria"
    ]
    detected_disease = "general_maintenance"
    for d in diseases:
        if d in header_lower or d in content_lower:
            detected_disease = d.replace(" ", "_")
            break

    return detected_crop, detected_disease


def chunk_markdown_file(file_path: Path) -> list[dict[str, Any]]:
    """Parse markdown file into structured sections/chunks."""
    text = file_path.read_text(encoding="utf-8")
    lines = text.split("\n")

    chunks: list[dict[str, Any]] = []
    current_title = file_path.stem
    current_header = ""
    current_buffer: list[str] = []

    for line in lines:
        if line.startswith("# "):
            current_title = line.replace("# ", "").strip()
        elif line.startswith("## "):
            if current_buffer:
                content = "\n".join(current_buffer).strip()
                if len(content) > 50:
                    crop, disease = parse_crop_and_disease(current_header, content)
                    chunks.append({
                        "source_doc": file_path.name,
                        "title": current_title,
                        "header": current_header,
                        "crop": crop,
                        "disease": disease,
                        "content": f"[{current_title} - {current_header}]\n{content}",
                    })
                current_buffer = []
            current_header = line.replace("## ", "").strip()
        else:
            current_buffer.append(line)

    if current_buffer:
        content = "\n".join(current_buffer).strip()
        if len(content) > 50:
            crop, disease = parse_crop_and_disease(current_header, content)
            chunks.append({
                "source_doc": file_path.name,
                "title": current_title,
                "header": current_header,
                "crop": crop,
                "disease": disease,
                "content": f"[{current_title} - {current_header}]\n{content}",
            })

    return chunks


def ingest_fao_advisories():
    docs_dir = Path(__file__).parent.parent / "app" / "data" / "fao_advisories"
    if not docs_dir.exists():
        print(f"Error: Directory {docs_dir} does not exist.")
        return

    md_files = list(docs_dir.glob("*.md"))
    print(f"Found {len(md_files)} markdown advisory files in {docs_dir}.")

    all_chunks: list[dict[str, Any]] = []
    for md_file in md_files:
        chunks = chunk_markdown_file(md_file)
        all_chunks.extend(chunks)
        print(f"  Parsed {len(chunks)} chunks from {md_file.name}")

    if not all_chunks:
        print("No chunks extracted.")
        return

    print(f"Total chunks extracted: {len(all_chunks)}")

    print(f"Loading embedding model ({settings.embedding_model})...")
    embedding_model = TextEmbedding(model_name=settings.embedding_model)

    chunk_texts = [c["content"] for c in all_chunks]
    embeddings = list(embedding_model.embed(chunk_texts))
    vector_dim = len(embeddings[0])
    print(f"Generated {len(embeddings)} embeddings. Dimension: {vector_dim}")

    print(f"Connecting to Qdrant at {settings.qdrant_url}...")
    client = QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key or None)

    collection_name = settings.qdrant_collection
    collections = [c.name for c in client.get_collections().collections]
    if collection_name in collections:
        print(f"Re-creating existing collection '{collection_name}'...")
        client.delete_collection(collection_name)

    client.create_collection(
        collection_name=collection_name,
        vectors_config=VectorParams(size=vector_dim, distance=Distance.COSINE),
    )
    print(f"Collection '{collection_name}' created successfully.")

    points = [
        PointStruct(
            id=idx + 1,
            vector=embedding.tolist(),
            payload=chunk,
        )
        for idx, (chunk, embedding) in enumerate(zip(all_chunks, embeddings))
    ]

    client.upsert(collection_name=collection_name, points=points)
    print(f"Successfully ingested {len(points)} points into Qdrant collection '{collection_name}'.")


if __name__ == "__main__":
    ingest_fao_advisories()
