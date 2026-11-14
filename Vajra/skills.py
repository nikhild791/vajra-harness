"""Day 3: Skills Engine.

Teaches: Progressive capability disclosure, skill cataloging, and on-demand prompt expansion.
"""

import os
from typing import Dict, List
from Vajra.tools import Tool, tool

SKILLS_DIR = "skills"


def _extract_description(content: str) -> str:
    """Extract description from front matter if present."""
    lines = content.splitlines()
    in_front_matter = False
    for i, line in enumerate(lines):
        stripped = line.strip()
        if i == 0 and stripped == "---":
            in_front_matter = True
            continue
        if in_front_matter:
            if stripped == "---":
                break
            if stripped.startswith("description:"):
                desc = stripped[len("description:"):].strip()
                return desc.strip("'\"")
        elif stripped.startswith("description:"):
            desc = stripped[len("description:"):].strip()
            return desc.strip("'\"")
    return ""


def catalog(workdir: str) -> Dict[str, Dict[str, str]]:
    """Return catalog mapping skill name to dict with 'description' and 'path'."""
    skills: Dict[str, Dict[str, str]] = {}
    skills_root = os.path.join(workdir, SKILLS_DIR)
    if not os.path.isdir(skills_root):
        return skills

    for name in sorted(os.listdir(skills_root)):
        skill_dir = os.path.join(skills_root, name)
        if not os.path.isdir(skill_dir):
            continue
        skill_file = os.path.join(skill_dir, "SKILL.md")
        if not os.path.isfile(skill_file):
            continue

        desc = ""
        try:
            with open(skill_file, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
            desc = _extract_description(content)
        except OSError:
            pass

        skills[name] = {
            "description": desc,
            "path": os.path.realpath(skill_file),
        }
    return skills


def catalog_prompt(workdir: str) -> str:
    """Generate prompt section listing available skills, or empty string if none."""
    skills = catalog(workdir)
    if not skills:
        return ""
    lines = ["Skills available (load one with the use_skill tool when relevant):"]
    for name in sorted(skills.keys()):
        desc = skills[name]["description"]
        lines.append(f"- {name}: {desc}")
    return "\n".join(lines)


def read_skill(workdir: str, name: str) -> str:
    """Return the full text of SKILL.md, or an error message listing available skills on miss."""
    skills = catalog(workdir)
    if name in skills:
        path = skills[name]["path"]
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    avail = ", ".join(sorted(skills.keys())) if skills else "none"
    return f"ERROR: no skill named {name}. Available: {avail}"


def skill_tools(workdir: str) -> List[Tool]:
    """Return tool(s) for interacting with skills."""
    @tool("Load and read the full instructions for an available skill", name="Name of the skill to load")
    def use_skill(name: str) -> str:
        return read_skill(workdir, name)

    return [use_skill]
