"""Unit tests for RAG knowledge base — idempotency and fallback."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


class TestKnowledgeBaseDocuments:
    def test_documents_directory_exists(self):
        docs_dir = Path("app/rag/documents")
        assert docs_dir.exists(), "Diretório de documentos não encontrado"

    def test_minimum_document_count(self):
        docs_dir = Path("app/rag/documents")
        md_files = list(docs_dir.glob("*.md"))
        assert len(md_files) >= 20, f"Esperado mínimo 20 documentos, encontrado {len(md_files)}"

    def test_documents_have_frontmatter(self):
        docs_dir = Path("app/rag/documents")
        for md_file in list(docs_dir.glob("*.md"))[:5]:
            content = md_file.read_text(encoding="utf-8")
            assert content.startswith("---"), f"{md_file.name} deve ter frontmatter YAML"

    def test_documents_have_doc_id(self):
        import yaml
        docs_dir = Path("app/rag/documents")
        for md_file in list(docs_dir.glob("*.md"))[:5]:
            content = md_file.read_text(encoding="utf-8")
            if content.startswith("---"):
                parts = content.split("---", 2)
                if len(parts) >= 3:
                    fm = yaml.safe_load(parts[1]) or {}
                    assert "doc_id" in fm, f"{md_file.name} deve ter doc_id no frontmatter"


class TestLoadMarkdownDocs:
    def test_loads_docs_from_directory(self):
        from app.rag.knowledge_base import _load_markdown_docs
        docs = _load_markdown_docs("app/rag/documents")
        assert len(docs) >= 20

    def test_docs_have_metadata(self):
        from app.rag.knowledge_base import _load_markdown_docs
        docs = _load_markdown_docs("app/rag/documents")
        for doc in docs[:3]:
            assert doc.page_content  # non-empty content
            assert "source" in doc.metadata


class TestRetrieveIdempotency:
    """Test that retrieve() returns same ranked results for same query."""

    def test_retrieve_idempotent(self):
        """Two consecutive calls with same query return same doc IDs in same order."""
        mock_store = MagicMock()

        # Create stable fake results
        from langchain.schema import Document
        fake_docs = [
            (Document(page_content="cancelamento texto", metadata={"doc_id": "faq_cancel_001"}), 0.1),
            (Document(page_content="pedido texto", metadata={"doc_id": "faq_cancel_002"}), 0.2),
            (Document(page_content="prazo texto", metadata={"doc_id": "politica_cancel"}), 0.3),
        ]
        mock_store.similarity_search_with_score.return_value = fake_docs

        from app.rag.knowledge_base import retrieve

        results1 = retrieve(mock_store, "cancelar pedido", top_k=3)
        results2 = retrieve(mock_store, "cancelar pedido", top_k=3)

        assert [r["doc_id"] for r in results1] == [r["doc_id"] for r in results2]
        assert [r["score"] for r in results1] == [r["score"] for r in results2]

    def test_retrieve_empty_returns_empty_list(self):
        mock_store = MagicMock()
        mock_store.similarity_search_with_score.return_value = []

        from app.rag.knowledge_base import retrieve
        results = retrieve(mock_store, "query sem resultado", top_k=3)
        assert results == []

    def test_retrieve_result_has_required_fields(self):
        from langchain.schema import Document
        mock_store = MagicMock()
        mock_store.similarity_search_with_score.return_value = [
            (Document(page_content="conteúdo", metadata={"doc_id": "doc_001", "title": "Título"}), 0.5)
        ]

        from app.rag.knowledge_base import retrieve
        results = retrieve(mock_store, "query", top_k=1)
        assert len(results) == 1
        assert "doc_id" in results[0]
        assert "content" in results[0]
        assert "score" in results[0]
