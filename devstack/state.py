"""Typed application state.

`ContainerState` is the parsed view of one `docker compose ps` JSON record.
`AppState` is the mutable, renderer-independent application state. `AppContext`
bundles the config, the derived compose structure and the live state so modules
can be passed a single object instead of importing globals.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .compose import Stack
    from .config import Config


@dataclass
class ContainerState:
    state: str = ""
    status: str = ""
    exit_code: int = 0
    health: str = ""
    running_for: str = ""
    published_ports: str = ""


@dataclass
class AppState:
    menu_level: str = "main"
    states: dict[str, ContainerState] = field(default_factory=dict)
    docker_error: str = ""
    notice: str = ""


@dataclass
class AppContext:
    cfg: Config
    stack: Stack
    state: AppState
