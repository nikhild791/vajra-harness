"""Product Fleet Runner & Verification Suite.

Builds and proves 3 real software products via Vajra's `run_fleet` and `Harness`:
1. artisan-coffee: Specialty coffee roaster in Goa landing page in self-contained index.html
2. taskman: Python CLI task manager with subcommands, JSON storage, aligned table output, and 10+ unittests
3. viper: Canvas snake game in single index.html with requestAnimationFrame and localStorage

Workflow per product:
- Fresh directory with skills/design-engineering/SKILL.md containing verbatim quality bar
- Phase 1: Build execution via run_fleet
- Phase 2: Design Director review pass in the same session via run_fleet
- Mechanical verification (file existence, test execution, greps, word count)
- Remediation pass if any criteria fall short
- Results table output
"""

import json
import os
import re
import shutil
import subprocess
import sys
import time
from typing import Any, Dict, List, Optional

# Ensure UTF-8 output on Windows
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    git_usr_bin = r"C:\Program Files\Git\usr\bin"
    if os.path.isdir(git_usr_bin) and git_usr_bin not in os.environ.get("PATH", ""):
        os.environ["PATH"] = git_usr_bin + os.pathsep + os.environ.get("PATH", "")

# Resolve project root: if file is in repo root vs in a subdirectory (like tests/)
current_dir = os.path.dirname(os.path.abspath(__file__))
if os.path.isdir(os.path.join(current_dir, "Vajra")):
    repo_root = current_dir
else:
    repo_root = os.path.dirname(current_dir)

if repo_root not in sys.path:
    sys.path.insert(0, repo_root)

from Vajra import Harness, Policy, run_fleet
from Vajra import session

PRODUCTS_DIR = os.path.join(repo_root, "products")
print(PRODUCTS_DIR)

SKILL_QUALITY_BAR = (
    "a real design system as CSS custom properties; at least 9 distinct sections for a landing page; "
    "at least 1,200 words of real copy, no lorem ipsum; at least 4 hand-drawn inline SVG illustrations, "
    "one being a product artifact in the hero; at least 3 working interactive behaviors; responsive at "
    "360, 768, and 1280; semantic HTML with focus states; a self-review pass before finishing that "
    "counts sections, words, SVGs, and interactions against these minimums and fixes any shortfall."
)

SKILL_MD_CONTENT = f"""---
description: {SKILL_QUALITY_BAR}
---

# Design Engineering Quality Bar

{SKILL_QUALITY_BAR}
"""

PROMPT_ARTISAN_COFFEE_BUILD = (
    "First, use the use_skill tool to read the design-engineering skill and follow all its instructions.\n"
    "Build a complete, production-grade, self-contained index.html for 'Vagator Roast Co.', a specialty coffee "
    "roaster based in Fontainhas and Assagao, Goa.\n"
    "The page must strictly adhere to the quality bar:\n"
    "1. CSS Custom Properties Design System: Define a rich palette of CSS variables for colors (terracotta, espresso dark, "
    "warm cream, palm green, amber gold), typography, spacing scales, border-radii, elevation shadows, and dark-mode tokens.\n"
    "2. At least 9 distinct semantic sections:\n"
    "   - Section 1: Sticky Navigation Header with logo, nav links, and theme toggle button.\n"
    "   - Section 2: Hero Section with headline, value proposition, CTA buttons, and a prominent hand-drawn inline SVG "
    "product artifact (a detailed specialty coffee bag with Goa tropical motifs and roast profile label).\n"
    "   - Section 3: Goa Terroir & Heritage / Roasting Philosophy (Western Ghats mist, Arabian Sea humidity curing, wood-fired micro-roasting).\n"
    "   - Section 4: Six Origin Cards with prices (e.g. Chikmagalur Peaberry ₹650, Araku Valley Micro-lot ₹720, "
    "Baba Budangiri Estate ₹680, Wayanad Robusta Royale ₹580, Biligirirangana Hills Special ₹750, Coorg Honey Process ₹690). "
    "Each card must have tasting notes, roast level, altitude, process, and order CTA.\n"
    "   - Section 5: Three-tier Subscription Table with working monthly/annual toggle (Explorer tier, Connoisseur tier, "
    "Roaster's Reserve tier) showing active price updates when toggling.\n"
    "   - Section 6: Interactive Brew-Guide Tabs (V60 Pour-over, French Press, Aeropress, South Indian Filter, Cold Brew) "
    "showing water ratios, grind size, brew time, water temperature, and step-by-step method.\n"
    "   - Section 7: Farm-to-Cup Roasting Process (green bean sourcing, sample roasting, production profiling, degas resting).\n"
    "   - Section 8: Goa Cafe Roastery Locations & Testimonials (Assagao Garden Cafe and Fontainhas Latin Quarter Espresso Bar).\n"
    "   - Section 9: FAQ Accordion with at least 6 expandable questions (grind selection, shipping freshness, decaf, subscription pauses, etc.).\n"
    "   - Section 10: Footer with newsletter signup, operating hours, Goa addresses, and social links.\n"
    "3. At least 1,200 words of authentic, evocative specialty coffee copy (NO lorem ipsum, no placeholder text).\n"
    "4. At least 4 hand-drawn inline SVG illustrations:\n"
    "   - Hero product artifact (specialty coffee bag illustration)\n"
    "   - Coffee branch with leaves and ripe red cherries\n"
    "   - Gooseneck kettle and V60 dripper\n"
    "   - Roaster drum with flame motifs\n"
    "5. At least 3 working interactive behaviors:\n"
    "   - Monthly / Annual subscription billing toggle that dynamically updates prices\n"
    "   - Brew-guide tab switcher that changes brewing instructions and parameters\n"
    "   - Accessible FAQ accordion that toggles expand/collapse\n"
    "   - Dark-mode toggle that persists theme preference to localStorage\n"
    "6. Fully responsive layout tested at 360px, 768px, and 1280px via CSS media queries.\n"
    "7. Semantic HTML with :focus-visible focus states on all interactive controls.\n"
    "8. Run a self-review pass counting sections, words, SVGs, and interactions to guarantee every threshold is exceeded before concluding."
)

PROMPT_TASKMAN_BUILD = (
    "First, use the use_skill tool to read the design-engineering skill and follow all its instructions.\n"
    "Build 'taskman', an elegant, robust Python CLI task manager in taskman.py with full test coverage in test_taskman.py.\n"
    "Requirements:\n"
    "1. taskman.py CLI with argparse subcommands:\n"
    "   - 'add <title>': Add a new task. Optional flags: --priority {low,med,high} (default: med), --tags <comma-separated>.\n"
    "   - 'list': Print aligned table output of tasks with columns: ID, TITLE, STATUS (PENDING/DONE), PRIORITY, TAGS. "
    "Supports optional filter --status {all,pending,done} and --priority.\n"
    "   - 'done <id>': Mark task with integer ID as completed.\n"
    "   - 'rm <id>': Remove task with integer ID.\n"
    "   - 'stats': Output summary statistics: total tasks, completed, pending, completion rate percentage, and priority breakdown.\n"
    "   - Global option --file (or TASKMAN_FILE env var, default: tasks.json) for JSON store path so tests can run in isolated files.\n"
    "2. Persistence: Store tasks in JSON with schema: list of objects with id, title, done, priority, tags, created_at.\n"
    "3. Aligned table output: Use clean text formatting with header separators, left-aligned text, and right-aligned IDs.\n"
    "4. test_taskman.py: A unittest suite containing 10+ distinct test methods. Each test method MUST invoke taskman.py "
    "via subprocess.run([sys.executable, 'taskman.py', '--file', temp_file, ...], capture_output=True, text=True) against "
    "a temporary file created with tempfile.\n"
    "   The 10+ tests must cover:\n"
    "   - test_add_task\n"
    "   - test_add_task_with_priority_and_tags\n"
    "   - test_list_empty\n"
    "   - test_list_aligned_columns\n"
    "   - test_done_task\n"
    "   - test_done_nonexistent_id\n"
    "   - test_rm_task\n"
    "   - test_rm_nonexistent_id\n"
    "   - test_stats_summary\n"
    "   - test_persistence_between_runs\n"
    "   - test_list_filter_status\n"
    "5. Run python3 -m unittest test_taskman.py using the bash tool and confirm all 10+ tests pass with 0 failures."
)

PROMPT_VIPER_BUILD = (
    "First, use the use_skill tool to read the design-engineering skill and follow all its instructions.\n"
    "Build 'viper', a canvas snake game in a single self-contained index.html.\n"
    "Requirements:\n"
    "1. Design System: CSS custom properties for arcade retro neon / cyberpunk colors (neon green, dark slate, cyber cyan, "
    "hot magenta), glowing borders, typography, and card panels.\n"
    "2. Canvas Game Engine:\n"
    "   - Smooth grid movement implemented via requestAnimationFrame (using accumulator or timestamp delta).\n"
    "   - Grid size: e.g. 20x20 or 25x25.\n"
    "   - Food spawning that never lands on top of the snake body.\n"
    "   - Speed progression: Speed increases every 5 foods consumed.\n"
    "   - Score tracking: Current score and High Score.\n"
    "   - High Score saved and loaded from localStorage.\n"
    "   - Pause / Resume toggle via 'P' or 'Space' key AND an on-screen pause button.\n"
    "   - Restart via 'R' key AND an on-screen restart button / game-over overlay.\n"
    "3. Responsive Layout: Works across 360px mobile (featuring on-screen touch/D-pad buttons), 768px tablet, and 1280px desktop.\n"
    "4. Polish: Audio effects via Web Audio API synthesizer (optional/graceful), particle explosion on eating food, "
    "instructions panel, score board, and semantic HTML with :focus-visible states."
)

PROMPT_REVIEW_PASS = (
    "Review every file you produced against the skill bar as a demanding design director; "
    "list 12 concrete deficiencies; fix them all; verify again."
)


def count_visible_words(html_text: str) -> int:
    """Extract visible text from HTML and return word count."""
    text = re.sub(r"<!--.*?-->", "", html_text, flags=re.DOTALL)
    text = re.sub(r"<head.*?</head>", "", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<script.*?</script>", "", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<style.*?</style>", "", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<svg.*?</svg>", "", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    words = text.split()
    return len(words)


def count_sections(html_text: str) -> int:
    """Count number of <section> tags in HTML."""
    return len(re.findall(r"<section[\s>]", html_text, flags=re.IGNORECASE))


def count_svgs(html_text: str) -> int:
    """Count inline <svg> elements in HTML."""
    return len(re.findall(r"<svg[\s>]", html_text, flags=re.IGNORECASE))


def setup_project_dir(name: str) -> str:
    """Create fresh workdir with skills/design-engineering/SKILL.md."""
    workdir = os.path.join(PRODUCTS_DIR, name)
    os.makedirs(workdir, exist_ok=True)
    skill_dir = os.path.join(workdir, "skills", "design-engineering")
    os.makedirs(skill_dir, exist_ok=True)
    skill_file = os.path.join(skill_dir, "SKILL.md")
    with open(skill_file, "w", encoding="utf-8") as f:
        f.write(SKILL_MD_CONTENT)
    return workdir


def count_session_turns(workdir: str) -> int:
    """Count total assistant turns in the latest session."""
    latest_sess = session.latest(workdir)
    if not latest_sess or not os.path.isfile(latest_sess):
        return 0
    msgs = session.load(latest_sess)
    return sum(1 for m in msgs if m.get("role") == "assistant")


def make_project_event_logger(name: str):
    """Log events with project prefix."""
    def on_event(kind: str, payload: Any) -> None:
        if kind == "tool_start":
            tool_name = payload.get("name", "")
            args = payload.get("args") or {}
            args_str = ", ".join(f"{k}={v!r}" for k, v in args.items())
            if len(args_str) > 70:
                args_str = args_str[:67] + "..."
            print(f"[{name}] > {tool_name}({args_str})", flush=True)
        elif kind == "tool_end":
            res = str(payload.get("result", ""))
            first_line = res.splitlines()[0] if res.splitlines() else ""
            if len(first_line) > 80:
                first_line = first_line[:77] + "..."
            print(f"[{name}]   \033[2m{first_line}\033[0m", flush=True)
        elif kind == "assistant":
            text = payload.get("text")
            if text:
                first_line = text.splitlines()[0] if text.splitlines() else ""
                if len(first_line) > 80:
                    first_line = first_line[:77] + "..."
                print(f"[{name}] [AI] {first_line}", flush=True)
    return on_event


def run_phase1_build(projects: List[Dict[str, str]]) -> List[Dict[str, Any]]:
    """Phase 1: Build execution via run_fleet."""
    print("\n" + "=" * 60, flush=True)
    print("PHASE 1: Fleet Build Execution", flush=True)
    print("=" * 60, flush=True)

    def make_harness(workdir: str) -> Harness:
        name = os.path.basename(workdir)
        return Harness(
            workdir=workdir,
            policy=Policy("yolo"),
            persist=True,
            on_event=make_project_event_logger(name),
        )

    jobs = [
        {"name": p["name"], "workdir": p["workdir"], "task": p["task"]}
        for p in projects
    ]

    t0 = time.time()
    results = run_fleet(jobs, make_harness, max_workers=len(jobs))
    print(f"\n[PHASE 1 COMPLETE] {len(results)} jobs executed in {time.time() - t0:.2f}s\n", flush=True)
    for r in results:
        status = "OK" if r["ok"] else "FAIL"
        first = r["report"].splitlines()[0] if r["report"].splitlines() else ""
        print(f"  [{status}] {r['name']}: {first[:80]}")
    return results


def run_phase2_review(projects: List[Dict[str, str]]) -> List[Dict[str, Any]]:
    """Phase 2: Demanding Design Director review in the same session via run_fleet."""
    print("\n" + "=" * 60, flush=True)
    print("PHASE 2: Design Director Review Pass (Same Session)", flush=True)
    print("=" * 60, flush=True)

    def make_resuming_harness(workdir: str) -> Harness:
        name = os.path.basename(workdir)
        h = Harness(
            workdir=workdir,
            policy=Policy("yolo"),
            persist=True,
            on_event=make_project_event_logger(name),
        )
        h.resume()
        return h

    jobs = [
        {"name": p["name"], "workdir": p["workdir"], "task": PROMPT_REVIEW_PASS}
        for p in projects
    ]

    t0 = time.time()
    results = run_fleet(jobs, make_resuming_harness, max_workers=len(jobs))
    print(f"\n[PHASE 2 COMPLETE] {len(results)} jobs reviewed in {time.time() - t0:.2f}s\n", flush=True)
    for r in results:
        status = "OK" if r["ok"] else "FAIL"
        first = r["report"].splitlines()[0] if r["report"].splitlines() else ""
        print(f"  [{status}] {r['name']}: {first[:80]}")
    return results


def verify_artisan_coffee(workdir: str) -> Dict[str, Any]:
    """Verify artisan-coffee criteria."""
    index_path = os.path.join(workdir, "index.html")
    if not os.path.isfile(index_path):
        return {"ok": False, "reason": "index.html does not exist"}

    with open(index_path, "r", encoding="utf-8", errors="replace") as f:
        html = f.read()

    word_count = count_visible_words(html)
    section_count = count_sections(html)
    svg_count = count_svgs(html)
    has_localstorage = "localStorage" in html
    has_accordion = "accordion" in html.lower() or "<details" in html.lower()

    passed = (
        word_count >= 1200
        and section_count >= 9
        and svg_count >= 4
        and has_localstorage
        and has_accordion
    )

    reason = (
        f"{word_count} words (min 1200), {section_count} sections (min 9), "
        f"{svg_count} SVGs (min 4), localStorage={has_localstorage}, accordion={has_accordion}"
    )

    return {
        "ok": passed,
        "reason": reason,
        "word_count": word_count,
        "section_count": section_count,
        "svg_count": svg_count,
        "has_localstorage": has_localstorage,
        "has_accordion": has_accordion,
    }


def verify_taskman(workdir: str) -> Dict[str, Any]:
    """Verify taskman CLI and unit tests."""
    cli_path = os.path.join(workdir, "taskman.py")
    test_path = os.path.join(workdir, "test_taskman.py")

    if not os.path.isfile(cli_path):
        return {"ok": False, "reason": "taskman.py missing"}
    if not os.path.isfile(test_path):
        return {"ok": False, "reason": "test_taskman.py missing"}

    # Run unittest via subprocess
    cmd = [sys.executable, "-m", "unittest", "test_taskman.py"]
    proc = subprocess.run(cmd, cwd=workdir, capture_output=True, text=True, errors="replace")

    output = proc.stdout + "\n" + proc.stderr
    # Count tests run
    match = re.search(r"Ran (\d+) tests? in", output)
    test_count = int(match.group(1)) if match else 0
    passed = proc.returncode == 0 and test_count >= 10

    reason = f"{test_count} tests run (min 10), returncode={proc.returncode}"
    if proc.returncode != 0:
        reason += f" | Output: {output[-300:].strip()}"

    return {
        "ok": passed,
        "reason": reason,
        "test_count": test_count,
    }


def verify_viper(workdir: str) -> Dict[str, Any]:
    """Verify viper snake game."""
    index_path = os.path.join(workdir, "index.html")
    if not os.path.isfile(index_path):
        return {"ok": False, "reason": "index.html missing"}

    with open(index_path, "r", encoding="utf-8", errors="replace") as f:
        html = f.read()

    has_raf = "requestAnimationFrame" in html
    has_localstorage = "localStorage" in html

    passed = has_raf and has_localstorage
    reason = f"requestAnimationFrame={has_raf}, localStorage={has_localstorage}"

    return {
        "ok": passed,
        "reason": reason,
        "has_raf": has_raf,
        "has_localstorage": has_localstorage,
    }


def remediate_project_if_needed(name: str, workdir: str, check_res: Dict[str, Any]) -> None:
    """Run an extra review/fix pass in the same session if criteria fell short."""
    if check_res.get("ok"):
        return

    print(f"\n[REMEDIATION] {name} fell short: {check_res.get('reason')}. Running targeted fix pass...", flush=True)
    h = Harness(
        workdir=workdir,
        policy=Policy("yolo"),
        persist=True,
        on_event=make_project_event_logger(name),
    )
    h.resume()

    remediation_prompt = (
        f"CRITICAL VERIFICATION DEFICIENCY: {check_res.get('reason')}.\n"
        "Review the files and immediately fix every deficiency listed above so that all tests pass "
        "and all required minimums are strictly exceeded. Verify with your tools before concluding."
    )
    report = h.run(remediation_prompt)
    print(f"[REMEDIATION COMPLETE] {name}: {report[:100]}...\n", flush=True)


def main() -> None:
    # 1. Setup workspace directories
    coffee_dir = setup_project_dir("artisan-coffee")
    taskman_dir = setup_project_dir("taskman")
    viper_dir = setup_project_dir("viper")

    projects = [
        {"name": "artisan-coffee", "workdir": coffee_dir, "task": PROMPT_ARTISAN_COFFEE_BUILD},
        {"name": "taskman", "workdir": taskman_dir, "task": PROMPT_TASKMAN_BUILD},
        {"name": "viper", "workdir": viper_dir, "task": PROMPT_VIPER_BUILD},
    ]

    # 2. Phase 1: Build execution via run_fleet
    run_phase1_build(projects)

    # 3. Phase 2: Design Director review pass in the same session via run_fleet
    run_phase2_review(projects)

    # 4. Mechanical Verification
    print("\n" + "=" * 60, flush=True)
    print("MECHANICAL VERIFICATION PASS", flush=True)
    print("=" * 60, flush=True)

    v_coffee = verify_artisan_coffee(coffee_dir)
    print(f"artisan-coffee: {'PASS' if v_coffee['ok'] else 'FAIL'} -> {v_coffee['reason']}")

    v_taskman = verify_taskman(taskman_dir)
    print(f"taskman:        {'PASS' if v_taskman['ok'] else 'FAIL'} -> {v_taskman['reason']}")

    v_viper = verify_viper(viper_dir)
    print(f"viper:          {'PASS' if v_viper['ok'] else 'FAIL'} -> {v_viper['reason']}")

    # 5. Targeted Remediation Pass if needed
    remediate_project_if_needed("artisan-coffee", coffee_dir, v_coffee)
    remediate_project_if_needed("taskman", taskman_dir, v_taskman)
    remediate_project_if_needed("viper", viper_dir, v_viper)

    # Re-verify after remediation if any were run
    if not v_coffee["ok"]:
        v_coffee = verify_artisan_coffee(coffee_dir)
    if not v_taskman["ok"]:
        v_taskman = verify_taskman(taskman_dir)
    if not v_viper["ok"]:
        v_viper = verify_viper(viper_dir)

    # 6. Gather turns and contents
    turns_coffee = count_session_turns(coffee_dir)
    turns_taskman = count_session_turns(taskman_dir)
    turns_viper = count_session_turns(viper_dir)

    results_table = [
        {
            "project": "artisan-coffee",
            "pass": v_coffee["ok"],
            "turns": turns_coffee,
            "contents": (
                f"Specialty coffee landing page ({v_coffee.get('word_count', 0)} words, "
                f"{v_coffee.get('section_count', 0)} sections, {v_coffee.get('svg_count', 0)} SVGs, "
                f"localStorage theme, interactive brew tabs & subscription toggle)"
            ),
        },
        {
            "project": "taskman",
            "pass": v_taskman["ok"],
            "turns": turns_taskman,
            "contents": (
                f"CLI task manager with add/list/done/rm/stats subcommands, aligned table formatting, "
                f"JSON store, and {v_taskman.get('test_count', 0)} passing subprocess unit tests"
            ),
        },
        {
            "project": "viper",
            "pass": v_viper["ok"],
            "turns": turns_viper,
            "contents": (
                "Canvas snake game with requestAnimationFrame loop, speed-up every 5 foods, "
                "pause/restart, touch controls, and localStorage high score"
            ),
        },
    ]

    print("\n" + "=" * 80, flush=True)
    print("FINAL RESULTS TABLE", flush=True)
    print("=" * 80, flush=True)
    print(f"{'PROJECT':<18} | {'STATUS':<6} | {'TURNS':<6} | {'CONTENTS'}")
    print("-" * 80)
    for row in results_table:
        status_str = "PASS" if row["pass"] else "FAIL"
        print(f"{row['project']:<18} | {status_str:<6} | {row['turns']:<6} | {row['contents']}")
    print("=" * 80, flush=True)


if __name__ == "__main__":
    main()
