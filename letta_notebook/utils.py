from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path


def notebook_id_from_path(notebook_path: str) -> str:
    """Deterministic short ID from a notebook's absolute path."""
    abs_path = str(Path(notebook_path).resolve())
    return hashlib.sha256(abs_path.encode()).hexdigest()[:16]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def truncate(text: str, max_len: int = 500) -> str:
    if len(text) <= max_len:
        return text
    return text[: max_len - 3] + "..."


def detect_notebook_path() -> str | None:
    """Best-effort detection of the current notebook's file path."""
    try:
        import ipynbname
        return str(ipynbname.path())
    except Exception:
        pass

    try:
        from IPython import get_ipython
        ip = get_ipython()
        if ip and hasattr(ip, "kernel"):
            conn_file = ip.kernel.config.get("IPKernelApp", {}).get("connection_file", "")
            if conn_file:
                kernel_id = Path(conn_file).stem.replace("kernel-", "")
                import urllib.request, json
                resp = urllib.request.urlopen("http://localhost:8888/api/sessions")
                sessions = json.loads(resp.read())
                for s in sessions:
                    if s.get("kernel", {}).get("id") == kernel_id:
                        return s["notebook"]["path"]
    except Exception:
        pass

    return None


def strip_ansi(text: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*m", "", text)
