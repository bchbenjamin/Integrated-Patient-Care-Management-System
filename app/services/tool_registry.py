"""Role-scoped registry for tools advertised to and accepted from the model."""
from __future__ import annotations
from typing import Any


class ToolRegistry:
    """Keep model-visible tool schemas and server-side allowlists in one place."""
    def __init__(self, tools_by_role: dict[str, list[Any] | tuple[Any, ...]]):
        self._tools: dict[str, dict[str, Any]] = {}
        for role, tools in tools_by_role.items():
            entries = {tool.name: tool for tool in tools}
            if len(entries) != len(tools):
                raise ValueError(f"Duplicate tool name for role: {role}")
            self._tools[role] = entries

    def tools_for(self, role: str) -> list[Any]:
        return list(self._tools.get(role, {}).values())

    def allows(self, role: str, tool_name: str) -> bool:
        return tool_name in self._tools.get(role, {})

    def get(self, role: str, tool_name: str) -> Any | None:
        return self._tools.get(role, {}).get(tool_name)

    def names_for(self, role: str) -> frozenset[str]:
        return frozenset(self._tools.get(role, {}))
