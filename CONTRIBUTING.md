# Contributing

Focused improvements with reproducible examples are welcome. Check open issues
and PRs before starting. Install `pip install -e ".[visual,dev]"` and Chromium,
then run Ruff and the relevant tests. Include the commands and results in your PR.

Use Python 3.10-compatible syntax. Keep core command checks usable without visual
dependencies. Reports must work offline and escape repository-provided text.
Missing evidence must never become a pass. Add regression coverage when behavior
changes, especially for command/preview failures and process cleanup.

AI-assisted contributions are welcome when disclosed and validated. Explain the
behavior, inspect the diff, run meaningful checks and state limitations. Do not
submit generated changes solely to create contribution activity.

Browser tests require `PATCHVISTA_BROWSER_TESTS=1`. They create temporary
repositories and loopback preview servers, without accounts or API keys.
