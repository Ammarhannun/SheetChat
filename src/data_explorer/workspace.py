"""Storage selection for trusted local use or isolated browser-session histories."""

import re
from pathlib import Path

from data_explorer.errors import StorageError


def storage_root(base: Path, mode: str, session_id: str) -> Path:
    """A session ID is generated server-side, never accepted from a URL or upload."""
    if mode == "local":
        return base.expanduser().resolve()
    if mode != "session":
        raise StorageError("Set DATA_EXPLORER_STORAGE_MODE to local or session, then restart.")
    if not re.fullmatch(r"[a-f0-9]{32}", session_id):
        raise StorageError("The storage session identifier is invalid. Start a new session.")
    return base.expanduser().resolve() / "sessions" / session_id
