from typing import Any, Callable, Dict, List, Optional
from Vajra import provider


def run_loop(
    model: Optional[str],
    system: str,
    messages: List[Dict[str, Any]],
    tools: Dict[str, Any],
    on_event: Callable[[str, Any], None],
    before_tool: Callable[[Dict[str, Any]], Optional[str]],
    max_turns: int = 80,
    before_turn: Optional[Callable[[List[Dict[str, Any]]], List[Dict[str, Any]]]] = None,
) -> str:
    """Run the agent loop until completion, returning final assistant text."""
    tool_specs = [t.spec for t in tools.values()] if tools else None

    for _ in range(max_turns):
        if before_turn is not None:
            messages[:] = before_turn(messages)

        resp = provider.complete(model, system, messages, tool_specs)
        assistant_msg = {
            "role": "assistant",
            "text": resp["text"],
            "tool_calls": resp["tool_calls"],
        }
        messages.append(assistant_msg)
        on_event("assistant", assistant_msg)

        if not resp["tool_calls"]:
            return resp["text"]

        for call in resp["tool_calls"]:
            on_event("tool_start", call)
            reason = before_tool(call)
            name = call.get("name", "")
            args = call.get("args") or {}
            if reason is not None:
                result = f"BLOCKED: {reason}"
            elif name not in tools:
                result = f"ERROR: unknown tool {name}"
            else:
                try:
                    result = str(tools[name].run(**args))
                except Exception as exc:
                    # Constraint: loop never crashes because a tool did
                    result = f"ERROR: {type(exc).__name__}: {exc}"

            on_event("tool_end", {"call": call, "result": result})
            messages.append({"role": "tool", "name": name, "text": result, "signature": call.get("signature")})
            
    messages.append({"role": "user", "text": "Turn limit reached; wrap up now."})
    final_resp = provider.complete(model, system, messages, None)
    final_msg = {"role": "assistant", "text": final_resp["text"], "tool_calls": []}
    messages.append(final_msg)
    on_event("assistant", final_msg)
    return final_resp["text"]
