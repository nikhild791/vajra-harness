from typing import Any, Dict, List, Optional
from Vajra import provider

CHARS_PER_TOKEN = 4
KEEP_RECENT = 6


def estimate_tokens(messages: List[Dict[str, Any]]) -> int:
    """Estimate token count: total len(str(message)) over the list, divided by CHARS_PER_TOKEN."""
    total_chars = sum(len(str(m)) for m in messages)
    return total_chars // CHARS_PER_TOKEN


def _render_transcript(messages: List[Dict[str, Any]], max_chars: int = 1000) -> str:
    """Render messages into a plain transcript with role, tool names, clipped text, and named tool calls."""
    rendered: List[str] = []
    for msg in messages:
        role = msg.get("role", "")
        name = msg.get("name")
        text = str(msg.get("text") or "")
        if len(text) > max_chars:
            text = text[:max_chars] + "... [clipped]"

        header = f"[{role}"
        if name:
            header += f" name={name}"
        tool_calls = msg.get("tool_calls") or []
        tc_names = [tc.get("name", "") for tc in tool_calls if tc.get("name")]
        if tc_names:
            header += f" tool_calls={','.join(tc_names)}"
        header += "]"

        if text:
            rendered.append(f"{header} {text}")
        else:
            rendered.append(header)
    return "\n".join(rendered)


def compact(
    model: Optional[str],
    messages: List[Dict[str, Any]],
    budget_tokens: int,
) -> List[Dict[str, Any]]:
    """Compact message history when exceeding budget_tokens.

    Within budget, or when messages has at most KEEP_RECENT + 1 messages, returns unchanged.
    Otherwise, splits into old and the last KEEP_RECENT messages, summarizes old messages,
    drops leading orphaned tool results from recent, and returns compacted user message + recent slice.
    """
    if estimate_tokens(messages) <= budget_tokens or len(messages) <= KEEP_RECENT + 1:
        return messages

    old = messages[:-KEEP_RECENT]
    recent = list(messages[-KEEP_RECENT:])

    transcript = _render_transcript(old)

    resp = provider.complete(
        model=model,
        system=(
            "You compress agent transcripts. Preserve: the original task, "
            "every file created or edited and its purpose, key decisions, "
            "unresolved errors, and what remains to be done. Be dense and factual."
        ),
        messages=[{"role": "user", "text": transcript}],
        tools=None,
    )
    summary = (resp.get("text") or "").strip()

    # The kept slice must not begin with an orphaned tool result:
    # drop leading tool messages from it before returning.
    while recent and recent[0].get("role") == "tool":
        recent.pop(0)

    compacted_msg = {
        "role": "user",
        "text": f"[Conversation so far, compacted]\n{summary}",
    }
    return [compacted_msg] + recent
