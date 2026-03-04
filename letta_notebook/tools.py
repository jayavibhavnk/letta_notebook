"""Tool definitions and local execution for the notebook agent.

Each tool is defined as:
  1. A JSON-schema dict (for the LLM's function-calling interface)
  2. A handler function that receives the controller/memory and returns a string result
"""

from __future__ import annotations

import json
import os
import subprocess
import traceback
from typing import Any, Callable

from .controller import NotebookController
from .memory import MemoryManager

# ── Tool registry ───────────────────────────────────────────────────

ToolHandler = Callable[..., str]

_TOOL_SCHEMAS: list[dict[str, Any]] = []
_TOOL_HANDLERS: dict[str, ToolHandler] = {}


def tool(schema: dict[str, Any]):
    """Decorator that registers a tool schema + handler."""
    def decorator(fn: ToolHandler) -> ToolHandler:
        _TOOL_SCHEMAS.append({"type": "function", "function": schema})
        _TOOL_HANDLERS[schema["name"]] = fn
        return fn
    return decorator


def get_tool_schemas() -> list[dict[str, Any]]:
    return list(_TOOL_SCHEMAS)


def execute_tool(
    name: str,
    arguments: dict[str, Any],
    controller: NotebookController,
    memory: MemoryManager,
    groups: list[str],
) -> str:
    handler = _TOOL_HANDLERS.get(name)
    if not handler:
        return f"Unknown tool: {name}"
    try:
        return handler(arguments=arguments, controller=controller, memory=memory, groups=groups)
    except Exception as e:
        return f"Tool error ({name}): {e}\n{traceback.format_exc()}"


# ═══════════════════════════════════════════════════════════════════
#  NOTEBOOK TOOLS
# ═══════════════════════════════════════════════════════════════════

@tool({
    "name": "read_notebook",
    "description": "Read all cells in the current Jupyter notebook. Returns each cell's index, type, source code, and output summary.",
    "parameters": {
        "type": "object",
        "properties": {
            "include_outputs": {
                "type": "boolean",
                "description": "Whether to include cell outputs. Defaults to true.",
            },
        },
        "required": [],
    },
})
def _read_notebook(*, arguments: dict, controller: NotebookController, **_: Any) -> str:
    cells = controller.read_notebook()
    include = arguments.get("include_outputs", True)
    parts: list[str] = []
    for c in cells:
        header = f"[Cell {c.index}] ({c.cell_type})"
        parts.append(f"{header}\n{c.source}")
        if include and c.outputs:
            parts.append("── Output ──\n" + "\n".join(c.outputs[:5]))
    return "\n\n".join(parts) if parts else "(empty notebook)"


@tool({
    "name": "read_cell",
    "description": "Read a specific cell by index.",
    "parameters": {
        "type": "object",
        "properties": {
            "index": {"type": "integer", "description": "Cell index (0-based)."},
        },
        "required": ["index"],
    },
})
def _read_cell(*, arguments: dict, controller: NotebookController, **_: Any) -> str:
    cell = controller.read_cell(arguments["index"])
    result = f"[Cell {cell.index}] ({cell.cell_type})\n{cell.source}"
    if cell.outputs:
        result += "\n── Output ──\n" + "\n".join(cell.outputs[:10])
    return result


@tool({
    "name": "create_cell",
    "description": "Create a new cell in the notebook.",
    "parameters": {
        "type": "object",
        "properties": {
            "source": {"type": "string", "description": "The cell content (code or markdown)."},
            "cell_type": {"type": "string", "enum": ["code", "markdown"], "description": "Cell type. Defaults to 'code'."},
            "index": {"type": "integer", "description": "Position to insert at. Defaults to end of notebook."},
        },
        "required": ["source"],
    },
})
def _create_cell(*, arguments: dict, controller: NotebookController, **_: Any) -> str:
    idx = controller.create_cell(
        source=arguments["source"],
        cell_type=arguments.get("cell_type", "code"),
        index=arguments.get("index"),
    )
    return f"Created {arguments.get('cell_type', 'code')} cell at index {idx}."


@tool({
    "name": "edit_cell",
    "description": "Replace the source of an existing cell.",
    "parameters": {
        "type": "object",
        "properties": {
            "index": {"type": "integer", "description": "Cell index to edit."},
            "source": {"type": "string", "description": "New cell content."},
        },
        "required": ["index", "source"],
    },
})
def _edit_cell(*, arguments: dict, controller: NotebookController, **_: Any) -> str:
    controller.edit_cell(arguments["index"], arguments["source"])
    return f"Edited cell {arguments['index']}."


@tool({
    "name": "delete_cell",
    "description": "Delete a cell from the notebook.",
    "parameters": {
        "type": "object",
        "properties": {
            "index": {"type": "integer", "description": "Cell index to delete."},
        },
        "required": ["index"],
    },
})
def _delete_cell(*, arguments: dict, controller: NotebookController, **_: Any) -> str:
    controller.delete_cell(arguments["index"])
    return f"Deleted cell {arguments['index']}."


@tool({
    "name": "move_cell",
    "description": "Move a cell from one position to another.",
    "parameters": {
        "type": "object",
        "properties": {
            "from_index": {"type": "integer"},
            "to_index": {"type": "integer"},
        },
        "required": ["from_index", "to_index"],
    },
})
def _move_cell(*, arguments: dict, controller: NotebookController, **_: Any) -> str:
    controller.move_cell(arguments["from_index"], arguments["to_index"])
    return f"Moved cell from {arguments['from_index']} to {arguments['to_index']}."


@tool({
    "name": "execute_cell",
    "description": "Execute a cell by index and return its output.",
    "parameters": {
        "type": "object",
        "properties": {
            "index": {"type": "integer", "description": "Cell index to execute."},
        },
        "required": ["index"],
    },
})
def _execute_cell(*, arguments: dict, controller: NotebookController, **_: Any) -> str:
    result = controller.execute_cell_by_index(arguments["index"])
    parts = [f"Success: {result.success}"]
    if result.output:
        parts.append(f"Output:\n{result.output}")
    if result.error:
        parts.append(f"Error:\n{result.error}")
    return "\n".join(parts)


@tool({
    "name": "run_code",
    "description": "Execute arbitrary Python code in the notebook kernel and return the output. Use this for quick computations without creating a cell.",
    "parameters": {
        "type": "object",
        "properties": {
            "code": {"type": "string", "description": "Python code to execute."},
        },
        "required": ["code"],
    },
})
def _run_code(*, arguments: dict, controller: NotebookController, **_: Any) -> str:
    result = controller.execute_code(arguments["code"])
    parts = [f"Success: {result.success}"]
    if result.output:
        parts.append(f"Output:\n{result.output}")
    if result.error:
        parts.append(f"Error:\n{result.error}")
    return "\n".join(parts)


@tool({
    "name": "search_cells",
    "description": "Search for a string across all notebook cells.",
    "parameters": {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Search string."},
        },
        "required": ["query"],
    },
})
def _search_cells(*, arguments: dict, controller: NotebookController, **_: Any) -> str:
    results = controller.search_cells(arguments["query"])
    if not results:
        return "No matches found."
    parts = [f"Found {len(results)} matching cell(s):"]
    for c in results:
        parts.append(f"  [Cell {c.index}] ({c.cell_type}) — {c.source[:120]}")
    return "\n".join(parts)


@tool({
    "name": "get_notebook_info",
    "description": "Get metadata about the current notebook (path, cell count, kernel info).",
    "parameters": {"type": "object", "properties": {}, "required": []},
})
def _get_notebook_info(*, controller: NotebookController, **_: Any) -> str:
    info = controller.get_info()
    return json.dumps(info, indent=2)


# ═══════════════════════════════════════════════════════════════════
#  MEMORY TOOLS
# ═══════════════════════════════════════════════════════════════════

@tool({
    "name": "read_memory",
    "description": "Read your private memory blocks for this notebook.",
    "parameters": {"type": "object", "properties": {}, "required": []},
})
def _read_memory(*, memory: MemoryManager, **_: Any) -> str:
    store = memory.load_private()
    return store.render_all()


@tool({
    "name": "update_memory",
    "description": "Update or create a private memory block. Use this to remember important context about this notebook.",
    "parameters": {
        "type": "object",
        "properties": {
            "label": {"type": "string", "description": "Memory block label (e.g. 'notebook_context', 'learned_patterns', or any custom label)."},
            "value": {"type": "string", "description": "The content to store."},
        },
        "required": ["label", "value"],
    },
})
def _update_memory(*, arguments: dict, memory: MemoryManager, **_: Any) -> str:
    memory.update_private(arguments["label"], arguments["value"])
    return f"Updated private memory block: {arguments['label']}"


@tool({
    "name": "read_shared_memory",
    "description": "Read shared memory from connected notebook groups. This contains knowledge shared by other notebooks.",
    "parameters": {
        "type": "object",
        "properties": {
            "group": {"type": "string", "description": "Group name. If omitted, reads from all connected groups."},
        },
        "required": [],
    },
})
def _read_shared_memory(*, arguments: dict, memory: MemoryManager, groups: list[str], **_: Any) -> str:
    target = arguments.get("group")
    if target:
        store = memory.load_shared(target)
        return f"Shared memory — {target}:\n{store.render_all()}"
    sections = []
    for g in groups:
        store = memory.load_shared(g)
        sections.append(f"── {g} ──\n{store.render_all()}")
    return "\n\n".join(sections) if sections else "(not connected to any groups)"


@tool({
    "name": "update_shared_memory",
    "description": "Update a shared memory block. This will be visible to all notebooks in the group. Use for project-wide context, data schemas, patterns, etc.",
    "parameters": {
        "type": "object",
        "properties": {
            "group": {"type": "string", "description": "Group name."},
            "label": {"type": "string", "description": "Memory block label."},
            "value": {"type": "string", "description": "Content to store."},
        },
        "required": ["group", "label", "value"],
    },
})
def _update_shared_memory(*, arguments: dict, memory: MemoryManager, **_: Any) -> str:
    memory.update_shared(arguments["group"], arguments["label"], arguments["value"])
    return f"Updated shared memory block '{arguments['label']}' in group '{arguments['group']}'."


# ═══════════════════════════════════════════════════════════════════
#  FILE TOOLS
# ═══════════════════════════════════════════════════════════════════

@tool({
    "name": "read_file",
    "description": "Read the contents of a file from disk.",
    "parameters": {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "File path (relative to notebook directory or absolute)."},
            "max_lines": {"type": "integer", "description": "Max lines to return. Defaults to 200."},
        },
        "required": ["path"],
    },
})
def _read_file(*, arguments: dict, **_: Any) -> str:
    path = arguments["path"]
    max_lines = arguments.get("max_lines", 200)
    try:
        with open(path, "r") as f:
            lines = f.readlines()
        if len(lines) > max_lines:
            return "".join(lines[:max_lines]) + f"\n... ({len(lines) - max_lines} more lines)"
        return "".join(lines)
    except Exception as e:
        return f"Error reading file: {e}"


@tool({
    "name": "write_file",
    "description": "Write content to a file.",
    "parameters": {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "File path."},
            "content": {"type": "string", "description": "File content."},
        },
        "required": ["path", "content"],
    },
})
def _write_file(*, arguments: dict, **_: Any) -> str:
    try:
        with open(arguments["path"], "w") as f:
            f.write(arguments["content"])
        return f"Wrote {len(arguments['content'])} chars to {arguments['path']}"
    except Exception as e:
        return f"Error writing file: {e}"


@tool({
    "name": "list_files",
    "description": "List files and directories at a given path.",
    "parameters": {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Directory path. Defaults to current directory."},
        },
        "required": [],
    },
})
def _list_files(*, arguments: dict, **_: Any) -> str:
    path = arguments.get("path", ".")
    try:
        entries = sorted(os.listdir(path))
        parts = []
        for e in entries[:100]:
            full = os.path.join(path, e)
            prefix = "📁 " if os.path.isdir(full) else "   "
            parts.append(f"{prefix}{e}")
        result = "\n".join(parts)
        if len(entries) > 100:
            result += f"\n... and {len(entries) - 100} more"
        return result
    except Exception as e:
        return f"Error listing files: {e}"


# ═══════════════════════════════════════════════════════════════════
#  SHELL TOOL
# ═══════════════════════════════════════════════════════════════════

@tool({
    "name": "run_shell",
    "description": "Run a shell command and return stdout/stderr. Use for pip install, git commands, system utilities, etc.",
    "parameters": {
        "type": "object",
        "properties": {
            "command": {"type": "string", "description": "Shell command to execute."},
            "timeout": {"type": "integer", "description": "Timeout in seconds. Defaults to 30."},
        },
        "required": ["command"],
    },
})
def _run_shell(*, arguments: dict, **_: Any) -> str:
    try:
        result = subprocess.run(
            arguments["command"],
            shell=True,
            capture_output=True,
            text=True,
            timeout=arguments.get("timeout", 30),
        )
        parts = []
        if result.stdout.strip():
            parts.append(result.stdout.strip())
        if result.stderr.strip():
            parts.append(f"stderr: {result.stderr.strip()}")
        parts.append(f"(exit code: {result.returncode})")
        return "\n".join(parts)
    except subprocess.TimeoutExpired:
        return "Command timed out."
    except Exception as e:
        return f"Shell error: {e}"


@tool({
    "name": "install_package",
    "description": "Install a Python package via pip.",
    "parameters": {
        "type": "object",
        "properties": {
            "package": {"type": "string", "description": "Package name (e.g. 'pandas', 'scikit-learn>=1.0')."},
        },
        "required": ["package"],
    },
})
def _install_package(*, arguments: dict, **_: Any) -> str:
    pkg = arguments["package"]
    try:
        result = subprocess.run(
            [os.sys.executable, "-m", "pip", "install", pkg],
            capture_output=True, text=True, timeout=120,
        )
        if result.returncode == 0:
            return f"Successfully installed {pkg}."
        return f"pip install failed:\n{result.stderr}"
    except Exception as e:
        return f"Install error: {e}"
