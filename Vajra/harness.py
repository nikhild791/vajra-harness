"""Day 4: The Agent Harness.

Teaches: Unified agent lifecycle, composition of loop, tools, policy, memory, context, and sessions.
"""

import os
from typing import Any, Callable, Dict, List, Optional, Union
from Vajra import context, loop, memory, provider, session, skills
from Vajra.security import Policy
from Vajra.subagent import subagent_tool
from Vajra.tools import Tool, core_tools, tool


def _get_default_model() -> str:
    for var in ("vajra_MODEL", "Vajra_MODEL", "VAJRA_MODEL", "DEFAULT_MODEL"):
        if os.environ.get(var):
            return os.environ[var]
    env_file = provider.find_env_file()
    if env_file and os.path.isfile(env_file):
        with open(env_file, "r", encoding="utf-8") as f:
            for line in f:
                for var in ("vajra_MODEL", "Vajra_MODEL", "VAJRA_MODEL", "DEFAULT_MODEL"):
                    if line.strip().startswith(f"{var}="):
                        val = line.strip().split("=", 1)[1].strip().strip('"\'')
                        os.environ[var] = val
                        return val
    return getattr(provider, "DEFAULT_MODEL", "gemini-2.0-flash")


class Harness:
    """Unified agent harness composing execution, tools, security, memory, context, and sessions."""

    def __init__(
        self,
        workdir: str = ".",
        model: Optional[str] = None,
        policy: Optional[Policy] = None,
        extra_tools: Optional[Union[Dict[str, Tool], List[Tool]]] = None,
        system_extra: str = "",
        on_event: Optional[Callable[[str, Any], None]] = None,
        budget_tokens: int = 600_000,
        max_turns: int = 120,
        session_path: Optional[str] = None,
        enable_subagents: bool = True,
        persist: bool = True,
        _depth: int = 0,
    ) -> None:
        self.workdir = os.path.realpath(os.path.abspath(workdir))
        os.makedirs(self.workdir, exist_ok=True)

        # Model resolution: explicit -> bokachoda_MODEL env -> provider.DEFAULT_MODEL
        self.model = model or _get_default_model()


        self.policy = policy or Policy("yolo")
        self.budget_tokens = budget_tokens
        self.max_turns = max_turns
        self.session_path = session_path
        self.enable_subagents = enable_subagents
        self.persist = persist
        self._depth = _depth
        self.on_event = on_event or (lambda kind, payload: None)

        # Core tools closed over workdir
        self.tools: Dict[str, Tool] = {t.name: t for t in core_tools(self.workdir)}

        # Remember tool wrapping memory.remember
        @tool("Remember a project fact or note across sessions", note="Fact or note to record in memory")
        def remember(note: str) -> str:
            return memory.remember(self.workdir, note)

        self.tools["remember"] = remember

        # When skills exist, add use_skill
        if skills.catalog(self.workdir):
            for st in skills.skill_tools(self.workdir):
                self.tools[st.name] = st

        # Sub-agents support
        if self.enable_subagents:
            def make_child(child_depth: int) -> "Harness":
                return Harness(
                    workdir=self.workdir,
                    model=self.model,
                    policy=self.policy,
                    extra_tools=extra_tools,
                    system_extra=system_extra,
                    on_event=self.on_event,
                    budget_tokens=self.budget_tokens,
                    max_turns=self.max_turns,
                    session_path=None,
                    enable_subagents=self.enable_subagents,
                    persist=False,
                    _depth=child_depth,
                )

            self.tools["spawn_agent"] = subagent_tool(make_child, depth=self._depth)

        # Merge extra_tools
        if extra_tools:
            if isinstance(extra_tools, dict):
                self.tools.update(extra_tools)
            elif isinstance(extra_tools, (list, tuple, set)):
                for t in extra_tools:
                    self.tools[t.name] = t

        # System prompt = memory.build_system_prompt(workdir, skills catalog_prompt + system_extra)
        catalog_p = skills.catalog_prompt(self.workdir)
        extra_parts = [p for p in (catalog_p, system_extra) if p and p.strip()]
        extra_text = "\n\n".join(extra_parts)
        self.system_prompt = memory.build_system_prompt(self.workdir, extra=extra_text)

        self.messages: List[Dict[str, Any]] = []

    def resume(self, path: Optional[str] = None) -> bool:
        """Load session.latest when no path given; set messages and session_path; return True when messages loaded."""
        target_path = path or session.latest(self.workdir)
        if not target_path or not os.path.exists(target_path):
            return False
        loaded_messages = session.load(target_path)
        if not loaded_messages:
            return False
        self.messages = loaded_messages
        self.session_path = target_path
        return True

    def run(self, task: str) -> str:
        """Run task through the agent loop with session recording and context compaction."""
        if self.persist and not self.session_path:
            self.session_path = session.new_session(self.workdir, label=task[:32])

        user_msg = {"role": "user", "text": task}
        self.messages.append(user_msg)
        if self.persist and self.session_path:
            session.append(self.session_path, user_msg)

        recorded_idx = len(self.messages)

        def record_new_messages() -> None:
            nonlocal recorded_idx
            if not self.persist or not self.session_path:
                return
            if recorded_idx > len(self.messages):
                recorded_idx = len(self.messages)
            while recorded_idx < len(self.messages):
                session.append(self.session_path, self.messages[recorded_idx])
                recorded_idx += 1

        def before_turn_fn(msgs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
            record_new_messages()
            compacted = context.compact(self.model, msgs, self.budget_tokens)
            nonlocal recorded_idx
            if recorded_idx > len(compacted):
                recorded_idx = len(compacted)
            return compacted

        def before_tool_fn(call: Dict[str, Any]) -> Optional[str]:
            record_new_messages()
            return self.policy.check(call)

        def on_event_fn(kind: str, payload: Any) -> None:
            if self.on_event:
                self.on_event(kind, payload)
            record_new_messages()

        final_text = loop.run_loop(
            model=self.model,
            system=self.system_prompt,
            messages=self.messages,
            tools=self.tools,
            on_event=on_event_fn,
            before_tool=before_tool_fn,
            max_turns=self.max_turns,
            before_turn=before_turn_fn,
        )
        record_new_messages()
        return final_text
