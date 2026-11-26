import re
from typing import Any, Callable, Dict, List, Optional, Set

# Safe tools that do not require approval in safe mode
READ_TOOLS: Set[str] = {"read_file", "list_files", "grep", "remember"}

DENY_PATTERNS: List[str] = [
    # rm -rf variants targeting / or ~ or $HOME
    r"\brm\s+[^;\n]*-[a-zA-Z]*(?:r|recursive)[^;\n]*(?:/|~|\$HOME|\$\{HOME\}|%USERPROFILE%)(?:[\s/\"']|$)",
    r"\brm\s+[^;\n]*(?:/|~|\$HOME|\$\{HOME\}|%USERPROFILE%)[^;\n]*-[a-zA-Z]*(?:r|recursive)",
    # sudo
    r"\bsudo\b",
    # mkfs or dd if=
    r"\bmkfs(?:\.|\b)",
    r"\bdd\s+[^;\n]*\bif=",
    # curl piped to sh
    r"\bcurl\b[^|\n]*\|\s*(?:ba|z)?sh\b",
    # git push --force
    r"\bgit\s+push\b[^;\n]*(?:--force|-f)\b",
    # redirection onto /dev/sd devices
    r">+\s*/dev/sd[a-z0-9]*",
]


class Policy:
    """Security policy controlling tool execution permissions."""

    def __init__(
        self,
        mode: str = "safe",
        approver: Optional[Callable[[Dict[str, Any], str], bool]] = None,
    ) -> None:
        if mode not in ("read-only", "safe", "yolo"):
            raise ValueError(f"Unknown mode: {mode!r}. Must be 'read-only', 'safe', or 'yolo'.")
        self.mode = mode
        self.approver = approver or (lambda call, reason: False)

    def check(self, call: Dict[str, Any]) -> Optional[str]:
        """Check whether a tool call is allowed.

        Returns None if allowed, or a string describing why it was blocked.
        Evaluation order:
        1. bash commands matching a deny pattern are always blocked;
        2. READ_TOOLS and yolo mode always allow;
        3. read-only blocks everything else;
        4. safe mode asks the approver and blocks on anything but yes.
        """
        name = call.get("name", "")
        args = call.get("args") or {}

        # 1. bash commands matching a deny pattern are always blocked
        if name == "bash":
            cmd = str(args.get("command", ""))
            for pattern in DENY_PATTERNS:
                if re.search(pattern, cmd):
                    return f"command matches dangerous deny pattern: {cmd}"

        # 2. READ_TOOLS and yolo mode always allow
        if name in READ_TOOLS or self.mode == "yolo":
            return None

        # 3. read-only blocks everything else
        if self.mode == "read-only":
            return f"tool {name!r} not permitted in read-only mode"

        # 4. safe mode asks the approver and blocks on anything but yes
        if self.mode == "safe":
            reason = f"tool {name!r} requires approval"
            try:
                allowed = bool(self.approver(call, reason))
            except Exception:
                allowed = False
            if allowed:
                return None
            return f"execution refused by approver: {name}"

        return f"blocked by policy mode {self.mode}"

    def __call__(self, call: Dict[str, Any]) -> Optional[str]:
        return self.check(call)
