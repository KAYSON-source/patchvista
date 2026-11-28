from __future__ import annotations

import subprocess

import pytest


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "project"
    path.mkdir()

    def git(*args):
        return (
            subprocess.check_output(
                [
                    "git",
                    "-c",
                    "core.hooksPath=",
                    "-c",
                    "commit.gpgsign=false",
                    "-c",
                    "user.name=Test",
                    "-c",
                    "user.email=test@example.invalid",
                    "-C",
                    str(path),
                    *args,
                ],
                stderr=subprocess.STDOUT,
            )
            .decode()
            .strip()
        )

    git("init", "-b", "main")
    (path / "result.py").write_text("raise SystemExit(1)\n")
    git("add", ".")
    git("commit", "-m", "Base revision")
    base = git("rev-parse", "HEAD")
    (path / "result.py").write_text("print('fixed')\n")
    git("add", ".")
    git("commit", "-m", "Head revision")
    head = git("rev-parse", "HEAD")
    return path, base, head, git
