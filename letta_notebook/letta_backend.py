"""Optional Letta server integration.

When a Letta server is available, this backend syncs memory with real Letta agents,
giving you server-managed memory, conversations, and the full Letta ecosystem.

Usage:
    from letta_notebook import LettaNotebook

    nb = LettaNotebook('my_notebook.ipynb', backend='letta', letta_url='http://localhost:8283')

Without a Letta server, the default local backend handles everything via filesystem.
"""

from __future__ import annotations

import json
from typing import Any

from .memory import MemoryBlock, MemoryManager, MemoryStore
from .utils import now_iso


class LettaBackend:
    """Sync memory with a Letta server for full ecosystem integration.

    Wraps the local MemoryManager and mirrors changes to/from a Letta agent.
    Falls back gracefully if the server is unreachable.
    """

    def __init__(
        self,
        agent_id: str,
        local_memory: MemoryManager,
        letta_url: str = "http://localhost:8283",
        letta_token: str | None = None,
    ):
        self.agent_id = agent_id
        self.local = local_memory
        self.letta_url = letta_url.rstrip("/")
        self.letta_token = letta_token
        self._client = None
        self._letta_agent_id: str | None = None
        self._available = False

        self._try_connect()

    def _try_connect(self) -> None:
        try:
            from letta_client import Letta
            self._client = Letta(
                base_url=self.letta_url,
                token=self.letta_token or "",
            )
            agents = self._client.agents.list(limit=100)
            for a in agents:
                if a.name == f"notebook-{self.agent_id}":
                    self._letta_agent_id = a.id
                    break
            self._available = True
        except ImportError:
            self._available = False
        except Exception:
            self._available = False

    @property
    def is_connected(self) -> bool:
        return self._available and self._client is not None

    def status(self) -> dict[str, Any]:
        return {
            "connected": self.is_connected,
            "letta_url": self.letta_url,
            "letta_agent_id": self._letta_agent_id,
            "local_agent_id": self.agent_id,
        }

    # ── Sync memory to Letta server ─────────────────────────────

    def push_memory(self) -> str:
        """Push local memory blocks to the Letta server."""
        if not self.is_connected:
            return "Not connected to Letta server."

        private = self.local.load_private()
        if not self._letta_agent_id:
            self._create_letta_agent(private)
            return f"Created Letta agent and pushed {len(private.blocks)} memory blocks."

        try:
            for block in private.blocks:
                self._upsert_letta_block(block)
            return f"Pushed {len(private.blocks)} memory blocks to Letta."
        except Exception as e:
            return f"Push failed: {e}"

    def pull_memory(self) -> str:
        """Pull memory from the Letta server into local storage."""
        if not self.is_connected or not self._letta_agent_id:
            return "Not connected or no Letta agent found."

        try:
            blocks = self._client.agents.blocks.list(agent_id=self._letta_agent_id)
            store = self.local.load_private()
            for b in blocks:
                store.upsert(b.label, b.value, updated_by="letta-server")
            self.local.save_private(store)
            return f"Pulled {len(blocks)} memory blocks from Letta."
        except Exception as e:
            return f"Pull failed: {e}"

    def sync(self) -> str:
        """Bidirectional sync — push local changes, pull server changes."""
        results = []
        results.append(self.push_memory())
        results.append(self.pull_memory())
        return " | ".join(results)

    # ── Internal helpers ────────────────────────────────────────

    def _create_letta_agent(self, memory: MemoryStore) -> None:
        if not self._client:
            return
        try:
            memory_blocks = [
                {"label": b.label, "value": b.value}
                for b in memory.blocks
            ]
            agent = self._client.agents.create(
                name=f"notebook-{self.agent_id}",
                memory_blocks=memory_blocks,
                model="letta/letta-free",
                embedding="letta/letta-free",
            )
            self._letta_agent_id = agent.id
        except Exception:
            pass

    def _upsert_letta_block(self, block: MemoryBlock) -> None:
        if not self._client or not self._letta_agent_id:
            return
        try:
            existing = self._client.agents.blocks.list(agent_id=self._letta_agent_id)
            for b in existing:
                if b.label == block.label:
                    self._client.agents.blocks.update(
                        agent_id=self._letta_agent_id,
                        block_id=b.id,
                        value=block.value,
                    )
                    return
            self._client.agents.blocks.create(
                agent_id=self._letta_agent_id,
                label=block.label,
                value=block.value,
            )
        except Exception:
            pass
