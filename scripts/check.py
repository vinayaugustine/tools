#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Check that every tool folder is well formed and listed in README.md.

A tool folder is any top-level folder except the ones in NOT_TOOLS. Each needs
a README.md whose first heading is the folder name, followed by a one-sentence
description, and a line in the top-level README.md linking to it with that same
description.

Usage:
  uv run scripts/check.py
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NOT_TOOLS = {"templates", "scripts", "docs"}


def describe(readme: Path) -> tuple[str | None, str | None]:
    """Return (heading, first paragraph) of a tool README."""
    text = readme.read_text()
    m = re.search(r"^# (.+)\n+((?:[^\n#].*\n?)+)", text, re.M)
    if not m:
        return None, None
    return m.group(1).strip(), " ".join(m.group(2).split())


def main() -> int:
    index = (ROOT / "README.md").read_text()
    listed = {
        m.group(1): " ".join(m.group(2).split())
        for m in re.finditer(r"^- \[([^\]]+)\]\([^)]*\): (.+)$", index, re.M)
    }
    problems = []
    tools = sorted(
        p for p in ROOT.iterdir()
        if p.is_dir() and not p.name.startswith(".") and p.name not in NOT_TOOLS
    )
    for tool in tools:
        name = tool.name
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name):
            problems.append(f"{name}/: folder name should be kebab-case")
        readme = tool / "README.md"
        if not readme.exists():
            problems.append(f"{name}/: no README.md")
            continue
        if (tool / "NOTES.md").exists():
            problems.append(f"{name}/: NOTES.md is template guidance; delete it")
        heading, desc = describe(readme)
        if heading != name:
            problems.append(f"{name}/README.md: first heading should be '# {name}'")
        if "## Origin" not in readme.read_text():
            problems.append(f"{name}/README.md: no '## Origin' section")
        if name not in listed:
            problems.append(f"README.md: no '- [{name}]({name}/): ...' line")
        elif desc and listed[name] != desc:
            problems.append(
                f"README.md: description of {name} differs from {name}/README.md\n"
                f"    index:  {listed[name]}\n    README: {desc}"
            )
    for name in listed.keys() - {t.name for t in tools}:
        problems.append(f"README.md: lists {name}, but there is no {name}/ folder")

    for p in problems:
        print(p)
    if not problems:
        print(f"ok: {len(tools)} tool(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
