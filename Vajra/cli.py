import argparse
import os
import sys
import time
from typing import Any, Dict, List, Optional
from Vajra.banner import play_banner_animation
from Vajra.harness import Harness
from Vajra.security import Policy


def flush_input() -> None:
    """Flush any pending unread characters in standard input."""
    if sys.platform == "win32":
        try:
            import msvcrt
            while msvcrt.kbhit():
                msvcrt.getwch()
        except Exception:
            pass
    else:
        try:
            import select
            while select.select([sys.stdin], [], [], 0.0)[0]:
                sys.stdin.read(1)
        except Exception:
            pass


def read_user_input(prompt_text: str = "vajra> ") -> str:
    """Read user prompt, capturing multi-line pasted blocks cleanly."""
    line = input(prompt_text)
    if not sys.stdin.isatty():
        return line.strip()

    if sys.platform == "win32":
        try:
            import msvcrt
            time.sleep(0.04)  # Allow paste buffer to fill
            extra = []
            while msvcrt.kbhit():
                ch = msvcrt.getwch()
                if ch == "\r":
                    extra.append("\n")
                else:
                    extra.append(ch)
                time.sleep(0.001)
            if extra:
                return (line + "".join(extra)).strip()
        except Exception:
            pass
    else:
        try:
            import select
            time.sleep(0.04)
            extra = []
            while select.select([sys.stdin], [], [], 0.001)[0]:
                extra.append(sys.stdin.read(1))
            if extra:
                return (line + "".join(extra)).strip()
        except Exception:
            pass

    return line.strip()


def make_event_printer():
    """Create an event callback that renders assistant text, tool calls, and dimmed results."""
    def on_event(kind: str, payload: Any) -> None:
        if kind == "assistant":
            text = payload.get("text")
            if text:
                print(text, flush=True)
        elif kind == "tool_start":
            name = payload.get("name", "")
            args = payload.get("args") or {}
            args_str = ", ".join(f"{k}={v!r}" for k, v in args.items())
            if len(args_str) > 80:
                args_str = args_str[:77] + "..."
            print(f"> {name}({args_str})", flush=True)
        elif kind == "tool_end":
            result = str(payload.get("result", ""))
            first_line = result.splitlines()[0] if result.splitlines() else ""
            if len(first_line) > 100:
                first_line = first_line[:97] + "..."
            # Dimmed first line of result under the tool call
            print(f"  \033[2m{first_line}\033[0m", flush=True)

    return on_event


def make_cli_approver(policy: Policy):
    """Prompt user interactively to approve, reject, or approve-all tool calls."""
    def approver(call: Dict[str, Any], reason: str) -> bool:
        flush_input()
        name = call.get("name", "")
        args = call.get("args") or {}
        args_str = ", ".join(f"{k}={v!r}" for k, v in args.items())
        if len(args_str) > 60:
            args_str = args_str[:57] + "..."
        try:
            ans = input(f"approve {name}({args_str})? [y/N/all] ").strip().lower()
            if ans in ("a", "all", "yolo"):
                policy.mode = "yolo"
                print("\033[2m>> Switched to autonomous mode for the remainder of this session.\033[0m")
                return True
            return ans in ("y", "yes")
        except (EOFError, KeyboardInterrupt):
            print()
            return False
    return approver


def main(argv: Optional[List[str]] = None) -> None:
    """CLI entrypoint supporting headless tasks and interactive prompt loops."""
    # Ensure UTF-8 output on Windows
    if sys.platform == "win32":
        try:
            sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
        except Exception:
            pass
        os.system("")  # Enable ANSI escape sequences on Windows console

    parser = argparse.ArgumentParser(
        prog="vajra",
        description="vajra — the small sharp coding agent",
    )
    parser.add_argument("-p", "--prompt", help="Headless task prompt to execute")
    parser.add_argument("-d", "--workdir", default=".", help="Working directory (jail root)")
    parser.add_argument("-m", "--model", default=None, help="Model identifier to use")
    parser.add_argument(
        "--mode",
        choices=["safe", "yolo", "read-only"],
        default=None,
        help="Security mode (default: safe interactively, yolo when -p is given)",
    )
    parser.add_argument("--resume", action="store_true", help="Resume latest session in workdir")
    parser.add_argument("--max-turns", type=int, default=120, help="Maximum turns allowed")

    args = parser.parse_args(argv)

    # Mode defaults: yolo when -p is given, safe interactively
    if args.mode is not None:
        mode = args.mode
    elif args.prompt is not None:
        mode = "yolo"
    else:
        mode = "safe"

    policy = Policy(mode=mode)
    policy.approver = make_cli_approver(policy)
    event_printer = make_event_printer()

    h = Harness(
        workdir=args.workdir,
        model=args.model,
        policy=policy,
        on_event=event_printer,
        max_turns=args.max_turns,
    )

    # Headless mode
    if args.prompt is not None:
        if args.resume:
            h.resume()
        try:
            h.run(args.prompt)
        except KeyboardInterrupt:
            print("\n[Interrupted] Task aborted.")
            sys.exit(130)
        sys.exit(0)

    # Interactive mode
    if args.resume:
        if h.resume():
            print(f"Resumed session ({len(h.messages)} messages loaded).")
        else:
            print("No previous session found to resume.")

    play_banner_animation()

    print("=" * 60)
    print("vajra — the small sharp coding agent")
    print(f"Model: {h.model}")
    print(f"Mode:  {h.policy.mode}")
    print(f"Jail:  {h.workdir}")
    print("=" * 60)

    while True:
        try:
            task = read_user_input("vajra> ")
        except (KeyboardInterrupt, EOFError):
            print("\nExiting vajra.")
            break

        if not task:
            continue
        if task.lower() in ("exit", "quit", "q", ":q"):
            print("Exiting vajra.")
            break

        try:
            h.run(task)
        except KeyboardInterrupt:
            print("\n[Interrupted] Task aborted by user. The session is saved and --resume continues it.")
            continue


if __name__ == "__main__":
    main()
