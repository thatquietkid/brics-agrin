import pytest
from pathlib import Path
from scripts.ingest_fao_docs import parse_crop_and_disease, chunk_markdown_file
from app.services.rag_advisory import get_embedding


class TestFAOIngestion:
    def test_parse_crop_and_disease(self):
        crop, disease = parse_crop_and_disease("Tomato Early Blight", "Symptoms concentric target rings")
        assert crop == "tomato"
        assert disease == "early_blight"

        crop, disease = parse_crop_and_disease("Corn Common Rust", "Fungal pustules on corn leaves")
        assert crop == "corn"
        assert disease == "common_rust"

    def test_chunk_markdown_file(self, tmp_path):
        sample_md = tmp_path / "sample_ipm.md"
        sample_md.write_text(
            "# FAO Sample Advisory\n\n"
            "## 1. Tomato Late Blight\n"
            "Tomato late blight is a severe fungal disease caused by Phytophthora infestans. "
            "It thrives under moist weather and cool temperatures.\n\n"
            "## 2. Healthy Maintenance\n"
            "Maintain proper plant spacing and drip irrigation to preserve tomato crop health.",
            encoding="utf-8"
        )

        chunks = chunk_markdown_file(sample_md)
        assert len(chunks) == 2
        assert chunks[0]["crop"] == "tomato"
        assert chunks[0]["disease"] == "late_blight"
        assert "Phytophthora infestans" in chunks[0]["content"]

    def test_get_embedding_dimension(self):
        vec = get_embedding("Tomato disease management")
        assert isinstance(vec, list)
        assert len(vec) == 384
