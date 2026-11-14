from dataclasses import dataclass
import fnmatch
import inspect
import os
import re
import subprocess
from typing import Any, Callable, Dict, List, Optional


@dataclass
class Tool:
    """A tool exposed to the model provider."""

    name: str
    spec: Dict[str, Any]
    run: Callable[..., Any]

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        return self.run(*args, **kwargs)


def tool(description: str, **params: str) -> Callable[[Callable[..., Any]], Tool]:
    """Decorator that transforms a function into a Tool with generated schema."""

    def decorator(fn: Callable[..., Any]) -> Tool:
        sig = inspect.signature(fn)
        properties: Dict[str, Dict[str, str]] = {}
        required: List[str] = []

        for param_name, param in sig.parameters.items():
            if param.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
                continue
            properties[param_name] = {
                "type": "string",
                "description": params.get(param_name, ""),
            }
            if param.default is inspect.Parameter.empty:
                required.append(param_name)

        spec = {
            "schema": {
                "name": fn.__name__,
                "description": description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                },
            }
        }
        return Tool(name=fn.__name__, spec=spec, run=fn)

    return decorator


def _matches_pattern(rel: str, basename: str, pattern: str) -> bool:
    """Check if relative path or basename matches a glob pattern."""
    if pattern in ("*", "**", "**/*"):
        return True
    if fnmatch.fnmatch(rel, pattern) or fnmatch.fnmatch(basename, pattern):
        return True
    if fnmatch.fnmatch("./" + rel, pattern):
        return True
    if pattern.startswith("**/"):
        sub = pattern[3:]
        if fnmatch.fnmatch(rel, sub) or fnmatch.fnmatch(basename, sub):
            return True
    return False


def core_tools(workdir: str) -> List[Tool]:
    """Return six standard environment tools closed over the realpath of workdir."""
    base_dir = os.path.realpath(os.path.abspath(workdir))
    ignore_dirs = {".git", "node_modules", "__pycache__", ".venv"}

    def resolve(path: str) -> str:
        """Resolve path and verify it stays within base_dir."""
        target = os.path.realpath(os.path.join(base_dir, path) if not os.path.isabs(path) else path)
        try:
            rel = os.path.relpath(target, base_dir)
        except ValueError:
            raise PermissionError(f"{path!r} escapes the working directory")
        if rel == ".." or rel.startswith(".." + os.sep) or rel.startswith("../"):
            raise PermissionError(f"{path!r} escapes the working directory")
        return target

    @tool("Read file contents with line numbering", path="Path to file")
    def read_file(path: str) -> str:
        resolved = resolve(path)
        with open(resolved, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()
        if not content:
            return ""
        lines = content.splitlines()
        total = len(lines)
        if total > 4000:
            formatted = [f"{i}\t{line}" for i, line in enumerate(lines[:4000], 1)]
            formatted.append(f"... ({total} lines total)")
            return "\n".join(formatted)
        return "\n".join(f"{i}\t{line}" for i, line in enumerate(lines, 1))

    @tool("Write content to a file, creating parent directories", path="Path to file", content="File content to write")
    def write_file(path: str, content: str) -> str:
        resolved = resolve(path)
        parent = os.path.dirname(resolved)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(resolved, "w", encoding="utf-8") as f:
            f.write(content)
        return f"Wrote {len(content)} chars to {path}"

    @tool("Replace a unique snippet in a file", path="Path to file", old="Exact snippet to find", new="Replacement text")
    def edit_file(path: str, old: str, new: str) -> str:
        resolved = resolve(path)
        with open(resolved, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()
        count = content.count(old)
        if count == 0:
            return "ERROR: snippet not found — read the file and copy it exactly"
        if count > 1:
            return f"ERROR: snippet appears {count} times — include more context to make it unique"
        new_content = content.replace(old, new, 1)
        with open(resolved, "w", encoding="utf-8") as f:
            f.write(new_content)
        return f"Edited {path}"

    @tool("Run a bash command with timeout and captured output", command="Shell command to run", timeout="Timeout in seconds")
    def bash(command: str, timeout: str = "120") -> str:
        try:
            proc = subprocess.run(
                command,
                shell=True,
                cwd=base_dir,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                errors="replace",
                timeout=float(timeout),
            )
        except subprocess.TimeoutExpired:
            return f"ERROR: timed out after {timeout}s"

        output = proc.stdout
        if not output:
            return f"(exit {proc.returncode}, no output)"
        if len(output) > 12000:
            output = f"{output[:6000]}\n\n... [truncated] ...\n\n{output[-6000:]}"
        return output

    @tool("List files matching a pattern", pattern="Pattern to match")
    def list_files(pattern: str = "**/*") -> str:
        entries: List[str] = []
        for root, dirs, files in os.walk(base_dir):
            dirs[:] = [d for d in dirs if d not in ignore_dirs]
            for file_name in files:
                full_path = os.path.join(root, file_name)
                rel = os.path.relpath(full_path, base_dir).replace(os.sep, "/")
                if _matches_pattern(rel, file_name, pattern):
                    entries.append(rel)
        entries.sort()
        total = len(entries)
        if total > 500:
            entries = entries[:500] + [f"and {total - 500} more"]
        return "\n".join(entries)

    @tool("Search file contents using a regular expression", regex="Regular expression", pattern="File glob pattern")
    def grep(regex: str, pattern: str = "*") -> str:
        rx = re.compile(regex)
        hits: List[str] = []
        for root, dirs, files in os.walk(base_dir):
            dirs[:] = [d for d in dirs if d not in ignore_dirs]
            for file_name in sorted(files):
                full_path = os.path.join(root, file_name)
                rel = os.path.relpath(full_path, base_dir).replace(os.sep, "/")
                if not _matches_pattern(rel, file_name, pattern):
                    continue
                try:
                    with open(full_path, "r", encoding="utf-8", errors="replace") as f:
                        for lineno, line in enumerate(f, 1):
                            clean = line.rstrip("\r\n")
                            if rx.search(clean):
                                hits.append(f"{rel}:{lineno}: {clean[:200]}")
                                if len(hits) >= 200:
                                    return "\n".join(hits)
                except (OSError, UnicodeDecodeError):
                    continue
        return "\n".join(hits)

    return [read_file, write_file, edit_file, bash, list_files, grep]
