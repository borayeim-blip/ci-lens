from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .analyzer import analyze, job_report

MAX_BYTES = 20 * 1024 * 1024

def read_input(source: str) -> tuple[str, bool]:
    if source == "-":
        raw = sys.stdin.buffer.read(MAX_BYTES + 1)
    else:
        with Path(source).open("rb") as f:
            raw = f.read(MAX_BYTES + 1)
    truncated = len(raw) > MAX_BYTES
    return raw[:MAX_BYTES].decode("utf-8", errors="replace"), truncated

def render(report: dict, fmt: str) -> str:
    if fmt == "json":
        return json.dumps(report, indent=2, ensure_ascii=True)
    lines = ["# CI Lens report", ""]
    if report["status"] == "job_summary":
        lines.append("Jobs: " + (", ".join(f"{key}: {value}" for key, value in sorted(report["counts"].items())) or "none"))
        lines.append("")
        for job in report["jobs"]:
            lines.append(f"- Job {job['job_number']}: **{job['result']}**. {job['observation']}")
    else:
        lines.append(f"Scanned {report['lines_scanned']} line(s).")
        if report["input_truncated"]:
            lines.append("**Warning:** Input exceeded 20 MiB; only the first 20 MiB was scanned.")
        lines.append("")
        if not report["findings"]:
            lines.append("No known failure signatures detected. This is not evidence of a successful run.")
        for finding in report["findings"]:
            lines.extend([
                f"## {finding['title']} ({finding['confidence']} confidence)",
                f"- Category: {finding['category']}; code: {finding['code']}",
                f"- Matched {finding['count']} line(s); first locations: {', '.join(map(str, finding['lines']))}",
                f"- Next step: {finding['advice']}", "",
            ])
    lines.extend(["", "Heuristic suggestions only; verify against the original CI run.",
                  "Raw log lines, job names and input paths are intentionally omitted."])
    text = "\n".join(lines)
    if fmt == "text":
        text = text.replace("**", "")
        text = "\n".join(line.lstrip("#").lstrip() if line.startswith("#") else line for line in text.splitlines())
    return text

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ci-lens", description="Explain CI logs locally without printing raw log data.")
    parser.add_argument("--version", action="version", version=f"ci-lens {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    for command, helptext in [("analyze", "Analyze a text log"), ("jobs", "Summarize GitHub Actions job JSON")]:
        p = sub.add_parser(command, help=helptext)
        p.add_argument("source", help="File or - to read stdin")
        p.add_argument("--format", choices=("text", "markdown", "json"), default="text")
        p.add_argument("--output", "-o", help="Write report to a new file (never overwrites)")
        if command == "analyze":
            p.add_argument("--fail-on-findings", action="store_true", help="Exit 1 when known signatures are found")
    args = parser.parse_args(argv)
    try:
        data, truncated = read_input(args.source)
        if args.command == "analyze":
            report = analyze(data.splitlines(), truncated)
        else:
            if truncated:
                print("ci-lens: job JSON exceeds input limit", file=sys.stderr)
                return 2
            decoded = json.loads(data)
            if isinstance(decoded, dict):
                decoded = decoded.get("jobs")
            if not isinstance(decoded, list) or any(not isinstance(j, dict) for j in decoded):
                print("ci-lens: expected a list of job objects or {jobs: [...]}", file=sys.stderr)
                return 2
            report = job_report(decoded)
        output = render(report, args.format) + "\n"
        if args.output:
            with Path(args.output).open("x", encoding="utf-8", newline="\n") as f:
                f.write(output)
        else:
            print(output, end="")
    except (OSError, ValueError, TypeError):
        # Exception strings may contain credentials or sensitive file paths.
        print("ci-lens: unable to read, parse, or write the requested file; output must not already exist.", file=sys.stderr)
        return 2
    return 1 if getattr(args, "fail_on_findings", False) and report["findings"] else 0
