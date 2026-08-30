"""FastAPI application entrypoint with lifespan initialization."""
from __future__ import annotations

import os
import sys
from contextlib import asynccontextmanager

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI

from app.api.routers import approvals, health, tickets, webhooks
from app.observability.audit_logger import init_audit_logger
from app.observability.tracer import init_tracer


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize all components before serving requests."""
    # ── 1. Observability (must succeed or abort) ──────────────────────────────
    try:
        audit_logger = init_audit_logger()
        init_tracer()
    except Exception as exc:
        print(f"FATAL: Observability initialization failed: {exc}", file=sys.stderr)
        sys.exit(1)

    # ── 2. Checkpointer ───────────────────────────────────────────────────────
    try:
        from app.checkpointer.sqlite_checkpointer import get_checkpointer
        checkpointer = get_checkpointer()
        app.state.checkpointer = checkpointer
    except Exception as exc:
        audit_logger.error(f"Checkpointer initialization failed: {exc}")
        checkpointer = None
        app.state.checkpointer = None

    # ── 3. Knowledge Base / RAG ───────────────────────────────────────────────
    try:
        from app.rag.knowledge_base import build_knowledge_base
        from app.agent.nodes.rag_retriever import set_vector_store

        docs_dir = os.getenv("DOCS_DIR", "app/rag/documents")
        vector_store = build_knowledge_base(docs_dir)
        app.state.vector_store = vector_store
        set_vector_store(vector_store)
    except Exception as exc:
        audit_logger.error(f"Knowledge base initialization failed (continuing without RAG): {exc}")
        app.state.vector_store = None

    # ── 4. Prompts ────────────────────────────────────────────────────────────
    try:
        from app.agent.prompt_loader import load_all_prompts
        templates = load_all_prompts()
        app.state.templates = templates
    except SystemExit:
        # load_all_prompts calls sys.exit(1) on failure
        raise
    except Exception as exc:
        print(f"FATAL: Prompt loading failed: {exc}", file=sys.stderr)
        sys.exit(1)

    # ── 5. LangGraph ──────────────────────────────────────────────────────────
    try:
        from app.agent.graph import build_graph
        graph = build_graph(checkpointer)
        app.state.graph = graph
        audit_logger.info("Agent graph initialized successfully")
    except Exception as exc:
        print(f"FATAL: Graph initialization failed: {exc}", file=sys.stderr)
        sys.exit(1)

    audit_logger.info("Application startup complete — ready to serve tickets")

    yield  # ── Application running ───────────────────────────────────────────

    audit_logger.info("Application shutdown")


app = FastAPI(
    title="Agente de Suporte Técnico — E-commerce",
    description="Sistema agêntico de suporte ao cliente com LangGraph, RAG e aprovação humana.",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(health.router)
app.include_router(tickets.router)
app.include_router(approvals.router)
app.include_router(webhooks.router)
