"""Letta Notebook — memory-first AI agent for Jupyter notebooks with shared memory.

Quick start:
    from letta_notebook import LettaNotebook

    nb = LettaNotebook('my_notebook.ipynb')
    nb.chat("Create a scatter plot of x vs y")

    nb.connect("my-project")                # share memory across notebooks
    nb.widget()                             # open the chat UI

Letta server sync (optional):
    nb = LettaNotebook('my_notebook.ipynb', backend='letta')
    nb.sync()                               # push/pull memory to Letta server

Magic commands:
    %load_ext letta_notebook
    %letta <message>
    %letta_memory
    %letta_connect <group>
    %letta_widget
"""

from __future__ import annotations

from typing import Any

from .agent import NotebookAgent
from .config import GlobalSettings, load_settings, save_settings
from .memory import MemoryBlock, MemoryManager, MemoryStore
from .utils import detect_notebook_path

__version__ = "0.1.0"
__all__ = [
    "LettaNotebook",
    "NotebookAgent",
    "MemoryManager",
    "MemoryStore",
    "MemoryBlock",
]


class LettaNotebook:
    """High-level interface for using Letta inside a Jupyter notebook.

    Creates (or reconnects to) a persistent agent for the current notebook.
    The agent can plan tasks, execute code, control notebook cells, and
    share memory with other notebooks via groups.

    Args:
        notebook_path: Path to the .ipynb file. Auto-detected if not provided.
        model: LLM model string (e.g. "anthropic/claude-sonnet-4-20250514").
        backend: "local" (default) or "letta" to sync with a Letta server.
        letta_url: Letta server URL (default: http://localhost:8283).
        letta_token: Letta API token (optional).
        auto_widget: If True, display the chat widget on init.
    """

    def __init__(
        self,
        notebook_path: str | None = None,
        model: str | None = None,
        backend: str = "local",
        letta_url: str = "http://localhost:8283",
        letta_token: str | None = None,
        auto_widget: bool = False,
    ):
        resolved_path = notebook_path or detect_notebook_path()
        if not resolved_path:
            raise ValueError(
                "Could not auto-detect notebook path. "
                "Please pass it explicitly: LettaNotebook('my_notebook.ipynb')"
            )

        self._agent = NotebookAgent(
            notebook_path=resolved_path,
            model=model,
        )

        self._letta_backend = None
        if backend == "letta":
            from .letta_backend import LettaBackend
            self._letta_backend = LettaBackend(
                agent_id=self._agent.agent_id,
                local_memory=self._agent.memory,
                letta_url=letta_url,
                letta_token=letta_token,
            )

        from .magics import set_active_agent
        set_active_agent(self._agent)

        if auto_widget:
            self.widget()

    # ── Chat ────────────────────────────────────────────────────

    def chat(self, message: str) -> str:
        """Send a message to the agent and get a response.

        The agent autonomously plans, creates/edits/executes cells,
        reads files, runs shell commands, and updates its memory.
        """
        return self._agent.chat(message)

    def __call__(self, message: str) -> str:
        return self.chat(message)

    # ── Shared memory groups ────────────────────────────────────

    def connect(self, group_name: str) -> str:
        """Connect to a shared memory group.

        All notebooks in a group share memory blocks. When you learn something
        in one notebook, connected notebooks can access that knowledge.
        """
        return self._agent.connect(group_name)

    def disconnect(self, group_name: str) -> str:
        return self._agent.disconnect(group_name)

    def groups(self) -> list[str]:
        return self._agent.list_groups()

    def share(self, label: str, value: str, group: str | None = None) -> None:
        """Share knowledge to connected groups.

        Args:
            label: Category (e.g. "data_schema", "api_notes", "findings").
            value: The content to share.
            group: Specific group, or None for all connected groups.
        """
        targets = [group] if group else self._agent.groups
        for g in targets:
            self._agent.memory.update_shared(g, label, value)

    # ── Memory ──────────────────────────────────────────────────

    def memory(self) -> str:
        """View the agent's full memory (private + shared)."""
        return self._agent.get_memory_summary()

    def remember(self, label: str, value: str) -> None:
        """Manually add to the agent's private memory."""
        self._agent.memory.update_private(label, value)

    # ── Letta server sync ───────────────────────────────────────

    def sync(self) -> str:
        """Sync memory with the Letta server (requires backend='letta')."""
        if not self._letta_backend:
            return "No Letta backend configured. Use LettaNotebook(..., backend='letta')."
        return self._letta_backend.sync()

    def push(self) -> str:
        """Push local memory to the Letta server."""
        if not self._letta_backend:
            return "No Letta backend configured."
        return self._letta_backend.push_memory()

    def pull(self) -> str:
        """Pull memory from the Letta server."""
        if not self._letta_backend:
            return "No Letta backend configured."
        return self._letta_backend.pull_memory()

    @property
    def letta_status(self) -> dict[str, Any]:
        if not self._letta_backend:
            return {"connected": False, "reason": "backend not configured"}
        return self._letta_backend.status()

    # ── Widget ──────────────────────────────────────────────────

    def widget(self) -> None:
        """Open the interactive chat widget."""
        from .widget import LettaChatWidget
        w = LettaChatWidget(self._agent)
        w.display()

    # ── Configuration ───────────────────────────────────────────

    @property
    def model(self) -> str:
        return self._agent.model

    @model.setter
    def model(self, value: str) -> None:
        self._agent.update_model(value)

    @property
    def info(self) -> dict[str, Any]:
        return self._agent.info

    def clear(self) -> None:
        """Clear conversation history. Memory is preserved."""
        self._agent.clear_conversation()

    @property
    def agent(self) -> NotebookAgent:
        return self._agent


def load_ipython_extension(ipython: Any) -> None:
    """Called by %load_ext letta_notebook."""
    from .magics import load_ipython_extension as _load
    _load(ipython)
