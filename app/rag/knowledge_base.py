"""FAISS-based RAG knowledge base for the e-commerce support agent."""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    pass


def _load_markdown_docs(docs_dir: str) -> list:
    """Load all Markdown files from docs_dir as LangChain Documents."""
    try:
        from langchain.schema import Document
    except Exception:  # pragma: no cover - provide a lightweight fallback
        from dataclasses import dataclass

        @dataclass
        class Document:
            page_content: str
            metadata: dict

    docs_path = Path(docs_dir)
    documents: list[Document] = []

    for md_file in sorted(docs_path.glob("*.md")):
        raw = md_file.read_text(encoding="utf-8")

        # Parse YAML frontmatter if present
        metadata: dict[str, Any] = {"source": str(md_file)}
        content = raw

        if raw.startswith("---"):
            try:
                import yaml

                parts = raw.split("---", 2)
                if len(parts) >= 3:
                    fm = yaml.safe_load(parts[1]) or {}
                    metadata.update(fm)
                    content = parts[2].strip()
            except Exception:
                pass  # Fallback: use raw content

        documents.append(Document(page_content=content, metadata=metadata))

    return documents


def build_knowledge_base(docs_dir: str | None = None):
    """Build and return a FAISS vector store from the documents directory.

    Logs completion event to audit logger.
    """
    from langchain.text_splitter import RecursiveCharacterTextSplitter
    from langchain_community.vectorstores import FAISS
    from langchain_openai import OpenAIEmbeddings

    from app.observability.audit_logger import get_audit_logger

    logger = get_audit_logger()

    dir_path = docs_dir or os.getenv("DOCS_DIR", "app/rag/documents")
    chunk_size = int(os.getenv("CHUNK_SIZE", "500"))
    chunk_overlap = int(os.getenv("CHUNK_OVERLAP", "50"))

    start = time.time()

    raw_docs = _load_markdown_docs(dir_path)

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    chunks = splitter.split_documents(raw_docs)

    embedding_model = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")
    embeddings = OpenAIEmbeddings(model=embedding_model)

    vector_store = FAISS.from_documents(chunks, embeddings)

    elapsed_ms = (time.time() - start) * 1000
    logger.info(
        "knowledge_base_indexed",
        doc_count=len(chunks),
        elapsed_ms=round(elapsed_ms, 2),
        source_files=len(raw_docs),
    )

    return vector_store


def retrieve(vector_store, query: str, top_k: int | None = None) -> list[dict[str, Any]]:
    """Retrieve top-k documents most relevant to query.

    Returns list of {doc_id, content, score} dicts.
    Idempotent: same query produces same ranked results.
    """
    k = top_k if top_k is not None else int(os.getenv("RAG_TOP_K", "3"))

    results = vector_store.similarity_search_with_score(query, k=k)

    return [
        {
            "doc_id": doc.metadata.get("doc_id", doc.metadata.get("source", f"doc_{i}")),
            "content": doc.page_content,
            "score": float(score),
            "title": doc.metadata.get("title", ""),
            "category": doc.metadata.get("category", ""),
        }
        for i, (doc, score) in enumerate(results)
    ]
