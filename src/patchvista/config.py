"""Validate configuration before creating checkouts or executing commands."""

from __future__ import annotations

import json
import math
from pathlib import Path


class PatchVistaError(Exception):
    """An actionable user-facing error."""


def positive(value, name, maximum=86400):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PatchVistaError(f"{name} must be a number.")
    if not math.isfinite(value) or not 0 < value <= maximum:
        raise PatchVistaError(f"{name} must be greater than 0 and at most {maximum}.")
    return value


def command(value, name):
    if (
        not isinstance(value, list)
        or not value
        or any(not isinstance(arg, str) or not arg or "\0" in arg for arg in value)
    ):
        raise PatchVistaError(
            f'{name} must be a nonempty argument array, such as ["python", "-m", "pytest"].'
        )
    return value


def load_config(path: Path):
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise PatchVistaError(f"Cannot read configuration {path}: {exc}") from exc
    return validate_config(raw)


def command_steps(steps, field):
    if not isinstance(steps, list):
        raise PatchVistaError(f"{field} must be an array.")
    normalized = []
    names = set()
    for index, step in enumerate(steps):
        label = f"{field}[{index}]"
        if not isinstance(step, dict) or set(step) - {"name", "command", "timeout"}:
            raise PatchVistaError(f"{label} must contain name, command, and optionally timeout.")
        name = step.get("name")
        if not isinstance(name, str) or not name.strip() or name in names:
            raise PatchVistaError(f"{label} needs a unique, nonempty name.")
        names.add(name)
        normalized.append(
            {
                "name": name,
                "command": command(step.get("command"), f"{label}.command"),
                "timeout": positive(step.get("timeout", 120), f"{label}.timeout"),
            }
        )
    return normalized


def validate_config(raw):
    if not isinstance(raw, dict):
        raise PatchVistaError("Configuration must be a JSON object.")
    unknown = set(raw) - {"version", "title", "setup", "checks", "server", "pages", "visual"}
    if unknown:
        raise PatchVistaError(f"Unknown configuration field(s): {', '.join(sorted(unknown))}")
    if raw.get("version", 1) != 1 or isinstance(raw.get("version"), bool):
        raise PatchVistaError("Only configuration version 1 is supported.")
    config = {"version": 1, "title": raw.get("title", "Change verification")}
    if not isinstance(config["title"], str) or not config["title"].strip():
        raise PatchVistaError("title must be a nonempty string.")
    config["setup"] = command_steps(raw.get("setup", []), "setup")
    config["checks"] = command_steps(raw.get("checks", []), "checks")
    pages = raw.get("pages", [])
    if not isinstance(pages, list):
        raise PatchVistaError("pages must be an array.")
    server = raw.get("server")
    if pages and server is None:
        raise PatchVistaError("pages require a server command for each revision.")
    if server is not None:
        if not isinstance(server, dict) or set(server) - {"command", "timeout", "ready_path"}:
            raise PatchVistaError("server supports command, timeout, and ready_path.")
        server = dict(server)
        server["command"] = command(server.get("command"), "server command")
        if not any("{port}" in arg for arg in server["command"]):
            raise PatchVistaError(
                "server.command must include {port} so revisions use independent ports."
            )
        server["timeout"] = positive(server.get("timeout", 30), "server timeout", 300)
        server["ready_path"] = local_path(server.get("ready_path", "/"), "server.ready_path")
    config["server"] = server
    config["pages"] = []
    names = set()
    for index, page in enumerate(pages):
        if not isinstance(page, dict) or set(page) - {
            "name",
            "path",
            "wait_for",
            "mask",
            "width",
            "height",
            "full_page",
        }:
            raise PatchVistaError(f"pages[{index}] contains an unknown field or is not an object.")
        name = page.get("name", page.get("path"))
        if not isinstance(name, str) or not name.strip() or name in names:
            raise PatchVistaError("Every page needs a unique, nonempty name.")
        names.add(name)
        masks = page.get("mask", [])
        if not isinstance(masks, list) or any(not isinstance(s, str) or not s for s in masks):
            raise PatchVistaError("page.mask must be an array of CSS selectors.")
        width, height = page.get("width", 1280), page.get("height", 800)
        for value in (width, height):
            if type(value) is not int or not 200 <= value <= 3840:
                raise PatchVistaError(
                    "Page width and height must be integers between 200 and 3840."
                )
        if page.get("wait_for") is not None and not isinstance(page["wait_for"], str):
            raise PatchVistaError("page.wait_for must be a CSS selector.")
        if type(page.get("full_page", True)) is not bool:
            raise PatchVistaError("page.full_page must be true or false.")
        config["pages"].append(
            {
                "name": name,
                "path": local_path(page.get("path", "/"), "page.path"),
                "mask": masks,
                "width": width,
                "height": height,
                "wait_for": page.get("wait_for"),
                "full_page": page.get("full_page", True),
            }
        )
    visual = raw.get("visual", {})
    if not isinstance(visual, dict) or set(visual) - {"threshold", "pixel_tolerance"}:
        raise PatchVistaError("visual supports threshold and pixel_tolerance.")
    threshold = visual.get("threshold", 0.01)
    if (
        isinstance(threshold, bool)
        or not isinstance(threshold, (int, float))
        or not math.isfinite(threshold)
        or not 0 <= threshold <= 1
    ):
        raise PatchVistaError("visual.threshold must be a finite ratio from 0 to 1.")
    tolerance = visual.get("pixel_tolerance", 16)
    if type(tolerance) is not int or not 0 <= tolerance <= 255:
        raise PatchVistaError("visual.pixel_tolerance must be an integer from 0 to 255.")
    config["visual"] = {"threshold": threshold, "pixel_tolerance": tolerance}
    return config


def local_path(value, name):
    if (
        not isinstance(value, str)
        or not value.startswith("/")
        or value.startswith("//")
        or "\\" in value
        or any(ord(c) < 32 for c in value)
    ):
        raise PatchVistaError(f"{name} must be a local path beginning with a single /.")
    return value


DEFAULT_CONFIG = {
    "version": 1,
    "title": "Change verification",
    "checks": [
        {
            "name": "Unit tests",
            "command": ["{python}", "-m", "unittest", "discover", "-s", "tests", "-v"],
            "timeout": 120,
        }
    ],
    "pages": [],
}
