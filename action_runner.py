"""Composite action entry point; no network access or configuration changes."""
from __future__ import annotations
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from ci_lens.cli import read_input, render
from ci_lens.analyzer import analyze

def main() -> int:
    source = os.environ.get("CI_LENS_LOG_FILE")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if not source or source == "-" or not summary:
        print("ci-lens: a saved log file and a GitHub job summary are required", file=sys.stderr)
        return 2
    try:
        data, truncated = read_input(source)
        report = render(analyze(data.splitlines(), truncated), "markdown")
        with open(summary, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(report + "\n")
    except (OSError, ValueError):
        print("ci-lens: could not read log or append report", file=sys.stderr)
        return 2
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
