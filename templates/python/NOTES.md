# Python tool: notes for the agent

Delete this file from the new tool's folder once you have read it.

- Rename `tool.py` to something that says what it does, in snake_case
  (`storygraph_export.py`), and keep it executable (`chmod +x`).
- Dependencies go in the `# /// script` block at the top (PEP 723), never in a
  requirements.txt or pyproject.toml. `uv add --script tool.py <pkg>` edits the
  block for you. Raise `requires-python` only if a dependency needs it (MediaPipe,
  for example, needs `<3.13`).
- Standard library first: `argparse`, `pathlib`, `json`, `csv`, `sqlite3`,
  `urllib.request` cover most tools. Reach for a package when it saves real work
  (`httpx`, `beautifulsoup4`, `pillow`, `pandas`).
- The module docstring is the help text: keep its `Usage:` block and the README in
  step.
- Tests, when the tool has logic worth testing: `test_<name>.py` beside it, run
  with `uv run --with pytest --with <deps> pytest`. Import the tool by path or
  keep its functions importable (no work at import time).
- If the tool grows past one file, make it a folder of modules next to the entry
  script and keep the entry script runnable with `uv run`.
