# Letta Notebook

**A memory-first AI agent for Jupyter Notebooks with cross-notebook shared memory.**

Letta Notebook gives you a full autonomous coding agent inside your Jupyter notebooks — like [Letta Code](https://github.com/letta-ai/letta-code) or Claude Code, but purpose-built for the notebook workflow. The agent can read, create, edit, delete, and execute cells, plan multi-step tasks, and persistently remember across sessions.

The key differentiator: **shared memory across notebooks**. Connect multiple notebooks to a memory group, and they share context — data schemas, findings, patterns — automatically.

## Features

- **Full notebook control** — 21 tools: create/edit/delete/execute cells, run code, install packages, read/write files, shell commands
- **Autonomous agent** — plans multi-step tasks, executes them, recovers from errors, verifies results
- **Persistent memory** — remembers across sessions, auto-updates memory as it works
- **Shared memory groups** — connect notebooks to share context (the killer feature)
- **Beautiful chat widget** — dark-themed ipywidgets UI inside the notebook
- **Magic commands** — `%letta`, `%letta_connect`, `%letta_memory`, and more
- **Multi-model** — works with Claude, GPT, Gemini, and any model via litellm
- **Letta server sync** — optionally sync memory with a [Letta](https://github.com/letta-ai/letta) server

## Install

```bash
pip install letta-notebook
```

Or from source:

```bash
git clone https://github.com/<your-username>/letta-notebook.git
cd letta-notebook
pip install -e .
```

## Quick Start

```python
from letta_notebook import LettaNotebook

# Initialize — each notebook gets a persistent agent
nb = LettaNotebook('my_notebook.ipynb')

# Chat — the agent creates cells, executes code, remembers everything
nb.chat("Load iris.csv and create an exploratory analysis with visualizations")

# The agent plans the task, creates cells, runs them, fixes errors, and updates its memory
```

## Shared Memory

The standout feature. Connect notebooks to share context:

```python
# Notebook A — data cleaning
nb_a = LettaNotebook('cleaning.ipynb')
nb_a.connect('my-project')
nb_a.chat("Clean the dataset and document the schema")
# Agent discovers schema, stores it in shared memory

# Notebook B — modeling (separate file)
nb_b = LettaNotebook('modeling.ipynb')
nb_b.connect('my-project')
nb_b.chat("Build a model using the cleaned data")
# Agent reads shared memory → already knows the schema, column types, cleaning steps
```

You can also share explicitly:

```python
nb.share('data_schema', 'user_id: int, name: str, created_at: datetime')
nb.share('findings', 'Engagement peaks on Tuesdays, avg session 12.3 min')
```

## Chat Widget

A polished dark-themed chat UI right inside the notebook:

```python
nb.widget()
```

## Magic Commands

```
%load_ext letta_notebook

%letta Create a function to process this CSV
%letta_memory                              # view memory
%letta_connect my-project                  # join a shared group
%letta_groups                              # list groups
%letta_model openai/gpt-4o                 # switch models
%letta_info                                # agent info
%letta_clear                               # clear conversation (keeps memory)
%letta_share data_schema "id, name, value" # share to group
%letta_widget                              # open chat UI
```

## Memory System

Each notebook agent has:
- **Private memory** — `notebook_context`, `learned_patterns`, `persona` (per-notebook)
- **Shared memory** — `project_context`, `shared_knowledge`, `data_schemas` (per-group)

Memory persists to `~/.letta_notebook/` and survives across sessions. The agent also has auto-memory: after significant work, it proactively updates its memory blocks.

## Letta Server Integration

Optionally sync with a [Letta](https://github.com/letta-ai/letta) server for the full ecosystem:

```python
nb = LettaNotebook('my_notebook.ipynb', backend='letta', letta_url='http://localhost:8283')
nb.sync()   # bidirectional memory sync
nb.push()   # push local → server
nb.pull()   # pull server → local
```

## Configuration

Set your API key as an environment variable:

```bash
export ANTHROPIC_API_KEY=your-key     # for Claude
export OPENAI_API_KEY=your-key        # for GPT
export GEMINI_API_KEY=your-key        # for Gemini
```

Switch models on the fly:

```python
nb.model = 'openai/gpt-4o'
nb.model = 'anthropic/claude-sonnet-4-20250514'
nb.model = 'google/gemini-2.5-pro'
```

## How It Works

```
User message
    │
    ▼
┌─────────────────────────────┐
│  System prompt with:        │
│  - Agent persona            │
│  - Private memory blocks    │
│  - Shared group memory      │
│  - Current notebook state   │
│  - Active task plan         │
└─────────────┬───────────────┘
              │
              ▼
┌─────────────────────────────┐
│  LLM (Claude/GPT/Gemini)   │
│  with 21 tool schemas       │
└─────────────┬───────────────┘
              │
    ┌─────────┴─────────┐
    │   Tool calls?      │
    │                    │
   Yes                  No
    │                    │
    ▼                    ▼
┌──────────────┐   Return response
│ Execute tool │   + save history
│ locally      │   + auto-memory
│ (in kernel)  │
└──────┬───────┘
       │
       └──→ Feed result back to LLM → loop
```

## Architecture

```
letta_notebook/
├── __init__.py          # LettaNotebook — high-level API
├── agent.py             # NotebookAgent — autonomous agent with planning
├── controller.py        # NotebookController — cell CRUD + kernel execution
├── memory.py            # MemoryManager — private + shared memory with file locking
├── tools.py             # 19 tools — notebook, memory, file, shell
├── letta_backend.py     # Optional Letta server sync
├── widget.py            # Chat widget (ipywidgets)
├── styles.py            # Widget CSS
├── magics.py            # IPython magic commands
├── config.py            # Configuration
└── utils.py             # Utilities
```

## Inspired By

- [Letta](https://github.com/letta-ai/letta) — the memory-first agent framework
- [Letta Code](https://github.com/letta-ai/letta-code) — the memory-first coding agent for terminals

## License

Apache-2.0
