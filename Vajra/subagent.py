from typing import Any, Callable
from Vajra.tools import Tool, tool


def subagent_tool(
    make_harness: Callable[[int], Any],
    depth: int = 0,
    max_depth: int = 2,
) -> Tool:
    """Create spawn_agent tool that delegates tasks to a sub-agent with its own clean context."""

    @tool(
        "Delegate a self-contained task to a fresh sub-agent with its own clean context. "
        "The child cannot see this conversation, and returns the child's final report.",
        task="The self-contained task for the sub-agent to execute",
    )
    def spawn_agent(task: str) -> str:
        if depth >= max_depth:
            return "ERROR: sub-agent depth limit reached; do this task yourself"
        child = make_harness(depth + 1)
        return child.run(task)

    return spawn_agent
