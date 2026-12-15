#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""One line: what this tool does.

A short paragraph on how it works, if that is not obvious.

Usage:
  ./tool.py INPUT [-o OUTPUT]
"""
import argparse
import sys
from pathlib import Path


def run(src: Path, dst: Path | None) -> None:
    text = src.read_text()
    out = text  # the actual work goes here
    if dst is None:
        sys.stdout.write(out)
    else:
        dst.write_text(out)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("input", type=Path)
    p.add_argument("-o", "--output", type=Path, help="write here instead of stdout")
    args = p.parse_args(argv)
    run(args.input, args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
