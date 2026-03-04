"""Memory system — per-notebook private memory and cross-notebook shared memory groups.

Architecture
────────────
~/.letta_notebook/
├── agents/{agent_id}/
│   ├── memory.json          # private memory blocks
│   └── history.json         # conversation history (rolling window)
└── groups/{group_name}/
    ├── shared_memory.json   # shared memory blocks (all members read/write)
    └── members.json         # which agent_ids belong to this group
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from filelock import FileLock
from pydantic import BaseModel, Field

from .config import get_agent_dir, get_group_dir
from .utils import now_iso


class MemoryBlock(BaseModel):
    label: str
    value: str
    updated_at: str = ""
    updated_by: str = ""

    def render(self) -> str:
        return f"[{self.label}]\n{self.value}"


class MemoryStore(BaseModel):
    """Container for a set of memory blocks."""
    blocks: list[MemoryBlock] = Field(default_factory=list)

    def get(self, label: str) -> MemoryBlock | None:
        return next((b for b in self.blocks if b.label == label), None)

    def upsert(self, label: str, value: str, updated_by: str = "") -> None:
        existing = self.get(label)
        if existing:
            existing.value = value
            existing.updated_at = now_iso()
            existing.updated_by = updated_by
        else:
            self.blocks.append(MemoryBlock(
                label=label, value=value,
                updated_at=now_iso(), updated_by=updated_by,
            ))

    def remove(self, label: str) -> bool:
        before = len(self.blocks)
        self.blocks = [b for b in self.blocks if b.label != label]
        return len(self.blocks) < before

    def render_all(self) -> str:
        if not self.blocks:
            return "(empty)"
        return "\n\n".join(b.render() for b in self.blocks)

    def labels(self) -> list[str]:
        return [b.label for b in self.blocks]


# ── Default memory blocks for a fresh agent ────────────────────────

DEFAULT_PRIVATE_BLOCKS = [
    MemoryBlock(
        label="persona",
        value=(
            "I am a Jupyter Notebook assistant powered by Letta. "
            "I help users write, execute, and organize code in their notebooks. "
            "I remember context across sessions and can share knowledge with connected notebooks."
        ),
    ),
    MemoryBlock(
        label="notebook_context",
        value="(No context yet — will be populated as I learn about this notebook.)",
    ),
    MemoryBlock(
        label="learned_patterns",
        value="(No patterns learned yet.)",
    ),
]

DEFAULT_SHARED_BLOCKS = [
    MemoryBlock(
        label="project_context",
        value="(No shared project context yet.)",
    ),
    MemoryBlock(
        label="shared_knowledge",
        value="(No shared knowledge yet.)",
    ),
    MemoryBlock(
        label="data_schemas",
        value="(No shared data schemas yet.)",
    ),
]


# ── File-backed memory persistence ─────────────────────────────────

def _json_path(directory: Path, filename: str) -> Path:
    return directory / filename


def _lock_path(json_path: Path) -> Path:
    return json_path.with_suffix(".lock")


def _load_store(json_path: Path) -> MemoryStore:
    if json_path.exists():
        data = json.loads(json_path.read_text())
        return MemoryStore(**data)
    return MemoryStore()


def _save_store(json_path: Path, store: MemoryStore) -> None:
    lock = FileLock(_lock_path(json_path), timeout=5)
    with lock:
        json_path.write_text(json.dumps(store.model_dump(), indent=2))


# ── Memory Manager ─────────────────────────────────────────────────

class MemoryManager:
    """Manages private per-notebook memory and shared group memory.

    Private memory lives in ~/.letta_notebook/agents/{agent_id}/memory.json.
    Shared memory lives in ~/.letta_notebook/groups/{group}/shared_memory.json.
    Any notebook agent in a group can read and write to shared memory.
    """

    def __init__(self, agent_id: str):
        self.agent_id = agent_id
        self._agent_dir = get_agent_dir(agent_id)

    # ── Private memory ──────────────────────────────────────────

    def _private_path(self) -> Path:
        return _json_path(self._agent_dir, "memory.json")

    def load_private(self) -> MemoryStore:
        return _load_store(self._private_path())

    def save_private(self, store: MemoryStore) -> None:
        _save_store(self._private_path(), store)

    def init_private(self) -> MemoryStore:
        """Create default private memory if none exists."""
        path = self._private_path()
        if path.exists():
            return self.load_private()
        store = MemoryStore(blocks=[b.model_copy() for b in DEFAULT_PRIVATE_BLOCKS])
        self.save_private(store)
        return store

    def update_private(self, label: str, value: str) -> None:
        store = self.load_private()
        store.upsert(label, value, updated_by=self.agent_id)
        self.save_private(store)

    def get_private_block(self, label: str) -> MemoryBlock | None:
        return self.load_private().get(label)

    # ── Shared group memory ─────────────────────────────────────

    @staticmethod
    def _shared_path(group_name: str) -> Path:
        return _json_path(get_group_dir(group_name), "shared_memory.json")

    @staticmethod
    def _members_path(group_name: str) -> Path:
        return _json_path(get_group_dir(group_name), "members.json")

    def join_group(self, group_name: str) -> None:
        """Add this agent to a memory group."""
        members_path = self._members_path(group_name)
        lock = FileLock(_lock_path(members_path), timeout=5)
        with lock:
            members: list[str] = []
            if members_path.exists():
                members = json.loads(members_path.read_text())
            if self.agent_id not in members:
                members.append(self.agent_id)
            members_path.write_text(json.dumps(members, indent=2))

        shared_path = self._shared_path(group_name)
        if not shared_path.exists():
            store = MemoryStore(blocks=[b.model_copy() for b in DEFAULT_SHARED_BLOCKS])
            _save_store(shared_path, store)

    def leave_group(self, group_name: str) -> None:
        members_path = self._members_path(group_name)
        if not members_path.exists():
            return
        lock = FileLock(_lock_path(members_path), timeout=5)
        with lock:
            members = json.loads(members_path.read_text())
            members = [m for m in members if m != self.agent_id]
            members_path.write_text(json.dumps(members, indent=2))

    def load_shared(self, group_name: str) -> MemoryStore:
        return _load_store(self._shared_path(group_name))

    def save_shared(self, group_name: str, store: MemoryStore) -> None:
        _save_store(self._shared_path(group_name), store)

    def update_shared(self, group_name: str, label: str, value: str) -> None:
        store = self.load_shared(group_name)
        store.upsert(label, value, updated_by=self.agent_id)
        self.save_shared(group_name, store)

    def get_shared_block(self, group_name: str, label: str) -> MemoryBlock | None:
        return self.load_shared(group_name).get(label)

    def list_group_members(self, group_name: str) -> list[str]:
        members_path = self._members_path(group_name)
        if not members_path.exists():
            return []
        return json.loads(members_path.read_text())

    def list_my_groups(self) -> list[str]:
        """Return all groups this agent belongs to."""
        groups: list[str] = []
        groups_root = get_group_dir("__probe__").parent
        if not groups_root.exists():
            return groups
        for d in groups_root.iterdir():
            if d.is_dir() and d.name != "__probe__":
                members_path = d / "members.json"
                if members_path.exists():
                    members = json.loads(members_path.read_text())
                    if self.agent_id in members:
                        groups.append(d.name)
        return groups

    # ── Combined memory rendering (for system prompt) ───────────

    def render_full_memory(self, groups: list[str] | None = None) -> str:
        """Render private + shared memory for injection into the system prompt."""
        sections: list[str] = []

        private = self.load_private()
        sections.append("## Private Memory (this notebook only)")
        sections.append(private.render_all())

        target_groups = groups or self.list_my_groups()
        for group in target_groups:
            shared = self.load_shared(group)
            members = self.list_group_members(group)
            sections.append(f"\n## Shared Memory — group: {group} ({len(members)} notebooks)")
            sections.append(shared.render_all())

        return "\n\n".join(sections)

    # ── Conversation history ────────────────────────────────────

    def _history_path(self) -> Path:
        return _json_path(self._agent_dir, "history.json")

    def load_history(self) -> list[dict[str, Any]]:
        path = self._history_path()
        if path.exists():
            return json.loads(path.read_text())
        return []

    def save_history(self, messages: list[dict[str, Any]]) -> None:
        _json_path_ = self._history_path()
        _save_store_raw(_json_path_, messages)

    def append_history(self, message: dict[str, Any]) -> None:
        history = self.load_history()
        history.append(message)
        self.save_history(history)

    def trim_history(self, max_messages: int = 100) -> None:
        history = self.load_history()
        if len(history) > max_messages:
            self.save_history(history[-max_messages:])


def _save_store_raw(path: Path, data: Any) -> None:
    lock = FileLock(path.with_suffix(".lock"), timeout=5)
    with lock:
        path.write_text(json.dumps(data, indent=2))
