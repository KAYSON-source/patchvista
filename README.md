<div align="center">

# PatchVista

**Test two revisions. See the difference. Share the evidence.**

Git changes, before/after test results, and page screenshots in one portable report.

[简体中文](README.zh-CN.md) · [Configuration](docs/configuration.md) · [Example report](docs/demo.html) · [Contributing](CONTRIBUTING.md)

</div>

![A real PatchVista report with test results and visual comparisons](docs/report-desktop.png)

## What it does

An AI coding agent finishes a task. You still need to inspect the result.
PatchVista gives that review a single home:

- **Two real snapshots.** Run the same configured commands on base and head in
  detached Git worktrees. Your original checkout stays intact.
- **Observable outcomes.** Passing checks, improvements, regressions, timeouts and
  execution errors are shown separately.
- **Per-revision setup.** Run installs and builds before collecting evidence.
  The report shows which setup step blocked a revision and why.
- **Visual evidence.** Start each revision's local preview, capture matching pages,
  and inspect a before/after slider or highlighted pixel differences.
- **Portable reports.** A self-contained HTML file, structured JSON and Markdown
  PR summary. Images are embedded; the HTML needs no server or internet.
- **No AI service required.** Core checks use the standard library; visual checks
  use Playwright and Pillow. No API key, account or telemetry.

Results describe the configured checks; they do not certify semantic correctness
or automatically approve a pull request.

## Try the demo

Requires **Python 3.10+** and **Git 2.30+**. PatchVista installs from source and is not
published on PyPI.

```bash
git clone https://github.com/KAYSON-source/patchvista.git
cd patchvista
python3 -m venv .venv
source .venv/bin/activate
pip install ".[visual]"
python -m playwright install chromium
patchvista demo --open
```

On Windows use `py -m venv .venv`, then `.venv\Scripts\Activate.ps1` in PowerShell.
Local verification was performed on macOS / Python 3.12. Linux and Windows are
included in the CI configuration; see the actual checks for their results.

The demo creates a storefront with two real commits. The base mistakenly adds a
discount; head subtracts it correctly. Three tests run on each version and two
pages are captured:

```text
base · Pricing regression tests … failed
head · Pricing regression tests … passed
Result: REVIEW · 3 changed files
Report: demo-output/report/index.html
```

`REVIEW` means visual changes need your attention. Open the report and drag the
sliders. The storefront uses synthetic data and collects no payments. To rerun,
choose a new directory: `patchvista demo --output demo-2 --open`.

For command checks without browser dependencies, install `pip install .` and run
`patchvista demo --no-visual`.

## Check your own project

In a trusted Git repository:

```bash
patchvista init
# Edit patchvista.json with your project's actual test commands.
patchvista run --base main --head HEAD --open
```

Commit your changes first: only committed snapshots are compared. Configuration
is read from your current checkout. `patchvista init --visual` creates a static
preview example; [full configuration and Vite examples](docs/configuration.md)
describe commands, masks, readiness selectors and screenshot sizes.

```json
{
  "version": 1,
  "title": "Checkout verification",
  "checks": [
    {"name": "Tests", "command": ["{python}", "-m", "pytest", "-q"], "timeout": 120}
  ],
  "server": {
    "command": ["{python}", "-m", "http.server", "{port}", "--bind", "127.0.0.1"],
    "timeout": 30
  },
  "pages": [{"name": "Checkout", "path": "/checkout.html", "mask": [".timestamp"]}],
  "visual": {"threshold": 0.01, "pixel_tolerance": 16}
}
```

Commands are argument arrays, not shell strings. `{python}` is the interpreter
running PatchVista; `{port}` is a free loopback port. Checks run sequentially in
each revision. Add a `setup` array for prerequisites such as
`{"name": "Install dependencies", "command": ["npm", "ci"], "timeout": 180}`.
If a setup step fails, the report captures its output and marks that revision's
remaining steps, checks and screenshots as skipped. The other revision still runs.

## Output and exit codes

```text
.patchvista/<timestamp>/
├── index.html     # Self-contained, interactive report
├── report.json    # Versioned evidence schema
├── summary.md     # Paste into a PR
└── images/        # Original screenshots and highlighted diffs
```

| Result | Meaning | Exit |
| --- | --- | --- |
| `passed` | Head commands passed; pages stayed within configured thresholds | `0` |
| `review` | Pixel differences, size changes or head browser errors need review | `0` |
| `failed` | At least one command failed on head | `1` |
| `incomplete` | Missing evidence, setup failure, timeout, execution/preview error or no checks | `2` |

Use `--fail-on-visual` to make `review` exit `1`. Invalid configuration and unknown
revisions exit `2`. Give each concurrent run its own output directory. An
output directory already in use or containing files causes exit `2`.

## Scope

- Worktrees isolate files, **not OS permissions**. Commands and previews use the
  current user's permissions and inherited environment. Use trusted projects or
  disposable runners without production credentials.
- Dependencies, databases and services must be provided by your project. Untracked
  `.env` files and dependency folders are not copied into worktrees.
- Failed→passed means **observed improvement**. Tests can change between commits,
  so it does not prove a regression test distinguishes a fix.
- Pixel diffs depend on fonts, browser version, viewport and dynamic content. Mask
  timestamps and keep rendering stable. Changes are signals for human review.
- Displayed command logs are limited to 80 KB; diff display is limited to 250 KB.
  Comparison errors remain visible as incomplete evidence.
- Reports contain diffs, logs and screenshots. Inspect before sharing: automatic
  secret redaction is not included.
- PatchVista attempts to remove both temporary worktrees when a run ends and
  reports cleanup failures. A failed cleanup or forced termination can leave
  stale entries in `git worktree list`.

## CI and development

```bash
pip install -e ".[visual,dev]"
python -m playwright install chromium
ruff check .
ruff format --check .
pytest -m "not visual"
PATCHVISTA_BROWSER_TESTS=1 pytest --cov=patchvista --cov-fail-under=85
python -m build
```

In PowerShell, set `$env:PATCHVISTA_BROWSER_TESTS="1"` first. Browser tests exercise
real captures, preview failure, filters, sliders, JSON export and a mobile layout.
Core tests cover source preservation, process timeouts, renamed/binary files and
HTML escaping. The included workflow runs core tests on three operating systems
and browser tests on Linux.

For your own CI, install a reviewed immutable commit of PatchVista, fetch enough
history, run `patchvista run --base origin/main --output evidence`, and upload the
`evidence/` directory with your artifact uploader even when checks fail.

## Roadmap

- [x] Git snapshots and before/after command results
- [x] Local previews, masks and screenshot diffs
- [x] Portable reports and reproducible demo
- [x] Named setup steps
- [ ] Per-project environments
- [ ] User assertions for intended page behavior
- [ ] CI annotations and report history

MIT licensed. Built with AI assistance; inspect the executable tests, demo and
documented limitations before using the evidence in a review.
