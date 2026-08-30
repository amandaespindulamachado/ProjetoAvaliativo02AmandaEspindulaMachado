from __future__ import annotations

from dataclasses import dataclass
from typing import Any

@dataclass
class Document:
    page_content: str
    metadata: dict[str, Any]
