"""Identify likely failure classes without reproducing log contents."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

# Only fixed, reviewed text is returned. No raw lines, filenames, command
# arguments, environment variables, job names, or credentials enter reports.
@dataclass(frozen=True)
class Rule:
    code: str
    title: str
    category: str
    pattern: str
    advice: str
    confidence: str = "high"


RULES = (
    Rule("runner-capacity", "Runner allocation unavailable", "infrastructure",
         r"no (?:available|hosted) runners|runner capacity|waiting for a runner.{0,100}(?:timed out|timeout)|failed to provision (?:the )?runner",
         "Check the CI provider's runner status and quota. Retry once capacity is available; no code changes are implied."),
    Rule("cancelled", "Job cancelled or interrupted", "infrastructure",
         r"(?:the )?(?:operation|job|workflow(?: run)?|build) (?:was |has been )?cancell?ed\b|received (?:signal )?SIGTERM",
         "Inspect run cancellation details, concurrency policy, timeout and runner status. Cancellation does not establish a test failure.", "medium"),
    Rule("dependency-conflict", "Dependency resolution conflict", "dependencies",
         r"npm (?:ERR!|error)\s*(?:code\s+)?ERESOLVE\b|ResolutionImpossible|conflicting dependencies",
         "Review peer dependency or version constraints; update compatible requirements and regenerate the lockfile deliberately."),
    Rule("lockfile", "Missing or out-of-sync lockfile", "dependencies",
         r"npm ci.{0,180}(?:package-lock|lockfile)|can only install packages when.{0,100}package\.json.{0,100}lock|ERR_PNPM_OUTDATED_LOCKFILE|YN0028",
         "Generate or update the appropriate lockfile locally, review the changes and commit it before retrying."),
    Rule("python-import", "Python import failed", "dependencies",
         r"\bModuleNotFoundError:|ImportError: cannot import name",
         "Confirm the CI Python version, installed dependencies and package layout. Install the project in the same interpreter used for tests."),
    Rule("node-import", "JavaScript module not found", "dependencies",
         r"\bERR_MODULE_NOT_FOUND\b|Cannot find module\b|Module not found: Error:",
         "Confirm installation completed, import paths match exact filename case, and the built package includes its entry point."),
    Rule("command-missing", "Command or executable unavailable", "environment",
         r"command not found\b|is not recognized as an internal or external command|No such file or directory: ['\"]?(?:python|node|npm|docker|git)\b",
         "Install the required tool or dependency, ensure the intended executable is on PATH, and check the runner OS."),
    Rule("permission", "Permission or authentication denied", "permissions",
         r"\bEACCES\b|\bEPERM\b|Permission denied|Resource not accessible by integration|HTTP (?:401|403)\b|Authentication failed",
         "Verify the required credentials and least-privilege permissions. Do not print tokens or disable security checks."),
    Rule("disk", "Runner disk full", "resources",
         r"No space left on device|\bENOSPC\b|disk quota exceeded",
         "Check available storage and artifact/cache sizes. Remove only reproducible temporary data or choose a larger runner."),
    Rule("memory", "Memory limit exceeded", "resources",
         r"heap out of memory|OutOfMemoryError|\bOOMKilled\b|Killed process.{0,100}out of memory|(?:exit code|exit status)\s*137\b",
         "Inspect memory metrics and container limits; reduce build parallelism or use adequate runner memory.", "medium"),
    Rule("network", "Network or registry connectivity issue", "network",
         r"\b(?:ECONNRESET|ECONNREFUSED|ETIMEDOUT|EAI_AGAIN|ENOTFOUND)\b|Could not resolve host|Temporary failure in name resolution|connection timed out",
         "Check DNS, proxy, registry availability and network permissions. Retry transient failures with bounded backoff.", "medium"),
    Rule("test", "Test or assertion failure", "tests",
         r"\bAssertionError\b|\b[1-9]\d* failed(?:,|\s|$)|\bFAIL(?:ED)?\s+(?:tests?[/\\]|test_[\w]+)|^\s*FAIL:\s|^\s*FAILED \(failures=",
         "Read the first failing assertion, reproduce with the same test command and runtime, then fix the underlying code or test."),
    Rule("syntax", "Syntax or compilation error", "build",
         r"\bSyntaxError:|\bTS\d{4}:|compilation failed|error: could not compile",
         "Review the first compiler error, file changes and language/toolchain version; later errors may be cascading."),
    Rule("timeout", "Operation timed out", "infrastructure",
         r"exceeded (?:the )?(?:maximum )?(?:execution )?time(?: limit)?|job has been running longer|the action has timed out|operation timed out",
         "Inspect the slowest step and its logs. Fix hangs or excessive work before raising the timeout.", "medium"),
    Rule("workflow", "Invalid workflow configuration", "configuration",
         r"Invalid workflow file|Unrecognized named-value|Unexpected value .{0,80}(?:workflow|expression)|yaml: line \d+",
         "Validate workflow YAML, contexts and expressions against the CI provider's documented syntax."),
    Rule("exit", "Command exited unsuccessfully", "unknown",
         r"Process completed with exit code\s*[1-9]\d*\b|(?:exit status|exit code)\s*[1-9]\d*\b|Error: Process completed",
         "Inspect earlier log lines for the first actionable error. An exit code alone does not identify a root cause.", "low"),
)
COMPILED = tuple((r, re.compile(r.pattern, re.IGNORECASE)) for r in RULES)
TIMESTAMP = re.compile(r"^\s*\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z\s*")
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")

def analyze(lines: Iterable[str], source_truncated: bool = False) -> dict:
    matches: dict[str, dict] = {}
    line_count = 0
    for number, raw in enumerate(lines, 1):
        line_count = number
        # Bound per-line search; input size is also bounded by the CLI.
        line = TIMESTAMP.sub("", ANSI.sub("", raw[:16384]))
        for rule, regex in COMPILED:
            if regex.search(line):
                if rule.code not in matches:
                    matches[rule.code] = {
                        "code": rule.code, "title": rule.title,
                        "category": rule.category, "confidence": rule.confidence,
                        "advice": rule.advice, "count": 0, "lines": [],
                    }
                match = matches[rule.code]
                match["count"] += 1
                if len(match["lines"]) < 8:
                    match["lines"].append(number)
    findings = list(matches.values())
    # Prefer specific signals over generic exit code.
    findings.sort(key=lambda item: (
        {"high": 0, "medium": 1, "low": 2}[item["confidence"]],
        item["lines"][0], item["code"]))
    status = "findings" if findings else "no_known_signatures"
    return {"schema_version": 1, "status": status,
            "lines_scanned": line_count, "input_truncated": source_truncated,
            "findings": findings}

def job_report(jobs: list[dict]) -> dict:
    """Summarize GitHub's structured job metadata without exposing job labels."""
    counts: dict[str, int] = {}
    records: list[dict] = []
    allowed = {"success", "failure", "cancelled", "skipped", "timed_out",
               "action_required", "neutral", "stale", "startup_failure"}
    for i, job in enumerate(jobs, 1):
        result = job.get("conclusion")
        if result not in allowed:
            result = "pending" if job.get("status") != "completed" else "unknown"
        counts[result] = counts.get(result, 0) + 1
        steps = job.get("steps")
        steps_known = isinstance(steps, list)
        step_count = len(steps) if steps_known else None
        if result == "cancelled" and steps_known and not step_count:
            observation = "Cancelled before any recorded steps; no test result."
        elif result == "failure":
            observation = "Reported failed; inspect logs for the cause."
        elif result == "success":
            observation = "Job passed."
        elif result == "pending":
            observation = "Not finished; no final result."
        else:
            observation = "Inspect CI provider details for context."
        records.append({"job_number": i, "result": result,
                        "recorded_steps": step_count, "observation": observation})
    return {"schema_version": 1, "status": "job_summary",
            "counts": counts, "jobs": records}
