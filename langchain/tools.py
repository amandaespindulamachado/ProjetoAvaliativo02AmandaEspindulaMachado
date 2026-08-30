"""Minimal shim for `langchain.tools.BaseTool` used in tests.

This provides a lightweight BaseTool compatible with the project's usage (sync/async _run/_arun).
"""
from __future__ import annotations

from typing import Any


class BaseTool:
    name: str = "base_tool"
    description: str = "Base tool"
    args_schema = None

    def run(self, *args: Any, **kwargs: Any) -> Any:
        return self._run(*args, **kwargs)

    async def arun(self, *args: Any, **kwargs: Any) -> Any:
        return await self._arun(*args, **kwargs)

    # Default implementations expect subclasses to override these
    def _run(self, *args: Any, **kwargs: Any) -> Any:  # pragma: no cover - shim
        raise NotImplementedError()

    async def _arun(self, *args: Any, **kwargs: Any) -> Any:  # pragma: no cover - shim
        raise NotImplementedError()
