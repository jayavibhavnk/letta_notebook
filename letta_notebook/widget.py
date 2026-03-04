"""Interactive chat widget for Jupyter notebooks using ipywidgets."""

from __future__ import annotations

import html
import re
import threading
from typing import TYPE_CHECKING, Any

import ipywidgets as widgets
from IPython.display import HTML, display

from .styles import CHAT_CSS

if TYPE_CHECKING:
    from .agent import NotebookAgent


def _md_to_html(text: str) -> str:
    """Minimal markdown → HTML for chat display (code blocks, inline code, bold, italic)."""
    escaped = html.escape(text)

    # Fenced code blocks
    def _code_block(m: re.Match) -> str:
        code = m.group(2)
        return f"<pre><code>{code}</code></pre>"

    escaped = re.sub(r"```(\w*)\n(.*?)```", _code_block, escaped, flags=re.DOTALL)

    # Inline code
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)

    # Bold / italic
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"\*(.+?)\*", r"<em>\1</em>", escaped)

    # Line breaks
    escaped = escaped.replace("\n", "<br>")

    return escaped


class LettaChatWidget:
    """A polished chat interface for the notebook agent.

    Usage:
        widget = LettaChatWidget(agent)
        widget.display()
    """

    def __init__(self, agent: NotebookAgent):
        self.agent = agent
        self._messages_html: list[str] = []
        self._is_busy = False
        self._build_ui()

    def _build_ui(self) -> None:
        self._css_output = widgets.Output()
        with self._css_output:
            display(HTML(CHAT_CSS))

        self._messages_output = widgets.HTML(
            value=self._render_messages_area(),
        )
        self._messages_output.add_class("letta-messages-wrapper")

        self._input = widgets.Text(
            placeholder="Message Letta…  (Shift+Enter to send)",
            layout=widgets.Layout(flex="1"),
        )
        self._input.continuous_update = False
        self._input.add_class("letta-text-input")

        self._send_btn = widgets.Button(
            description="Send",
            button_style="primary",
            layout=widgets.Layout(width="80px"),
        )
        self._send_btn.add_class("letta-send-btn-widget")

        self._status_label = widgets.HTML(
            value=self._render_status(idle=True),
        )

        self._input.observe(self._on_submit, names="value")
        self._send_btn.on_click(self._on_click)

        input_row = widgets.HBox(
            [self._input, self._send_btn],
            layout=widgets.Layout(padding="8px 12px", gap="8px"),
        )

        groups_text = ", ".join(self.agent.groups) if self.agent.groups else "none"
        model_short = self.agent.model.split("/")[-1] if "/" in self.agent.model else self.agent.model

        header = widgets.HTML(value=f"""
        <div class="letta-header">
            <span class="letta-header-title">Letta Notebook</span>
            <span class="letta-header-badge">{model_short}</span>
        </div>
        """)

        self._container = widgets.VBox(
            [
                self._css_output,
                header,
                self._messages_output,
                input_row,
                self._status_label,
            ],
            layout=widgets.Layout(
                border="1px solid #2d2d2d",
                border_radius="12px",
                max_width="800px",
                overflow="hidden",
            ),
        )

        self._add_system_message(
            f"Connected — model: <strong>{model_short}</strong> · "
            f"groups: <strong>{groups_text}</strong> · "
            f"memory blocks: {len(self.agent.memory.load_private().blocks)}"
        )

    def display(self) -> None:
        display(self._container)

    def _ipython_display_(self, **kwargs: Any) -> None:
        self.display()

    # ── Message rendering ───────────────────────────────────────

    def _render_messages_area(self) -> str:
        msgs = "\n".join(self._messages_html) if self._messages_html else (
            '<div class="letta-msg letta-msg-system">Start a conversation…</div>'
        )
        return f'<div class="letta-messages" id="letta-chat-scroll">{msgs}</div>'

    def _add_message(self, content: str, role: str) -> None:
        css_class = f"letta-msg letta-msg-{role}"
        self._messages_html.append(f'<div class="{css_class}">{content}</div>')
        self._refresh_messages()

    def _add_system_message(self, content: str) -> None:
        self._add_message(content, "system")

    def _add_tool_message(self, tool_name: str, result: str) -> None:
        result_html = _md_to_html(result[:500])
        self._messages_html.append(
            f'<div class="letta-msg letta-msg-tool">'
            f'<div class="tool-name">{html.escape(tool_name)}</div>'
            f'{result_html}</div>'
        )
        self._refresh_messages()

    def _add_thinking(self) -> None:
        self._messages_html.append(
            '<div class="letta-thinking">'
            '<div class="letta-thinking-dots"><span></span><span></span><span></span></div>'
            ' thinking…</div>'
        )
        self._refresh_messages()

    def _remove_thinking(self) -> None:
        self._messages_html = [
            m for m in self._messages_html if "letta-thinking" not in m
        ]
        self._refresh_messages()

    def _refresh_messages(self) -> None:
        self._messages_output.value = self._render_messages_area()

    def _render_status(self, idle: bool = True) -> str:
        dot_cls = "letta-status-dot" if idle else "letta-status-dot busy"
        status_text = "Ready" if idle else "Working…"
        groups = self.agent.groups
        group_badge = ""
        if groups:
            group_badge = (
                f'<span class="letta-memory-badge">'
                f'shared: {", ".join(groups)}</span>'
            )
        return (
            f'<div class="letta-status">'
            f'<div class="{dot_cls}"></div>{status_text}'
            f'{group_badge}</div>'
        )

    # ── Input handling ──────────────────────────────────────────

    def _on_submit(self, change: dict) -> None:
        text = change.get("new", "").strip()
        if text and not self._is_busy:
            self._input.value = ""
            self._handle_message(text)

    def _on_click(self, _btn: Any) -> None:
        text = self._input.value.strip()
        if text and not self._is_busy:
            self._input.value = ""
            self._handle_message(text)

    def _handle_message(self, text: str) -> None:
        self._add_message(_md_to_html(text), "user")
        self._set_busy(True)

        thread = threading.Thread(target=self._run_agent, args=(text,), daemon=True)
        thread.start()

    def _run_agent(self, user_message: str) -> None:
        try:
            self._add_thinking()

            for event in self.agent.chat_stream(user_message):
                etype = event["type"]

                if etype == "thinking":
                    pass

                elif etype == "plan":
                    self._remove_thinking()
                    plan_html = _md_to_html(event["content"])
                    self._add_message(f"<strong>Plan</strong><br>{plan_html}", "assistant")
                    self._add_thinking()

                elif etype == "tool_call":
                    self._remove_thinking()
                    name = event["name"]
                    self._add_system_message(f"calling <strong>{html.escape(name)}</strong>…")
                    self._add_thinking()

                elif etype == "tool_result":
                    self._remove_thinking()
                    self._add_tool_message(event["name"], event["result"])
                    self._add_thinking()

                elif etype == "text_delta":
                    pass

                elif etype == "text_done":
                    self._remove_thinking()
                    if event["content"]:
                        self._add_message(_md_to_html(event["content"]), "assistant")

                elif etype == "error":
                    self._remove_thinking()
                    self._add_message(f"Error: {html.escape(event['message'])}", "system")

        except Exception as e:
            self._remove_thinking()
            self._add_message(f"Error: {html.escape(str(e))}", "system")
        finally:
            self._set_busy(False)

    def _set_busy(self, busy: bool) -> None:
        self._is_busy = busy
        self._send_btn.disabled = busy
        self._status_label.value = self._render_status(idle=not busy)
