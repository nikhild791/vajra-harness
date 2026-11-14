import json
import os
import re
import time
from typing import Any, Dict, List, Optional

SESSION_DIR = ".vajra/sessions"


def _slugify(label: str) -> str:
    """Slugify label to alphanumerics and dashes clipped to 40 chars."""
    slug = re.sub(r"[^a-zA-Z0-9-]+", "-", label).strip("-")
    if not slug:
        slug = "session"
    return slug[:40]


def new_session(workdir: str, label: str = "session") -> str:
    """Create session dir and return path to a new timestamped JSONL session file."""
    session_dir = os.path.join(workdir, SESSION_DIR)
    os.makedirs(session_dir, exist_ok=True)
    slug = _slugify(label)
    timestamp = int(time.time())
    filename = f"{timestamp}-{slug}.jsonl"
    path = os.path.join(session_dir, filename)
    with open(path, "a", encoding="utf-8"):
        pass
    return path


def append(path: str, message: Dict[str, Any]) -> None:
    """Append one json.dumps line per message with ensure_ascii=False."""
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    line = json.dumps(message, ensure_ascii=False)
    with open(path, "a", encoding="utf-8") as f:
        f.write(line + "\n")
        f.flush()


def _repair(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Repair missing tool call responses after the last assistant message."""
    last_assistant_idx: Optional[int] = None
    for i in range(len(messages) - 1, -1, -1):
        if messages[i].get("role") == "assistant":
            last_assistant_idx = i
            break

    if last_assistant_idx is None:
        return messages

    assistant_msg = messages[last_assistant_idx]
    tool_calls = assistant_msg.get("tool_calls") or []
    if not tool_calls:
        return messages

    # Count tool messages after the assistant message
    tool_count = 0
    for i in range(last_assistant_idx + 1, len(messages)):
        if messages[i].get("role") == "tool":
            tool_count += 1

    # For each tool_call beyond tool_count, append an interrupted tool result
    if tool_count < len(tool_calls):
        for call in tool_calls[tool_count:]:
            repair_msg: Dict[str, Any] = {
                "role": "tool",
                "name": call.get("name", ""),
                "text": "Interrupted before this ran (process restarted).",
            }
            if "signature" in call:
                repair_msg["signature"] = call["signature"]
            messages.append(repair_msg)

    return messages


def load(path: str) -> List[Dict[str, Any]]:
    """Parse line by line, stop at torn tail, run repair, and return messages."""
    messages: List[Dict[str, Any]] = []
    if not os.path.exists(path):
        return messages

    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            stripped = line.strip()
            if not stripped:
                continue
            try:
                msg = json.loads(stripped)
                messages.append(msg)
            except Exception:
                # Torn tail: stop there, keep everything before it
                break

    return _repair(messages)


def latest(workdir: str) -> Optional[str]:
    """Return newest .jsonl in the session dir, or None."""
    session_dir = os.path.join(workdir, SESSION_DIR)
    if not os.path.isdir(session_dir):
        return None

    files = [
        os.path.join(session_dir, f)
        for f in os.listdir(session_dir)
        if f.endswith(".jsonl") and os.path.isfile(os.path.join(session_dir, f))
    ]
    if not files:
        return None

    files.sort(key=lambda p: (os.path.getmtime(p), os.path.basename(p)), reverse=True)
    return files[0]
