import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event

import pytest

from patchvista import runner
from patchvista.config import PatchVistaError
from patchvista.git import changes, checkouts, git, resolve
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


def test_setup_blocks_only_the_affected_revision(repo, tmp_path, monkeypatch):
    path, base, head, git = repo
    worktrees = git("worktree", "list", "--porcelain")
    captures = []

    def capture(cwd, label, config, output):
        assert (cwd / "ready").is_file()
        captures.append(label)
        return [{"name": "Home", "path": "/", "status": "captured"}]

    monkeypatch.setattr(runner, "require_visual", lambda: None)
    monkeypatch.setattr(runner, "capture_revision", capture)
    config = {
        "setup": [
            {"name": "Prepare", "command": ["{python}", "result.py"]},
            {
                "name": "Build",
                "command": ["{python}", "-c", "from pathlib import Path; Path('ready').touch()"],
            },
        ],
        "checks": [
            {
                "name": "Verify",
                "command": [
                    "{python}",
                    "-c",
                    "from pathlib import Path; assert Path('ready').is_file()",
                ],
            }
        ],
        "server": {"command": ["unused", "{port}"]},
        "pages": [{"name": "Home", "path": "/"}],
    }
    output = tmp_path / "report"
    report = run(path, base, head, config, output, progress=lambda _: None)

    assert report["verdict"] == "incomplete"
    assert report["setup"][0]["base"]["status"] == "failed"
    assert report["setup"][0]["base"]["exit_code"] == 1
    assert report["setup"][0]["head"]["status"] == "passed"
    for comparison in (report["setup"][1], report["checks"][0]):
        assert comparison["base"]["status"] == "skipped"
        assert comparison["base"]["exit_code"] is None
        assert "Prepare" in comparison["base"]["log"]
        assert comparison["head"]["status"] == "passed"
        assert comparison["transition"] == "inconclusive"
    assert report["pages"][0]["base"]["status"] == "skipped"
    assert report["pages"][0]["status"] == "incomplete"
    assert captures == ["head"]
    assert not (path / "ready").exists()
    assert git("worktree", "list", "--porcelain") == worktrees
    data = json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert data["setup"] == report["setup"]
    html = (output / "index.html").read_text(encoding="utf-8")
    assert "<h2>Setup steps</h2>" in html
    assert "Skipped because setup step" in html
    summary = (output / "summary.md").read_text(encoding="utf-8")
    assert "| Prepare | failed | passed | improved |" in summary
    assert "| Verify | skipped | passed | inconclusive |" in summary
    assert "| Home | skipped | captured | incomplete | — |" in summary


def test_no_evidence_is_never_a_pass(repo, tmp_path):
    path, base, head, _ = repo
    config = {"setup": [{"name": "Prepare", "command": ["{python}", "-c", "pass"]}]}
    result = run(path, base, head, config, tmp_path / "report", progress=lambda _: None)
    assert result["setup"][0]["transition"] == "passing"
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


def test_concurrent_run_cannot_claim_the_same_output(repo, tmp_path, monkeypatch):
    path, base, head, _ = repo
    output = tmp_path / "report"
    output.mkdir()
    started, finish = Event(), Event()

    def pause_first_run(repo_path, base_sha, head_sha):
        if base_sha == base:
            started.set()
            assert finish.wait(timeout=10)
        return changes(repo_path, base_sha, head_sha)

    monkeypatch.setattr(runner, "changes", pause_first_run)
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(run, path, base, head, CONFIG, output, lambda _: None)
        try:
            assert started.wait(timeout=10)
            with pytest.raises(PatchVistaError, match="in use"):
                run(path, head, base, CONFIG, output, progress=lambda _: None)
        finally:
            finish.set()
        assert first.result(timeout=10)["verdict"] == "passed"

    assert {entry.name for entry in output.iterdir()} == {"index.html", "report.json", "summary.md"}


def test_failed_run_releases_empty_output(repo, tmp_path, monkeypatch):
    path, base, head, _ = repo
    output = tmp_path / "report"

    def fail_to_read_diff(*args):
        raise PatchVistaError("Could not read diff")

    with monkeypatch.context() as patch:
        patch.setattr(runner, "changes", fail_to_read_diff)
        with pytest.raises(PatchVistaError, match="Could not read diff"):
            run(path, base, head, CONFIG, output, progress=lambda _: None)

    assert list(output.iterdir()) == []
    assert run(path, base, head, CONFIG, output, progress=lambda _: None)["verdict"] == "passed"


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


@pytest.mark.parametrize("run_failed", [False, True])
def test_worktree_cleanup_continues_after_remove_error(repo, monkeypatch, caplog, run_failed):
    path, base, head, list_git = repo
    removed = []

    def git_with_remove_error(repo_path, *args):
        if args[:2] == ("worktree", "remove"):
            label = Path(args[-1]).name
            removed.append(label)
            if label == "head":
                raise PatchVistaError("Head is busy")
        return git(repo_path, *args)

    monkeypatch.setattr("patchvista.git.git", git_with_remove_error)
    message = "Verification failed" if run_failed else "Head is busy"
    with pytest.raises(PatchVistaError, match=message):
        with checkouts(path, base, head):
            if run_failed:
                raise PatchVistaError("Verification failed")

    assert removed == ["head", "base"]
    assert not any(
        line.endswith("/base") for line in list_git("worktree", "list", "--porcelain").splitlines()
    )
    if run_failed:
        assert "Head is busy" in caplog.text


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
