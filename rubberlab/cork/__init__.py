"""Elastic-cork research: sourced evidence and an append-only experiment ledger."""

import os

from rubberlab.domain.errors import RubberlabError


def enabled() -> bool:
    return os.environ.get("RUBBERLAB_ENABLE_CORK", "0").strip() == "1"


def require_enabled() -> None:
    if not enabled():
        raise RubberlabError("CORK_DISABLED", "Set RUBBERLAB_ENABLE_CORK=1 to use the cork ledger")
