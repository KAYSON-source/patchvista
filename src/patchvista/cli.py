"""Command-line entry points."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import webbrowser
from pathlib import Path

from . import __version__
from .config import DEFAULT_CONFIG, PatchVistaError, load_config
from .demo import demo
from .runner import run


def parser():
    root = argparse.ArgumentParser(
        prog="patchvista",
        description="Test two Git revisions. Capture visual changes. Share one report.",
    )
    root.add_argument("--version", action="version", version=f"PatchVista {__version__}")
    commands = root.add_subparsers(dest="command", required=True)
    init = commands.add_parser(
        "init", help="Create a starter JSON configuration without executing project code."
    )
    init.add_argument("--config", type=Path, default=Path("patchvista.json"))
    init.add_argument(
        "--visual", action="store_true", help="Include a static preview server and a page example."
    )
    check = commands.add_parser(
        "run", help="Collect evidence on two committed snapshots of a trusted repository."
    )
    check.add_argument("--repo", type=Path, default=Path.cwd())
    check.add_argument("--base", required=True, help="Base commit, branch, or tag.")
    check.add_argument(
        "--head", default="HEAD", help="Head commit, branch, or tag (default: HEAD)."
    )
    check.add_argument(
        "--config",
        type=Path,
        help="Defaults to REPO/patchvista.json; read from your current checkout.",
    )
    check.add_argument("--output", type=Path, help="New or empty output directory.")
    check.add_argument(
        "--fail-on-visual", action="store_true", help="Exit 1 when visual review is required."
    )
    check.add_argument(
        "--open", action="store_true", help="Open the finished HTML report in your browser."
    )
    example = commands.add_parser(
        "demo", help="Generate and verify a self-contained demo with two real commits."
    )
    example.add_argument("--output", type=Path, default=Path("demo-output"))
    example.add_argument(
        "--no-visual", action="store_true", help="Run the demo without browser dependencies."
    )
    example.add_argument("--open", action="store_true")
    return root


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "init":
            if args.config.exists():
                raise PatchVistaError(f"Configuration already exists: {args.config}")
            config = json.loads(json.dumps(DEFAULT_CONFIG))
            if args.visual:
                config.update(
                    {
                        "server": {
                            "command": [
                                "{python}",
                                "-m",
                                "http.server",
                                "{port}",
                                "--bind",
                                "127.0.0.1",
                            ],
                            "timeout": 30,
                        },
                        "pages": [{"name": "Home", "path": "/", "mask": []}],
                        "visual": {"threshold": 0.01, "pixel_tolerance": 16},
                    }
                )
            args.config.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
            print(f"Created {args.config}. Edit the commands and page paths for your project.")
            return 0
        print(f"\nPatchVista {__version__} · collecting change evidence\n", flush=True)
        if args.command == "demo":
            directory = args.output.expanduser().resolve()
            report = demo(directory, args.no_visual)
            output = directory / "report"
        else:
            config_path = args.config or args.repo / "patchvista.json"
            config = load_config(config_path)
            stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
            output = args.output or args.repo / ".patchvista" / stamp
            report = run(args.repo, args.base, args.head, config, output)
        output = output.resolve()
        print(
            f"\nResult: {report['verdict'].upper()} · {len(report['files'])} changed files · {report['duration']:.1f}s"
        )
        print(f"Report: {output / 'index.html'}")
        print(f"JSON:   {output / 'report.json'}\n")
        if args.open:
            webbrowser.open((output / "index.html").as_uri())
        if report["verdict"] == "incomplete":
            return 2
        if report["verdict"] == "failed" or (
            getattr(args, "fail_on_visual", False) and report["verdict"] == "review"
        ):
            return 1
        return 0
    except (PatchVistaError, OSError) as exc:
        print(f"patchvista: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\npatchvista: interrupted; temporary checkouts were cleaned up.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
