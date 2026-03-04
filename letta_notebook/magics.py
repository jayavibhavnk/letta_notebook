"""IPython magic commands for quick access to the Letta Notebook agent.

Usage:
    %load_ext letta_notebook

    %letta What columns does this dataframe have?
    %letta_memory
    %letta_connect my-project
    %letta_disconnect my-project
    %letta_groups
    %letta_model anthropic/claude-sonnet-4-20250514
    %letta_clear
    %letta_info
    %letta_share project_context "This project analyzes sales data"
"""

from __future__ import annotations

from IPython.core.magic import Magics, line_magic, magics_class, needs_local_scope
from IPython.display import HTML, Markdown, display

_ACTIVE_AGENT = None


def _get_agent():
    global _ACTIVE_AGENT
    if _ACTIVE_AGENT is None:
        raise RuntimeError(
            "No active Letta agent. Run `ln.init('your_notebook.ipynb')` first, "
            "or use `from letta_notebook import LettaNotebook; nb = LettaNotebook('your_notebook.ipynb')`."
        )
    return _ACTIVE_AGENT


def set_active_agent(agent) -> None:
    global _ACTIVE_AGENT
    _ACTIVE_AGENT = agent


@magics_class
class LettaMagics(Magics):

    @line_magic
    def letta(self, line: str) -> None:
        """Chat with the Letta agent. Usage: %letta <your message>"""
        if not line.strip():
            print("Usage: %letta <your message>")
            return
        agent = _get_agent()
        response = agent.chat(line.strip())
        display(Markdown(response))

    @line_magic
    def letta_memory(self, line: str) -> None:
        """Display the agent's current memory (private + shared)."""
        agent = _get_agent()
        summary = agent.get_memory_summary()
        display(Markdown(f"### Agent Memory\n\n```\n{summary}\n```"))

    @line_magic
    def letta_connect(self, line: str) -> None:
        """Connect to a shared memory group. Usage: %letta_connect <group_name>"""
        group = line.strip()
        if not group:
            print("Usage: %letta_connect <group_name>")
            return
        agent = _get_agent()
        msg = agent.connect(group)
        print(msg)

    @line_magic
    def letta_disconnect(self, line: str) -> None:
        """Disconnect from a shared memory group. Usage: %letta_disconnect <group_name>"""
        group = line.strip()
        if not group:
            print("Usage: %letta_disconnect <group_name>")
            return
        agent = _get_agent()
        msg = agent.disconnect(group)
        print(msg)

    @line_magic
    def letta_groups(self, line: str) -> None:
        """List all memory groups this notebook belongs to."""
        agent = _get_agent()
        groups = agent.list_groups()
        if groups:
            print("Connected groups:")
            for g in groups:
                members = agent.memory.list_group_members(g)
                print(f"  - {g} ({len(members)} notebooks)")
        else:
            print("Not connected to any groups.")

    @line_magic
    def letta_model(self, line: str) -> None:
        """Switch the LLM model. Usage: %letta_model <model_name>"""
        model = line.strip()
        if not model:
            agent = _get_agent()
            print(f"Current model: {agent.model}")
            return
        agent = _get_agent()
        agent.update_model(model)
        print(f"Model switched to: {model}")

    @line_magic
    def letta_clear(self, line: str) -> None:
        """Clear conversation history (memory is preserved)."""
        agent = _get_agent()
        agent.clear_conversation()
        print("Conversation cleared. Memory preserved.")

    @line_magic
    def letta_info(self, line: str) -> None:
        """Display agent info."""
        agent = _get_agent()
        info = agent.info
        display(Markdown(
            f"### Letta Agent Info\n\n"
            f"- **Agent ID**: `{info['agent_id']}`\n"
            f"- **Notebook**: `{info['notebook_path']}`\n"
            f"- **Model**: `{info['model']}`\n"
            f"- **Groups**: {', '.join(info['groups']) or 'none'}\n"
            f"- **Conversation length**: {info['conversation_length']} messages\n"
            f"- **Memory blocks**: {', '.join(info['memory_blocks'])}\n"
        ))

    @line_magic
    def letta_share(self, line: str) -> None:
        """Share a piece of knowledge to a group's shared memory.

        Usage: %letta_share <label> <value>
        """
        parts = line.strip().split(None, 1)
        if len(parts) < 2:
            print("Usage: %letta_share <label> <value>")
            print("Example: %letta_share data_schema 'columns: id, name, value'")
            return
        label, value = parts
        agent = _get_agent()
        if not agent.groups:
            print("Not connected to any groups. Use %letta_connect <group> first.")
            return
        for group in agent.groups:
            agent.memory.update_shared(group, label, value)
        print(f"Shared '{label}' to {len(agent.groups)} group(s).")

    @line_magic
    def letta_widget(self, line: str) -> None:
        """Open the interactive chat widget."""
        from .widget import LettaChatWidget
        agent = _get_agent()
        widget = LettaChatWidget(agent)
        widget.display()


def load_ipython_extension(ipython) -> None:
    ipython.register_magics(LettaMagics)
