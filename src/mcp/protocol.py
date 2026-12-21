from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable


class ToolKind(str, Enum):
    READ = "read"
    WRITE = "write"


@dataclass
class McpTool:
    name: str
    kind: ToolKind
    description: str
    handler: Callable[..., Any]

    def schema(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind.value,
            "description": self.description,
        }


class McpServerBase:
    server_name: str = "base"
    protocol_version: str = "2026-07-28"

    def __init__(self) -> None:
        self._tools: dict[str, McpTool] = {}

    def register(self, tool: McpTool) -> None:
        self._tools[tool.name] = tool

    def list_tools(self, kind: ToolKind | None = None) -> list[dict[str, Any]]:
        tools = self._tools.values()
        if kind is not None:
            tools = [t for t in tools if t.kind == kind]
        return [t.schema() for t in tools]

    def call(self, name: str, **kwargs: Any) -> Any:
        if name not in self._tools:
            raise KeyError(f"Unknown tool: {name}")
        return self._tools[name].handler(**kwargs)

    def describe(self) -> dict[str, Any]:
        return {
            "server": self.server_name,
            "protocol": self.protocol_version,
            "tools": self.list_tools(),
            "read_tools": self.list_tools(ToolKind.READ),
            "write_tools": self.list_tools(ToolKind.WRITE),
        }
