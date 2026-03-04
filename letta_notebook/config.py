from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

LETTA_NOTEBOOK_DIR = Path.home() / ".letta_notebook"
AGENTS_DIR = LETTA_NOTEBOOK_DIR / "agents"
GROUPS_DIR = LETTA_NOTEBOOK_DIR / "groups"
SETTINGS_PATH = LETTA_NOTEBOOK_DIR / "settings.json"

DEFAULT_MODEL = "anthropic/claude-sonnet-4-20250514"


class AgentSettings(BaseModel):
    agent_id: str
    notebook_path: str
    model: str = DEFAULT_MODEL
    groups: list[str] = Field(default_factory=list)
    created_at: str = ""
    last_used: str = ""


class GlobalSettings(BaseModel):
    default_model: str = DEFAULT_MODEL
    api_keys: dict[str, str] = Field(default_factory=dict)
    theme: str = "dark"


def ensure_dirs() -> None:
    for d in (LETTA_NOTEBOOK_DIR, AGENTS_DIR, GROUPS_DIR):
        d.mkdir(parents=True, exist_ok=True)


def load_settings() -> GlobalSettings:
    ensure_dirs()
    if SETTINGS_PATH.exists():
        data = json.loads(SETTINGS_PATH.read_text())
        return GlobalSettings(**data)
    return GlobalSettings()


def save_settings(settings: GlobalSettings) -> None:
    ensure_dirs()
    SETTINGS_PATH.write_text(json.dumps(settings.model_dump(), indent=2))


def get_agent_dir(agent_id: str) -> Path:
    path = AGENTS_DIR / agent_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_group_dir(group_name: str) -> Path:
    path = GROUPS_DIR / group_name
    path.mkdir(parents=True, exist_ok=True)
    return path


def resolve_api_key(model: str) -> str | None:
    """Resolve the API key for a model from settings or environment."""
    settings = load_settings()

    provider = model.split("/")[0] if "/" in model else ""
    env_map = {
        "anthropic": "ANTHROPIC_API_KEY",
        "openai": "OPENAI_API_KEY",
        "gpt": "OPENAI_API_KEY",
        "gemini": "GEMINI_API_KEY",
        "google": "GEMINI_API_KEY",
    }

    if provider in settings.api_keys:
        return settings.api_keys[provider]

    env_var = env_map.get(provider, "")
    if env_var:
        return os.environ.get(env_var)

    return os.environ.get("OPENAI_API_KEY")
