"""Notebook controller — read, create, edit, delete, execute, and move cells."""

from __future__ import annotations

import io
import sys
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import nbformat
from nbformat.v4 import new_code_cell, new_markdown_cell

CellType = Literal["code", "markdown"]


@dataclass
class CellSnapshot:
    index: int
    cell_type: CellType
    source: str
    outputs: list[str] = field(default_factory=list)

    def to_summary(self, max_source: int = 300) -> dict:
        src = self.source if len(self.source) <= max_source else self.source[:max_source] + "…"
        return {
            "index": self.index,
            "type": self.cell_type,
            "source": src,
            "output_lines": len(self.outputs),
        }


@dataclass
class ExecutionResult:
    success: bool
    output: str
    error: str | None = None


class NotebookController:
    """Controls a Jupyter notebook on disk and in-kernel execution."""

    def __init__(self, notebook_path: str | None = None):
        self._path = Path(notebook_path) if notebook_path else None
        self._shell = None
        self._try_get_shell()

    def _try_get_shell(self) -> None:
        try:
            from IPython import get_ipython
            self._shell = get_ipython()
        except Exception:
            pass

    @property
    def path(self) -> Path | None:
        return self._path

    @path.setter
    def path(self, value: str) -> None:
        self._path = Path(value)

    def _read_nb(self) -> nbformat.NotebookNode:
        if not self._path or not self._path.exists():
            raise FileNotFoundError(f"Notebook not found: {self._path}")
        return nbformat.read(str(self._path), as_version=4)

    def _write_nb(self, nb: nbformat.NotebookNode) -> None:
        if not self._path:
            raise ValueError("No notebook path set")
        nbformat.write(nb, str(self._path))

    def read_notebook(self) -> list[CellSnapshot]:
        """Return every cell as a CellSnapshot."""
        nb = self._read_nb()
        cells: list[CellSnapshot] = []
        for i, cell in enumerate(nb.cells):
            outputs = _extract_outputs(cell) if cell.cell_type == "code" else []
            cells.append(CellSnapshot(
                index=i,
                cell_type=cell.cell_type,
                source=cell.source,
                outputs=outputs,
            ))
        return cells

    def read_cell(self, index: int) -> CellSnapshot:
        nb = self._read_nb()
        _check_index(nb, index)
        cell = nb.cells[index]
        outputs = _extract_outputs(cell) if cell.cell_type == "code" else []
        return CellSnapshot(
            index=index,
            cell_type=cell.cell_type,
            source=cell.source,
            outputs=outputs,
        )

    def create_cell(
        self,
        source: str,
        cell_type: CellType = "code",
        index: int | None = None,
    ) -> int:
        """Insert a new cell. Returns the index it was placed at."""
        nb = self._read_nb()
        new_cell = new_code_cell(source=source) if cell_type == "code" else new_markdown_cell(source=source)
        pos = index if index is not None else len(nb.cells)
        pos = max(0, min(pos, len(nb.cells)))
        nb.cells.insert(pos, new_cell)
        self._write_nb(nb)
        return pos

    def edit_cell(self, index: int, source: str) -> None:
        nb = self._read_nb()
        _check_index(nb, index)
        nb.cells[index].source = source
        self._write_nb(nb)

    def delete_cell(self, index: int) -> None:
        nb = self._read_nb()
        _check_index(nb, index)
        nb.cells.pop(index)
        self._write_nb(nb)

    def move_cell(self, from_index: int, to_index: int) -> None:
        nb = self._read_nb()
        _check_index(nb, from_index)
        cell = nb.cells.pop(from_index)
        to_index = max(0, min(to_index, len(nb.cells)))
        nb.cells.insert(to_index, cell)
        self._write_nb(nb)

    def execute_code(self, code: str) -> ExecutionResult:
        """Execute code in the running IPython kernel."""
        if self._shell is None:
            self._try_get_shell()
        if self._shell is None:
            return self._execute_fallback(code)

        old_stdout, old_stderr = sys.stdout, sys.stderr
        capture_out, capture_err = io.StringIO(), io.StringIO()
        try:
            sys.stdout, sys.stderr = capture_out, capture_err
            result = self._shell.run_cell(code, silent=True, store_history=False)
            stdout_val = capture_out.getvalue()
            stderr_val = capture_err.getvalue()

            if result.success:
                output_parts = []
                if stdout_val.strip():
                    output_parts.append(stdout_val.strip())
                if result.result is not None:
                    output_parts.append(repr(result.result))
                return ExecutionResult(success=True, output="\n".join(output_parts) or "(no output)")
            else:
                err_msg = stderr_val.strip()
                if result.error_in_exec:
                    err_msg = "".join(traceback.format_exception(
                        type(result.error_in_exec),
                        result.error_in_exec,
                        result.error_in_exec.__traceback__,
                    ))
                return ExecutionResult(success=False, output=stdout_val.strip(), error=err_msg)
        finally:
            sys.stdout, sys.stderr = old_stdout, old_stderr

    def execute_cell_by_index(self, index: int) -> ExecutionResult:
        """Read a cell's source and execute it."""
        cell = self.read_cell(index)
        if cell.cell_type != "code":
            return ExecutionResult(success=True, output="(markdown cell — nothing to execute)")
        return self.execute_code(cell.source)

    def search_cells(self, query: str) -> list[CellSnapshot]:
        """Case-insensitive search across all cell sources."""
        query_lower = query.lower()
        return [c for c in self.read_notebook() if query_lower in c.source.lower()]

    def get_info(self) -> dict[str, Any]:
        nb = self._read_nb()
        kernel = nb.metadata.get("kernelspec", {})
        return {
            "path": str(self._path),
            "cell_count": len(nb.cells),
            "code_cells": sum(1 for c in nb.cells if c.cell_type == "code"),
            "markdown_cells": sum(1 for c in nb.cells if c.cell_type == "markdown"),
            "kernel": kernel.get("display_name", "unknown"),
        }

    @staticmethod
    def _execute_fallback(code: str) -> ExecutionResult:
        old_stdout, old_stderr = sys.stdout, sys.stderr
        capture_out, capture_err = io.StringIO(), io.StringIO()
        try:
            sys.stdout, sys.stderr = capture_out, capture_err
            exec(code, {"__builtins__": __builtins__})
            return ExecutionResult(success=True, output=capture_out.getvalue().strip() or "(no output)")
        except Exception:
            return ExecutionResult(success=False, output=capture_out.getvalue().strip(), error=traceback.format_exc())
        finally:
            sys.stdout, sys.stderr = old_stdout, old_stderr


def _check_index(nb: nbformat.NotebookNode, index: int) -> None:
    if index < 0 or index >= len(nb.cells):
        raise IndexError(f"Cell index {index} out of range (notebook has {len(nb.cells)} cells)")


def _extract_outputs(cell: Any) -> list[str]:
    lines: list[str] = []
    for out in getattr(cell, "outputs", []):
        if out.get("output_type") == "stream":
            lines.append(out.get("text", ""))
        elif out.get("output_type") in ("execute_result", "display_data"):
            data = out.get("data", {})
            if "text/plain" in data:
                lines.append(data["text/plain"])
        elif out.get("output_type") == "error":
            lines.append("\n".join(out.get("traceback", [])))
    return lines
