# Configuration

Run `patchvista init` or `patchvista init --visual`. Configuration is strict JSON;
unknown fields are rejected. `version` defaults to `1`; `title` sets the report title.

## Commands

`setup` and `checks` are optional, ordered arrays. Each entry needs a unique
`name` within its array and a nonempty `command` array. `timeout` defaults to
120 seconds (maximum 86400).

Commands execute without a shell. Use an explicit shell only when shell syntax is
intended. `{python}` expands to the interpreter running PatchVista. No environment
variable expansion is performed in argument strings. Checks run sequentially on
base and then head; later checks still run after a failure to collect evidence.

Each worktree runs `setup` before checks and previews. Use it for commands such
as `npm ci` or a build that produces files your checks need. If a step fails,
times out, or cannot start, that revision's remaining setup, checks and
screenshots are recorded as `skipped` with the name of the blocking step. The
other revision continues. Setup alone does not count as test or visual evidence.

## Local preview and pages

`server.command` must contain `{port}`. It is replaced with a free loopback port.
Bind the preview to `127.0.0.1`. `server.timeout` defaults to 30 seconds (maximum
300). `ready_path` defaults to `/` and must return HTTP 2xx or 3xx. Each revision's
server is stopped after capture.

| Page field | Default | Description |
| --- | --- | --- |
| `name` | Path | Unique name |
| `path` | `/` | Local path beginning with one `/`; no external URLs |
| `width` / `height` | `1280` / `800` | Viewport, integers from 200 to 3840 |
| `full_page` | `true` | Include scrollable content |
| `wait_for` | `null` | CSS selector that must become visible |
| `mask` | `[]` | CSS selectors to mask in screenshots |

Captures use Chromium, en-US, UTC, light mode, device scale 1 and reduced motion.
Animations are disabled and carets hidden. Load timeout is 30 seconds; selector
and screenshot timeout is 15 seconds; fonts have 10 seconds to finish loading.
Head page errors trigger visual review.

If a comparison is incomplete, the HTML report shows each available screenshot
alongside the reason a capture or comparison failed.

The PR summary lists each page's capture status for both revisions, comparison
result, and percentage of pixels changed when the comparison completed. The HTML
report's **Copy PR summary** button uses the same text as `summary.md`.

## Pixel comparison

`visual.pixel_tolerance` defaults to `16` (integer 0–255). A pixel changes when
the maximum RGB channel difference exceeds this value. `visual.threshold`
defaults to `0.01`: more than 1% changed pixels triggers review. Different image
dimensions independently trigger review. Images are padded with white for pixel
comparison, with a maximum canvas of 40 megapixels. Magenta highlights changed
pixels on grayscale head content. This is pixel comparison, not semantic analysis.

## Vite example

```json
{
  "version": 1,
  "title": "Review the settings redesign",
  "setup": [
    {"name": "Install dependencies", "command": ["npm", "ci"], "timeout": 180}
  ],
  "checks": [
    {"name": "Unit tests", "command": ["npm", "run", "test", "--", "--run"], "timeout": 120}
  ],
  "server": {
    "command": ["npm", "run", "dev", "--", "--host", "127.0.0.1", "--port", "{port}", "--strictPort"],
    "timeout": 30
  },
  "pages": [
    {"name": "Settings", "path": "/settings", "wait_for": "main", "mask": ["[data-live-clock]"]},
    {"name": "Mobile home", "path": "/", "width": 390, "height": 844, "full_page": false}
  ],
  "visual": {"threshold": 0.01, "pixel_tolerance": 16}
}
```

Adapt commands to your actual package scripts. Databases, authentication state and
external services are not provisioned by PatchVista.

## Evidence schema

`report.json` has `schema_version: 1`. It contains resolved commit SHAs, Git
metadata, files, unified diff, configuration, commands and screenshot results.
Command records include status, exit code, duration and log. Screenshot paths are
relative to the output folder. HTML embeds all its images and the report data.
The top-level `setup` array uses the same paired result format as `checks`.
Skipped commands carry a reason in `log` and have a null exit code.

Transitions are `passing`, `improved`, `regression`, `still-failing` or
`inconclusive`. Missing commands, timeouts and skipped results are inconclusive. The overall
verdict prioritizes head command failure, then incomplete evidence, then visual
review, then passing evidence. No checks and no pages produces `incomplete`.
