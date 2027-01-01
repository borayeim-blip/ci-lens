# 🔎 CI Lens

**Understand why CI failed. Know what to check next.**

A free, MIT-licensed, local-first log analyzer by **YEIM BORA**. It recognizes common CI failure signatures and turns them into actionable, shareable reports without sending logs to an external service.

> v0.1.0 · Python 3.10+ · dependency-free runtime · Windows, Linux & macOS targets

## Install

```bash
python -m pip install git+https://github.com/borayeim-blip/ci-lens.git
ci-lens --version
```

Use `python -m ci_lens` instead of `ci-lens` if your Python scripts directory is not on PATH.

## Quick start

```bash
ci-lens analyze build.log
ci-lens analyze build.log --format markdown -o report.md
ci-lens analyze build.log --format json
ci-lens analyze build.log --fail-on-findings
```

Or try the included sample: `ci-lens analyze examples/npm-failure.txt`.

### GitHub Actions

With the official GitHub CLI installed and authorized for the repository, download a failed run's logs and analyze locally:

```bash
gh run view RUN_ID --repo OWNER/REPO --log-failed > build.log
ci-lens analyze build.log --format markdown -o report.md
```

Inspect job outcomes separately, even when a runner never started:

```bash
gh run view RUN_ID --repo OWNER/REPO --json jobs > jobs.json
ci-lens jobs jobs.json --format markdown
```

For a workflow summary, on a runner with Bash and CI Lens installed:

```yaml
- name: Analyze saved build log
  if: always()
  shell: bash
  run: |
    if [[ -f build.log ]]; then
      ci-lens analyze build.log --format markdown >> "$GITHUB_STEP_SUMMARY"
    fi
```

Your build step must save its own log; this step does not download or access arbitrary CI runs.

### Composite GitHub Action

After Python 3.10+ is available on your runner, use the included composite action in a workflow (pin the reference to a reviewed commit for production):

```yaml
- name: CI Lens report
  if: always()
  uses: borayeim-blip/ci-lens@main
  with:
    log-file: build.log
```

It appends only the generated report to the current job summary and leaves the build's exit result unchanged. The log path must point to a file saved by your build. The action itself fails if the log or summary cannot be read/written.

## What it finds

| Signal | Suggested next step |
|---|---|
| Dependency resolution and lockfile errors | Review requirements and lockfile |
| Missing Python or JavaScript modules | Check installation, interpreter and package layout |
| Missing commands | Check runner tools and PATH |
| Permission failures | Check credential scope and permissions |
| Network, disk and memory failures | Inspect runner resources or registry |
| Tests, syntax and compiler errors | Reproduce first failing assertion or compiler error |
| Runner cancellation and timeout | Inspect runner and workflow status |

All recommendations are deterministic, not AI predictions. Confidence refers to the signature match, not certainty of the underlying root cause. A cancelled job with no recorded steps is **not** a failed test, nor evidence of runner capacity by itself.

## Privacy and limitations

CI Lens never includes raw log lines, job names, command parameters or input paths in generated reports. It does not upload logs, retrieve secrets, run suggested fixes, or make network requests. Reports contain fixed rule descriptions, counts and line numbers for manual review. This deliberate design avoids attempting to redact arbitrary unknown secrets. Always review reports before sharing them. Text inputs are capped at 20 MiB; oversized logs produce a truncation warning. Detection is heuristic and cannot establish that a build passed or identify every root cause. Output filenames must be new to prevent accidental overwrites.

Exit status: **0** report generated; **1** known signatures detected when `--fail-on-findings` is supplied; **2** invalid arguments, parsing, or input/output error.

## Development

```bash
python -m pip install .
python -m unittest discover -s tests -v
```

## License

MIT © YEIM BORA. Contributions welcome.
