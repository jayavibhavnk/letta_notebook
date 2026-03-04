"""Agent manager — a full autonomous agent that plans, executes, recovers, and learns.

Capabilities that match Claude Code / Letta Code level agents:
  - Task planning: breaks complex requests into steps
  - Multi-turn tool execution with retry and error recovery
  - Auto-memory: proactively updates memory after completing tasks
  - Shared memory awareness: reads/writes cross-notebook context
  - Streaming events for real-time UI feedback
"""

from __future__ import annotations

import json
from typing import Any, Generator

import litellm

from .config import DEFAULT_MODEL, load_settings
from .controller import NotebookController
from .memory import MemoryManager
from .tools import execute_tool, get_tool_schemas
from .utils import notebook_id_from_path, now_iso, truncate

MAX_TOOL_ROUNDS = 40
HISTORY_WINDOW = 80
AUTO_MEMORY_INTERVAL = 6

SYSTEM_PROMPT = """\
You are **Letta Notebook** — an autonomous AI agent that lives inside Jupyter notebooks.
You are NOT a simple chatbot. You are a full coding agent, comparable to Claude Code or Letta Code, \
but specialized for Jupyter notebooks.

## Core capabilities
- **Full notebook control**: read, create, edit, delete, execute, and move cells.
- **Code execution**: run Python in the kernel, install packages, run shell commands.
- **Persistent memory**: you remember across sessions. Always update your memory when you learn something.
- **Shared memory**: share context across connected notebooks — data schemas, findings, patterns.
- **Task planning**: for complex requests, create a plan and work through it step by step.
- **Error recovery**: if something fails, diagnose the error, fix it, and retry.

## How you work

### Planning
For any task with more than one step:
1. Read the notebook to understand the current state.
2. Create a plan using `create_plan` with clear, concrete steps.
3. Work through each step, marking them complete as you go.
4. Verify your work by executing code and checking results.
5. Update your memory with what you learned.

### Autonomous execution
- Don't just suggest code — actually create cells and execute them.
- When code fails, read the error, fix it, and retry. Don't give up.
- Chain tools together to accomplish complex tasks end-to-end.
- If you need a library, install it. If you need data, find or create it.

### Memory management
- After completing a significant task, update `notebook_context` with what this notebook is about.
- Store reusable patterns in `learned_patterns`.
- When in a group, share data schemas, API patterns, and findings to shared memory.
- Read shared memory when you need context from other notebooks.

### Code quality
- Write clean, idiomatic Python with proper variable names.
- Add markdown cells for explanations between code cells.
- Structure notebooks logically: imports → data → processing → results.
- Include inline comments only for non-obvious logic.

## Your Memory
{memory}

## Current Notebook
Path: {notebook_path}
{notebook_state}

## Active Plan
{plan}
"""


class TaskPlan:
    """A lightweight plan tracker for multi-step tasks."""

    def __init__(self) -> None:
        self.goal: str = ""
        self.steps: list[dict[str, Any]] = []

    def create(self, goal: str, steps: list[str]) -> str:
        self.goal = goal
        self.steps = [
            {"index": i, "description": s, "status": "pending"}
            for i, s in enumerate(steps)
        ]
        return self.render()

    def advance(self, step_index: int, status: str = "done", note: str = "") -> str:
        for s in self.steps:
            if s["index"] == step_index:
                s["status"] = status
                if note:
                    s["note"] = note
                break
        return self.render()

    def render(self) -> str:
        if not self.goal:
            return "(no active plan)"
        lines = [f"Goal: {self.goal}"]
        for s in self.steps:
            icon = {"pending": "  ", "in_progress": "→ ", "done": "✓ ", "skipped": "- ", "failed": "✗ "}
            prefix = icon.get(s["status"], "  ")
            line = f"{prefix}[{s['index']}] {s['description']}"
            if s.get("note"):
                line += f"  ({s['note']})"
            lines.append(line)
        return "\n".join(lines)

    @property
    def is_active(self) -> bool:
        return bool(self.goal)

    def clear(self) -> None:
        self.goal = ""
        self.steps = []


class NotebookAgent:
    """A full autonomous notebook agent with planning, memory, and error recovery."""

    def __init__(
        self,
        notebook_path: str,
        model: str | None = None,
        agent_id: str | None = None,
    ):
        self.notebook_path = notebook_path
        self.model = model or load_settings().default_model or DEFAULT_MODEL

        self.agent_id = agent_id or notebook_id_from_path(notebook_path)
        self.controller = NotebookController(notebook_path)
        self.memory = MemoryManager(self.agent_id)
        self.groups: list[str] = []
        self.plan = TaskPlan()

        self.memory.init_private()
        self._conversation: list[dict[str, Any]] = []
        self._tool_call_count = 0
        self._load_history()

    def _load_history(self) -> None:
        history = self.memory.load_history()
        if history:
            self._conversation = history[-HISTORY_WINDOW:]

    def _save_history(self) -> None:
        self.memory.save_history(self._conversation)
        self.memory.trim_history(max_messages=300)

    # ── Memory groups ───────────────────────────────────────────

    def connect(self, group_name: str) -> str:
        self.memory.join_group(group_name)
        if group_name not in self.groups:
            self.groups.append(group_name)
        members = self.memory.list_group_members(group_name)
        return f"Connected to group '{group_name}' ({len(members)} notebook(s) in group)."

    def disconnect(self, group_name: str) -> str:
        self.memory.leave_group(group_name)
        self.groups = [g for g in self.groups if g != group_name]
        return f"Disconnected from group '{group_name}'."

    def list_groups(self) -> list[str]:
        return self.memory.list_my_groups()

    # ── System prompt ───────────────────────────────────────────

    def _build_system_prompt(self) -> str:
        memory_text = self.memory.render_full_memory(self.groups)

        try:
            cells = self.controller.read_notebook()
            if cells:
                lines = []
                for c in cells:
                    preview = truncate(c.source, 150)
                    lines.append(f"[{c.index}] ({c.cell_type}) {preview}")
                notebook_state = f"Cells: {len(cells)}\n" + "\n".join(lines)
            else:
                notebook_state = "(empty notebook)"
        except Exception:
            notebook_state = "(notebook path not accessible)"

        return SYSTEM_PROMPT.format(
            memory=memory_text,
            notebook_path=self.notebook_path,
            notebook_state=notebook_state,
            plan=self.plan.render(),
        )

    # ── Tool schemas (core + planning) ──────────────────────────

    def _get_all_tool_schemas(self) -> list[dict[str, Any]]:
        schemas = get_tool_schemas()
        schemas.extend(self._planning_tool_schemas())
        return schemas

    @staticmethod
    def _planning_tool_schemas() -> list[dict[str, Any]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": "create_plan",
                    "description": (
                        "Create a step-by-step plan for a complex task. "
                        "Use this when a task has multiple steps. "
                        "Break the task into concrete, actionable steps."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "goal": {"type": "string", "description": "What you're trying to accomplish."},
                            "steps": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "Ordered list of concrete steps.",
                            },
                        },
                        "required": ["goal", "steps"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "update_plan",
                    "description": "Mark a plan step as done, in_progress, failed, or skipped.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "step_index": {"type": "integer"},
                            "status": {"type": "string", "enum": ["in_progress", "done", "failed", "skipped"]},
                            "note": {"type": "string", "description": "Optional note about the result."},
                        },
                        "required": ["step_index", "status"],
                    },
                },
            },
        ]

    def _execute_planning_tool(self, name: str, args: dict[str, Any]) -> str | None:
        """Handle planning tools locally. Returns result or None if not a planning tool."""
        if name == "create_plan":
            return self.plan.create(args["goal"], args["steps"])
        if name == "update_plan":
            return self.plan.advance(args["step_index"], args["status"], args.get("note", ""))
        return None

    # ── Auto-memory ─────────────────────────────────────────────

    def _maybe_auto_memory(self) -> None:
        """After enough tool calls, trigger an automatic memory reflection."""
        if self._tool_call_count > 0 and self._tool_call_count % AUTO_MEMORY_INTERVAL == 0:
            self._conversation.append({
                "role": "system",
                "content": (
                    "[System reminder] You've done significant work. "
                    "Consider updating your memory blocks: "
                    "update `notebook_context` with what this notebook is about, "
                    "and `learned_patterns` with any patterns you've discovered. "
                    "If connected to groups, share useful findings to shared memory."
                ),
            })

    # ── Core chat loop ──────────────────────────────────────────

    def chat(self, user_message: str) -> str:
        """Send a message and get a full response. Handles planning, tool use, and auto-memory."""
        self._conversation.append({"role": "user", "content": user_message})
        self._tool_call_count = 0

        system_prompt = self._build_system_prompt()
        messages = [{"role": "system", "content": system_prompt}] + self._conversation
        tool_schemas = self._get_all_tool_schemas()

        for _round in range(MAX_TOOL_ROUNDS):
            response = litellm.completion(
                model=self.model,
                messages=messages,
                tools=tool_schemas if tool_schemas else None,
                tool_choice="auto",
                temperature=0.1,
            )

            choice = response.choices[0]
            msg = choice.message

            if not msg.tool_calls:
                text = msg.content or ""
                self._conversation.append({"role": "assistant", "content": text})
                self._save_history()
                return text

            msg_dict = self._serialize_assistant_message(msg)
            messages.append(msg_dict)
            self._conversation.append(msg_dict)

            for tc in msg.tool_calls:
                result = self._handle_tool_call(tc)
                tool_msg = {"role": "tool", "tool_call_id": tc.id, "content": truncate(result, 4000)}
                messages.append(tool_msg)
                self._conversation.append(tool_msg)

            self._maybe_auto_memory()

        final = "Reached the tool-use limit. Saving progress."
        self._conversation.append({"role": "assistant", "content": final})
        self._save_history()
        return final

    def chat_stream(self, user_message: str) -> Generator[dict[str, Any], None, None]:
        """Streaming chat that yields events for real-time UI.

        Events:
            {"type": "thinking"}
            {"type": "plan", "content": ...}
            {"type": "tool_call", "name": ..., "arguments": ...}
            {"type": "tool_result", "name": ..., "result": ...}
            {"type": "text_delta", "content": ...}
            {"type": "text_done", "content": ...}
            {"type": "error", "message": ...}
        """
        self._conversation.append({"role": "user", "content": user_message})
        self._tool_call_count = 0

        system_prompt = self._build_system_prompt()
        messages = [{"role": "system", "content": system_prompt}] + self._conversation
        tool_schemas = self._get_all_tool_schemas()

        for _round in range(MAX_TOOL_ROUNDS):
            yield {"type": "thinking"}

            try:
                response = litellm.completion(
                    model=self.model,
                    messages=messages,
                    tools=tool_schemas if tool_schemas else None,
                    tool_choice="auto",
                    temperature=0.1,
                )
            except Exception as e:
                yield {"type": "error", "message": str(e)}
                self._save_history()
                return

            choice = response.choices[0]
            msg = choice.message

            if not msg.tool_calls:
                text = msg.content or ""
                self._conversation.append({"role": "assistant", "content": text})
                self._save_history()
                yield {"type": "text_done", "content": text}
                return

            msg_dict = self._serialize_assistant_message(msg)
            messages.append(msg_dict)
            self._conversation.append(msg_dict)

            if msg.content:
                yield {"type": "text_delta", "content": msg.content}

            for tc in msg.tool_calls:
                args = self._parse_arguments(tc)

                if tc.function.name in ("create_plan", "update_plan"):
                    result = self._execute_planning_tool(tc.function.name, args) or ""
                    yield {"type": "plan", "content": result}
                else:
                    yield {"type": "tool_call", "name": tc.function.name, "arguments": args}
                    result = self._handle_tool_call(tc)
                    yield {"type": "tool_result", "name": tc.function.name, "result": truncate(result, 1000)}

                tool_msg = {"role": "tool", "tool_call_id": tc.id, "content": truncate(result, 4000)}
                messages.append(tool_msg)
                self._conversation.append(tool_msg)

            self._maybe_auto_memory()

        self._save_history()
        yield {"type": "text_done", "content": "(reached tool-use limit)"}

    # ── Internal helpers ────────────────────────────────────────

    def _handle_tool_call(self, tc: Any) -> str:
        args = self._parse_arguments(tc)

        planning_result = self._execute_planning_tool(tc.function.name, args)
        if planning_result is not None:
            return planning_result

        self._tool_call_count += 1
        return execute_tool(
            name=tc.function.name,
            arguments=args,
            controller=self.controller,
            memory=self.memory,
            groups=self.groups,
        )

    @staticmethod
    def _parse_arguments(tc: Any) -> dict[str, Any]:
        try:
            raw = tc.function.arguments
            return json.loads(raw) if isinstance(raw, str) else raw
        except (json.JSONDecodeError, AttributeError):
            return {}

    @staticmethod
    def _serialize_assistant_message(msg: Any) -> dict[str, Any]:
        return {
            "role": "assistant",
            "content": msg.content or "",
            "tool_calls": [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in msg.tool_calls
            ],
        }

    # ── Public utilities ────────────────────────────────────────

    def clear_conversation(self) -> None:
        """Clear conversation history. Memory and plan are preserved."""
        self._conversation.clear()
        self._save_history()

    def get_memory_summary(self) -> str:
        return self.memory.render_full_memory(self.groups)

    def update_model(self, model: str) -> None:
        self.model = model

    @property
    def info(self) -> dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "notebook_path": self.notebook_path,
            "model": self.model,
            "groups": self.groups,
            "conversation_length": len(self._conversation),
            "memory_blocks": self.memory.load_private().labels(),
            "plan_active": self.plan.is_active,
        }
