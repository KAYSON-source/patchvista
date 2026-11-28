# Execution scope and reporting

PatchVista executes configured commands and project preview code with the current
user's permissions and inherited environment. Git worktrees isolate files, not OS
permissions. Use trusted projects or disposable runners without production secrets.

Reports include source diffs, command logs and screenshots. v0.1 does not redact
secrets automatically. Inspect artifacts before sharing. Reports use inline assets
and escaped text, without remote tracking.

Use private vulnerability reporting on GitHub when available for sensitive issues.
Public reproductions should contain synthetic data and no credentials.
