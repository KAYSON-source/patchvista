"""Render a single-file HTML report with no remote scripts, fonts or assets."""

from __future__ import annotations

import base64
import html
import json
import re
from importlib.resources import files


def esc(value):
    return html.escape(str(value), quote=True)


def badge(status):
    labels = {
        "passed": "Passed",
        "failed": "Failed",
        "review": "Visual review",
        "incomplete": "Incomplete",
        "improved": "Improved",
        "regression": "Regression",
        "passing": "Passing",
        "still-failing": "Still failing",
        "inconclusive": "Inconclusive",
        "unchanged": "Unchanged",
        "error": "Error",
        "timeout": "Timed out",
        "skipped": "Skipped",
        "captured": "Captured",
    }
    return f'<span class="badge {esc(status)}"><i></i>{labels.get(status, esc(status))}</span>'


def image_uri(path):
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def command_cards(comparisons):
    cards = []
    for check in comparisons:
        columns = []
        for label in ("base", "head"):
            result = check[label]
            if result["status"] == "skipped":
                details = f'<p class="muted">{esc(result["log"])}</p>'
            else:
                exit_code = result["exit_code"]
                duration = f"{result['duration']:.2f}s"
                if exit_code is not None:
                    duration = f"Exit {exit_code} · {duration}"
                details = (
                    f'<p class="muted">{esc(duration)}</p>'
                    f"<details><summary>View command output</summary><pre>{esc(result['log'] or 'No output.')}</pre></details>"
                )
            columns.append(
                f'<div class="check-result"><div class="row"><span class="eyebrow">{label.upper()}</span>{badge(result["status"])}</div>'
                f'<div class="command">{esc(" ".join(result["command"]))}</div>'
                f"{details}</div>"
            )
        cards.append(
            f'<article class="check-card evidence-item" data-category="checks"><header class="card-header"><h3>{esc(check["name"])}</h3>{badge(check["transition"])}</header>'
            f'<div class="check-columns">{"".join(columns)}</div></article>'
        )
    return "".join(cards)


def incomplete_page_html(page, output):
    panels = []
    for label in ("base", "head"):
        capture = page[label]
        status = capture["status"]
        reason = capture.get("error") or "Screenshot unavailable."
        image = None
        if status == "captured" and capture.get("image"):
            try:
                image = image_uri(output / capture["image"])
            except OSError:
                pass
        if status == "captured" and image is None:
            status = "error"
            reason = "The saved screenshot could not be read."
        if image:
            content = (
                f'<img class="partial-screenshot" alt="{esc(page["name"])} ({label.upper()} screenshot)"'
                f' src="{image}">'
            )
            if capture["errors"]:
                content += (
                    f"<details><summary>{len(capture['errors'])} browser error(s)</summary>"
                    f"<pre>{esc(chr(10).join(capture['errors']))}</pre></details>"
                )
        else:
            content = f"<pre>{esc(reason)}</pre>"
        panels.append(
            f'<div class="check-result"><div class="row"><span class="eyebrow">{label.upper()}</span>'
            f"{badge(status)}</div>{content}</div>"
        )
    error = f"<pre>{esc(page['error'])}</pre>" if page.get("error") else ""
    return (
        '<article class="visual-card evidence-item" data-category="visual">'
        f'<header class="card-header"><div><h3>{esc(page["name"])}</h3>'
        f'<p class="muted route">{esc(page["path"])}</p></div>{badge("incomplete")}</header>'
        f'{error}<div class="check-columns">{"".join(panels)}</div></article>'
    )


def pages_html(report, output):
    cards = []
    for page in report["pages"]:
        if page["status"] == "incomplete":
            cards.append(incomplete_page_html(page, output))
            continue
        before = image_uri(output / page["base"]["image"])
        after = image_uri(output / page["head"]["image"])
        diff = image_uri(output / page["diff_image"])
        dimensions = page["base_size"]
        head_size = page["head_size"]
        ratio = max(dimensions[1], head_size[1]) / max(dimensions[0], head_size[0])
        errors = page["head"]["errors"]
        note = ""
        if page["dimensions_changed"]:
            note += '<p class="visual-note">Page dimensions changed.</p>'
        if errors:
            note += f'<details class="visual-note"><summary>{len(errors)} browser error(s)</summary><pre>{esc(chr(10).join(errors))}</pre></details>'
        cards.append(f'''<article class="visual-card evidence-item" data-category="visual">
<header class="card-header"><div><h3>{esc(page["name"])}</h3><p class="muted route">{esc(page["path"])}</p></div>{badge(page["status"])}</header>
<div class="visual-toolbar"><span><strong>{page["changed_ratio"] * 100:.2f}%</strong> pixels changed</span><div class="segmented" role="group" aria-label="{esc(page["name"])} screenshot mode"><button type="button" class="active" data-mode="compare" aria-pressed="true">Compare</button><button type="button" data-mode="diff" aria-pressed="false">Diff</button></div></div>
<div class="image-stage" style="--ratio:{ratio}"><div class="comparison"><img class="after-image" alt="{esc(page["name"])} after change" src="{after}"><div class="before-layer"><img alt="{esc(page["name"])} before change" src="{before}"></div><div class="image-divider"></div><span class="image-label before-label">BASE</span><span class="image-label after-label">HEAD</span><input class="compare-slider" aria-label="Compare {esc(page["name"])} before and after" type="range" min="0" max="100" value="50"></div><img class="diff-image" hidden alt="Highlighted pixel differences for {esc(page["name"])}" src="{diff}"></div>
<footer class="visual-footer"><span>{dimensions[0]} × {dimensions[1]} → {head_size[0]} × {head_size[1]}</span><span>{page["changed_pixels"]:,} changed pixels</span></footer>{note}</article>''')
    return (
        "".join(cards)
        or '<div class="empty">No pages configured. Add a local preview server and page paths to capture visual evidence.</div>'
    )


def code_html(report):
    rows = []
    for file in report["files"]:
        label = file["path"]
        if file["old_path"]:
            label = f"{file['old_path']} → {label}"
        counts = (
            "binary"
            if file["binary"]
            else f'<span class="add">+{file["added"]}</span><span class="delete">−{file["deleted"]}</span>'
        )
        rows.append(f'<li><code>{esc(label)}</code><span class="file-count">{counts}</span></li>')
    lines = []
    for line in report["diff"].splitlines():
        kind = "context"
        if line.startswith("+") and not line.startswith("+++"):
            kind = "addition"
        elif line.startswith("-") and not line.startswith("---"):
            kind = "deletion"
        elif line.startswith(("@@", "diff --git", "index ")):
            kind = "hunk"
        lines.append(f'<span class="diff-line {kind}">{esc(line) or " "}</span>')
    truncated = (
        '<p class="visual-note">Diff display truncated at 250 KB.</p>'
        if report["diff_truncated"]
        else ""
    )
    return f'<div class="file-panel"><ul class="file-list">{"".join(rows) or "<li>No file changes.</li>"}</ul><details class="code-details"><summary>Read unified diff</summary><pre class="code-diff">{"".join(lines)}</pre></details>{truncated}</div>'


def _table_name(name):
    return " ".join(name.splitlines()).replace("\\", "\\\\").replace("|", "\\|")


def command_table(comparisons, heading):
    lines = [
        f"| {heading} | Base | Head | Change |",
        "| --- | --- | --- | --- |",
    ]
    for check in comparisons:
        name = _table_name(check["name"])
        lines.append(
            f"| {name} | {check['base']['status']} | {check['head']['status']} | {check['transition']} |"
        )
    return lines


def visual_table(pages):
    lines = [
        "| Page | Base capture | Head capture | Result | Pixels changed |",
        "| --- | --- | --- | --- | --- |",
    ]
    for page in pages:
        status = page["status"]
        ratio = "—"
        if status != "incomplete":
            ratio = f"{page['changed_ratio']:.2%}"
            details = []
            if page["dimensions_changed"]:
                details.append("dimensions changed")
            errors = len(page["head"]["errors"])
            if errors:
                details.append(f"head browser errors: {errors}")
            if details:
                status += f" ({', '.join(details)})"
        lines.append(
            f"| {_table_name(page['name'])} | {page['base']['status']} | "
            f"{page['head']['status']} | {status} | {ratio} |"
        )
    return lines


def markdown(report):
    lines = [
        f"## PatchVista · {report['title']}",
        "",
        f"**Result:** {report['verdict']}",
        f"**Revisions:** `{report['base']['sha'][:8]}` → `{report['head']['sha'][:8]}`",
        "",
    ]
    if report.get("setup"):
        lines += command_table(report["setup"], "Setup step") + [""]
    if report["checks"]:
        lines += command_table(report["checks"], "Check") + [""]
    if report["pages"]:
        lines += visual_table(report["pages"]) + [""]
    lines += [
        f"{len(report['files'])} changed files · {len(report['pages'])} visual comparisons",
        "",
        "Results describe the configured checks on committed snapshots; human review remains necessary.",
    ]
    return "\n".join(lines) + "\n"


def write_report(report, output):
    template = files("patchvista").joinpath("templates/report.html").read_text(encoding="utf-8")
    descriptions = {
        "passed": (
            "Configured checks passed.",
            "The head revision passed its commands and stayed within configured visual thresholds.",
        ),
        "review": (
            "Ready for a closer look.",
            "The test evidence is collected. Review the highlighted visual changes before you approve.",
        ),
        "failed": (
            "A check needs attention.",
            "At least one command failed on the head revision. Review the captured output below.",
        ),
        "incomplete": (
            "More evidence is needed.",
            "Some evidence is missing. Review the setup, commands and screenshots below.",
        ),
    }
    headline, description = descriptions[report["verdict"]]
    passed = sum(check["head"]["status"] == "passed" for check in report["checks"])
    added = sum(file["added"] for file in report["files"])
    deleted = sum(file["deleted"] for file in report["files"])
    setup = command_cards(report.get("setup", []))
    summary = markdown(report)
    mapping = {
        "TITLE": esc(report["title"]),
        "REPO": esc(report["repository"]),
        "VERDICT": badge(report["verdict"]),
        "HEADLINE": esc(headline),
        "DESCRIPTION": esc(description),
        "CREATED": esc(report["created_at"][:16].replace("T", " ") + " UTC"),
        "DURATION": f"{report['duration']:.1f}s",
        "FILES_COUNT": str(len(report["files"])),
        "ADDITIONS": str(added),
        "DELETIONS": str(deleted),
        "CHECKS_COUNT": str(len(report["checks"])),
        "COMMANDS_COUNT": str(len(report.get("setup", [])) + len(report["checks"])),
        "CHECKS_PASSED": str(passed),
        "PAGES_COUNT": str(len(report["pages"])),
        "CHANGED_PAGES": str(sum(p["status"] == "review" for p in report["pages"])),
        "SETUP": '<div class="section-label"><h2>Setup steps</h2></div>' + setup if setup else "",
        "CHECKS": command_cards(report["checks"])
        or '<div class="empty">No checks configured.</div>',
        "PAGES": pages_html(report, output),
        "CODE": code_html(report),
        "DATA": json.dumps(report, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace("&", "\\u0026"),
        "MARKDOWN": json.dumps(summary, ensure_ascii=False).replace("<", "\\u003c"),
    }
    for label in ("base", "head"):
        ref = report[label]
        mapping[label.upper() + "_SHA"] = esc(ref["sha"][:8])
        mapping[label.upper() + "_SUBJECT"] = esc(ref["subject"])
        mapping[label.upper() + "_REF"] = esc(ref["ref"])
    template = re.sub(r"\{\{([A-Z_]+)\}\}", lambda match: mapping[match.group(1)], template)
    (output / "index.html").write_text(template, encoding="utf-8")
    (output / "summary.md").write_text(summary, encoding="utf-8")
