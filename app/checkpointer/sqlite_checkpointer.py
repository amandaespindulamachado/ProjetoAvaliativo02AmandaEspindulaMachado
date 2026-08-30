"""SQLite-backed checkpointer for LangGraph session persistence."""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path


def get_checkpointer(db_path: str | None = None):
    """Return a SqliteSaver checkpointer for LangGraph.

    Creates the parent directory if it does not exist.
    """
    from langgraph.checkpoint.sqlite import SqliteSaver

    path = db_path or os.getenv("SQLITE_DB_PATH", "data/checkpoints.db")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    return SqliteSaver(conn)
