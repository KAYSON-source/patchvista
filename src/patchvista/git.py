"""Git metadata and detached worktrees that preserve the source checkout."""

from __future__ import annotations

import contextlib
import logging
import subprocess
import tempfile
from pathlib import Path

from .config import PatchVistaError


def git(repo, *args):
    try:
        result = subprocess.run(
            ["git", "-c", "core.hooksPath=", "-C", str(repo), *args],
            capture_output=True,
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise PatchVistaError(f"Cannot run Git: {exc}") from exc
    if result.returncode:
        raise PatchVistaError(result.stderr.decode("utf-8", errors="replace").strip())
    return result.stdout


def repository(path):
    return Path(git(path, "rev-parse", "--show-toplevel").decode().strip()).resolve()


def resolve(repo, ref):
    if not isinstance(ref, str) or not ref or ref.startswith("-"):
        raise PatchVistaError("Git revisions must be nonempty and cannot start with '-'.")
    return (
        git(repo, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}").decode().strip()
    )


def revision(repo, sha, ref):
    text = git(repo, "show", "-s", "--format=%s%x00%an%x00%aI", sha).decode(
        "utf-8", errors="replace"
    )
    subject, author, date = text.strip().split("\0", 2)
    return {"sha": sha, "ref": ref, "subject": subject, "author": author, "date": date}


def changes(repo, base, head):
    parts = git(
        repo,
        "diff",
        "--no-ext-diff",
        "--no-textconv",
        "--numstat",
        "-z",
        "--find-renames",
        base,
        head,
        "--",
    ).split(b"\0")
    files = []
    index = 0
    while index < len(parts) and parts[index]:
        added, deleted, name = parts[index].split(b"\t", 2)
        index += 1
        old_path = None
        if not name:
            old_path = parts[index].decode("utf-8", errors="replace")
            name = parts[index + 1]
            index += 2
        files.append(
            {
                "path": name.decode("utf-8", errors="replace"),
                "old_path": old_path,
                "added": int(added) if added != b"-" else 0,
                "deleted": int(deleted) if deleted != b"-" else 0,
                "binary": added == b"-",
            }
        )
    diff = git(
        repo,
        "diff",
        "--no-ext-diff",
        "--no-textconv",
        "--find-renames",
        "--unified=3",
        base,
        head,
        "--",
    )
    return files, diff[:250_000].decode("utf-8", errors="replace"), len(diff) > 250_000


@contextlib.contextmanager
def checkouts(repo, base, head):
    with tempfile.TemporaryDirectory(prefix="patchvista-", ignore_cleanup_errors=True) as directory:
        paths = {}
        completed = False
        try:
            for label, sha in (("base", base), ("head", head)):
                path = Path(directory) / label
                git(repo, "worktree", "add", "--detach", str(path), sha)
                paths[label] = path
            yield paths
            completed = True
        finally:
            cleanup_errors = []
            for label, path in reversed(paths.items()):
                try:
                    git(repo, "worktree", "remove", "--force", str(path))
                except PatchVistaError as exc:
                    cleanup_errors.append(f"Could not remove the temporary {label} worktree. {exc}")
            if cleanup_errors:
                message = "\n".join(cleanup_errors)
                if completed:
                    raise PatchVistaError(message)
                logging.getLogger(__name__).warning("%s", message)
