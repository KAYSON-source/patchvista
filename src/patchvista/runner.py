"""Coordinate revision evidence and produce a conservative summary."""

from __future__ import annotations

import datetime as dt
import json
import platform
import time
from pathlib import Path

from . import __version__
from .config import PatchVistaError, validate_config
from .git import changes, checkouts, repository, resolve, revision
from .process import expand, run_command
from .report import write_report
from .visual import capture_revision, compare_pages, require_visual


def transition(before, after):
    if before not in ("passed", "failed") or after not in ("passed", "failed"):
        return "inconclusive"
    if before == "failed" and after == "passed":
        return "improved"
    if before == "passed" and after == "failed":
        return "regression"
    return "passing" if after == "passed" else "still-failing"


def verdict(checks, pages):
    if any(check["head"]["status"] == "failed" for check in checks):
        return "failed"
    if not checks and not pages:
        return "incomplete"
    if any(check["transition"] == "inconclusive" for check in checks) or any(
        page["status"] == "incomplete" for page in pages
    ):
        return "incomplete"
    if any(page["status"] == "review" for page in pages):
        return "review"
    return "passed"


def run(repo: Path, base_ref: str, head_ref: str, config: dict, output: Path, progress=print):
    started = time.monotonic()
    config = validate_config(config)
    repo = repository(repo)
    base = resolve(repo, base_ref)
    head = resolve(repo, head_ref)
    output = output.expanduser().resolve()
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise PatchVistaError(f"Output must be a new or empty directory: {output}")
    # Prevent output from corrupting the repository or Git administration directories.
    git_dir = repo / ".git"
    if output == repo or output == git_dir or git_dir in output.parents:
        raise PatchVistaError("Output cannot replace a repository or its .git directory.")
    if config["pages"]:
        require_visual()
    output.mkdir(parents=True, exist_ok=True)
    files, diff, truncated = changes(repo, base, head)
    report = {
        "schema_version": 1,
        "tool": "PatchVista",
        "version": __version__,
        "runtime": {"python": platform.python_version(), "system": platform.system()},
        "title": config["title"],
        "repository": repo.name,
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "base": revision(repo, base, base_ref),
        "head": revision(repo, head, head_ref),
        "files": files,
        "diff": diff,
        "diff_truncated": truncated,
        "checks": [],
        "pages": [],
        "config": config,
        "scope": "Committed snapshots only. Uncommitted and untracked source files are not included.",
    }
    command_results = {"base": [], "head": []}
    page_results = {"base": [], "head": []}
    with checkouts(repo, base, head) as paths:
        for label in ("base", "head"):
            for check in config["checks"]:
                progress(f"  {label:4} · {check['name']} …")
                result = run_command(expand(check["command"]), paths[label], check["timeout"])
                result["command"] = check["command"]
                command_results[label].append(result)
                progress(f"         {result['status']} ({result['duration']:.2f}s)")
            if config["pages"]:
                progress(f"  {label:4} · capturing {len(config['pages'])} page(s) …")
                page_results[label] = capture_revision(paths[label], label, config, output)
    for index, check in enumerate(config["checks"]):
        before, after = command_results["base"][index], command_results["head"][index]
        report["checks"].append(
            {
                "name": check["name"],
                "base": before,
                "head": after,
                "transition": transition(before["status"], after["status"]),
            }
        )
    report["pages"] = compare_pages(page_results["base"], page_results["head"], config, output)
    report["verdict"] = verdict(report["checks"], report["pages"])
    report["duration"] = round(time.monotonic() - started, 3)
    (output / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    write_report(report, output)
    return report
