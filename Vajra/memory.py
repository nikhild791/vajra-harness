import os
import sys

MEMORY_FILE = "vajra.md"

BASE_PROMPT = (
    "You are vajra, a small sharp coding agent working inside one directory with the tools provided. "
    "Act, don't narrate. Inspect before assuming. Prefer edit_file for small changes. "
    "Verify after building by running or re-reading. Never repeat a failing call unchanged. "
    "When complete, reply with a short summary and stop calling tools."
)
BASE_SYSTEM_PROMPT = BASE_PROMPT


def build_system_prompt(workdir: str, extra: str = "") -> str:
    """Compose the system prompt with base instructions, platform/directory context, memory, and extra additions."""
    real_workdir = os.path.realpath(os.path.abspath(workdir))
    sections = [
        BASE_PROMPT,
        f"Platform: {sys.platform}, Working directory: {real_workdir}",
    ]

    mem_path = os.path.join(workdir, MEMORY_FILE)
    if os.path.exists(mem_path):
        try:
            with open(mem_path, "r", encoding="utf-8") as f:
                content = f.read().strip()
            sections.append(f"Project memory (vajra.md):\n{content}")
        except OSError:
            pass

    if extra and extra.strip():
        sections.append(extra.strip())

    return "\n\n".join(sections)


def remember(workdir: str, note: str) -> str:
    """Append a note to vajra.md and return confirmation."""
    mem_path = os.path.join(workdir, MEMORY_FILE)
    parent = os.path.dirname(os.path.abspath(mem_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    clean_note = note.rstrip("\r\n")
    with open(mem_path, "a", encoding="utf-8") as f:
        f.write(f"- {clean_note}\n")
    return "Remembered in vajra.md"
