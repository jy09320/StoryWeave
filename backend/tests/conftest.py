"""Shared test fixtures for story-weave backend tests."""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure backend app is importable
_backend_root = Path(__file__).resolve().parent.parent
if str(_backend_root) not in sys.path:
    sys.path.insert(0, str(_backend_root))
