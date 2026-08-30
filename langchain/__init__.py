"""Local shim package that delegates to the installed `langchain` package while
providing a local `schema` submodule for tests that expect `langchain.schema`.

This module temporarily removes the project root from `sys.path` to import the
real installed `langchain` package, then copies its attributes into this
package's namespace so other submodules continue to work.
"""
from __future__ import annotations

import importlib
import sys
import os

_pkg_dir = os.path.dirname(__file__)
_proj_root = os.path.abspath(os.getcwd())

# Temporarily remove project root so we can import the real installed package
_removed = False
if _proj_root in sys.path:
    try:
        sys.path.remove(_proj_root)
        _removed = True
    except ValueError:
        _removed = False

try:
    _real = importlib.import_module("langchain")
    for k, v in _real.__dict__.items():
        if k.startswith("__"):
            continue
        # Avoid overwriting if we define local compat modules
        if k in globals():
            continue
        globals()[k] = v
except Exception:
    # Best-effort: if installed langchain not available, continue with minimal shim
    pass
finally:
    if _removed:
        sys.path.insert(0, _proj_root)
