"""The ORION tool contract + global registry.

To add a capability, drop a .py file in the `tools/` folder and decorate a
function with @tool(...). Importing the module (done automatically at startup
by core.loader) registers it. No manual wiring anywhere else.

    from core.tool import tool

    @tool(
        name="open_youtube",
        description="Open and play a YouTube video for a search query.",
        parameters={"query": "What to search for / the video title"},
        examples=["play lofi beats on youtube", "open the orion nebula video"],
    )
    def open_youtube(query: str) -> str:
        ...
        return "Opening ... on YouTube."   # this string is spoken back to the user
"""
from dataclasses import dataclass, field
from typing import Callable

# name -> Tool
_REGISTRY: "dict[str, Tool]" = {}


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict          # {param_name: human description}
    func: Callable
    examples: list = field(default_factory=list)

    def run(self, **kwargs) -> str:
        result = self.func(**kwargs)
        return "" if result is None else str(result)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.parameters,
            "examples": self.examples,
        }


def tool(name: str, description: str, parameters: "dict | None" = None,
         examples: "list | None" = None) -> Callable:
    """Decorator that registers a function as an ORION tool."""

    def decorator(func: Callable) -> Callable:
        if name in _REGISTRY:
            raise ValueError(f"Duplicate tool name registered: {name!r}")
        _REGISTRY[name] = Tool(
            name=name,
            description=description,
            parameters=parameters or {},
            func=func,
            examples=examples or [],
        )
        return func

    return decorator


def all_tools() -> "list[Tool]":
    return list(_REGISTRY.values())


def get_tool(name: str) -> "Tool | None":
    return _REGISTRY.get(name)


def tool_specs() -> list:
    """Serializable spec list (for the HUD and the LLM prompt)."""
    return [t.to_dict() for t in _REGISTRY.values()]
