import json
import os

import pytest

from patchvista.config import PatchVistaError
from patchvista.git import changes, resolve
from patchvista.runner import run, transition, verdict

CONFIG = {"checks": [{"name": "Behavior", "command": ["{python}", "result.py"], "timeout": 5}]}


def test_two_real_snapshots_and_source_preservation(repo, tmp_path):
    path, base, head, git = repo
    (path / "result.py").write_text("raise RuntimeError('uncommitted')\n")
    (path / "untracked.txt").write_text("keep this")
    before = git("status", "--porcelain")
    worktrees = git("worktree", "list", "--porcelain")
    output = tmp_path / "report"

    result = run(path, base, head, CONFIG, output, progress=lambda _: None)

    assert result["verdict"] == "passed"
    assert result["checks"][0]["transition"] == "improved"
    assert result["checks"][0]["base"]["exit_code"] == 1
    assert result["checks"][0]["head"]["exit_code"] == 0
    assert git("status", "--porcelain") == before
    assert git("worktree", "list", "--porcelain") == worktrees
    assert (path / "untracked.txt").read_text() == "keep this"
    assert "uncommitted" in (path / "result.py").read_text()
    assert json.loads((output / "report.json").read_text())["head"]["sha"] == head
    html = (output / "index.html").read_text()
    assert "Improved" in html and "fixed" in html
    assert "<script src=" not in html


def test_reversed_snapshots_report_a_regression(repo, tmp_path):
    path, base, head, _ = repo
    result = run(path, head, base, CONFIG, tmp_path / "report", progress=lambda _: None)
    assert result["verdict"] == "failed"
    assert result["checks"][0]["transition"] == "regression"


def test_no_evidence_is_never_a_pass(repo, tmp_path):
    path, base, head, _ = repo
    result = run(path, base, head, {}, tmp_path / "report", progress=lambda _: None)
    assert result["verdict"] == "incomplete"


def test_missing_command_is_incomplete(repo, tmp_path):
    path, base, head, _ = repo
    result = run(
        path,
        base,
        head,
        {"checks": [{"name": "Missing", "command": ["patchvista-nonexistent-test-program"]}]},
        tmp_path / "report",
        progress=lambda _: None,
    )
    assert result["verdict"] == "incomplete"
    assert result["checks"][0]["transition"] == "inconclusive"


def test_existing_output_is_not_overwritten(repo, tmp_path):
    path, base, head, _ = repo
    output = tmp_path / "report"
    output.mkdir()
    (output / "index.html").write_text("keep")
    with pytest.raises(PatchVistaError, match="empty directory"):
        run(path, base, head, CONFIG, output)
    assert (output / "index.html").read_text() == "keep"


def test_malicious_html_is_escaped_and_placeholders_are_not_recursive(repo, tmp_path):
    path, base, head, _ = repo
    config = {
        "title": "</title><script>alert(1)</script>{{CODE}}",
        "checks": [
            {
                "name": '<img src=x onerror="alert(1)">',
                "command": ["{python}", "-c", "print('</script><script>alert(2)</script>')"],
            }
        ],
    }
    output = tmp_path / "report"
    run(path, base, head, config, output, progress=lambda _: None)
    html = (output / "index.html").read_text()
    assert "<script>alert(1)</script>" not in html
    assert "<script>alert(2)</script>" not in html
    assert "&lt;img src=x onerror=" in html
    assert "{{CODE}}" in html


@pytest.mark.skipif(os.name == "nt", reason="Tabs are not valid Windows filenames")
def test_git_rename_binary_and_tab_filenames(repo):
    path, base, _, git = repo
    git("mv", "result.py", "renamed\tfile.py")
    (path / "binary.bin").write_bytes(b"\0\x01\x02")
    git("add", ".")
    git("commit", "-m", "Rename and binary")
    previous = git("rev-parse", "HEAD~1")
    files, _, _ = changes(path, previous, git("rev-parse", "HEAD"))
    renamed = next(file for file in files if file["old_path"])
    assert renamed["path"] == "renamed\tfile.py"
    assert renamed["old_path"] == "result.py"
    assert next(file for file in files if file["path"] == "binary.bin")["binary"]


def test_invalid_revision_rejected(repo):
    path, *_ = repo
    for ref in ("--help", "not-a-real-ref"):
        with pytest.raises(PatchVistaError):
            resolve(path, ref)


@pytest.mark.parametrize(
    ("before", "after", "expected"),
    [
        ("failed", "passed", "improved"),
        ("passed", "failed", "regression"),
        ("passed", "passed", "passing"),
        ("failed", "failed", "still-failing"),
        ("error", "passed", "inconclusive"),
        ("failed", "timeout", "inconclusive"),
    ],
)
def test_transition_semantics(before, after, expected):
    assert transition(before, after) == expected


def test_visual_changes_require_review():
    assert verdict([], [{"status": "review"}]) == "review"
    assert verdict([], [{"status": "incomplete"}]) == "incomplete"
    assert verdict([], [{"status": "unchanged"}]) == "passed"
