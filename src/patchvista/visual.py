"""Capture local revision previews and compare pixels deterministically."""

from __future__ import annotations

import contextlib
import socket
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from .config import PatchVistaError
from .process import expand, launch, read_log, stop


def require_visual():
    try:
        import PIL  # noqa: F401
        import playwright.sync_api  # noqa: F401
    except ImportError as exc:
        raise PatchVistaError(
            'Visual checks need: pip install "patchvista[visual]" && python -m playwright install chromium'
        ) from exc


@contextlib.contextmanager
def preview(cwd, config):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryFile() as output:
        try:
            process = launch(expand(config["command"], port), cwd, output)
        except OSError as exc:
            raise PatchVistaError(f"Cannot start preview: {exc}") from exc
        try:
            deadline = time.monotonic() + config["timeout"]
            # Ignore proxy variables for our own loopback readiness check.
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise PatchVistaError(
                        f"Preview exited before it was ready.\n{read_log(output)}"
                    )
                try:
                    with opener.open(origin + config["ready_path"], timeout=0.5) as response:
                        if 200 <= response.status < 400:
                            break
                except (OSError, urllib.error.URLError):
                    pass
                time.sleep(0.1)
            else:
                raise PatchVistaError(
                    f"Preview was not ready within {config['timeout']}s.\n{read_log(output)}"
                )
            yield origin
        finally:
            stop(process)


def capture_revision(cwd, label, config, output):
    from playwright.sync_api import sync_playwright

    results = []
    try:
        with preview(cwd, config["server"]) as origin, sync_playwright() as playwright:
            # Full Chromium uses the modern headless renderer, including on macOS.
            browser = playwright.chromium.launch(channel="chromium")
            try:
                for index, spec in enumerate(config["pages"]):
                    result = {
                        "name": spec["name"],
                        "status": "error",
                        "errors": [],
                        "path": spec["path"],
                    }
                    context = browser.new_context(
                        viewport={"width": spec["width"], "height": spec["height"]},
                        locale="en-US",
                        timezone_id="UTC",
                        color_scheme="light",
                        reduced_motion="reduce",
                        device_scale_factor=1,
                    )
                    try:
                        page = context.new_page()
                        page.on(
                            "pageerror",
                            lambda error, target=result: target["errors"].append(str(error)),
                        )
                        page.set_default_timeout(15_000)
                        response = page.goto(
                            origin + spec["path"], wait_until="load", timeout=30_000
                        )
                        if response is None or response.status >= 400:
                            status = response.status if response else "no response"
                            raise PatchVistaError(f"Page returned {status}: {spec['path']}")
                        if not page.url.startswith(origin + "/"):
                            raise PatchVistaError("Preview redirected outside its local origin.")
                        if spec["wait_for"]:
                            page.locator(spec["wait_for"]).wait_for(state="visible")
                        page.wait_for_function("document.fonts.status === 'loaded'", timeout=10_000)
                        path = output / "images" / f"{index}-{label}.png"
                        path.parent.mkdir(parents=True, exist_ok=True)
                        page.screenshot(
                            path=str(path),
                            full_page=spec["full_page"],
                            animations="disabled",
                            caret="hide",
                            mask=[page.locator(selector) for selector in spec["mask"]],
                        )
                        result.update(
                            {"status": "captured", "image": str(path.relative_to(output))}
                        )
                    except Exception as exc:
                        result["error"] = str(exc)
                    finally:
                        context.close()
                    results.append(result)
            finally:
                browser.close()
    except Exception as exc:
        return [
            {
                "name": p["name"],
                "path": p["path"],
                "status": "error",
                "errors": [],
                "error": str(exc),
            }
            for p in config["pages"]
        ]
    return results


def compare_images(base: Path, head: Path, destination: Path, tolerance=16):
    from PIL import Image, ImageChops, ImageOps

    with Image.open(base) as source:
        before = source.convert("RGB")
    with Image.open(head) as source:
        after = source.convert("RGB")
    width = max(before.width, after.width)
    height = max(before.height, after.height)
    if width * height > 40_000_000:
        raise PatchVistaError("Screenshots exceed the 40 megapixel comparison limit.")
    canvases = []
    for source in (before, after):
        canvas = Image.new("RGB", (width, height), "white")
        canvas.paste(source, (0, 0))
        canvases.append(canvas)
    diff = ImageChops.difference(*canvases)
    red, green, blue = diff.split()
    maximum = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    mask = maximum.point(lambda value: 255 if value > tolerance else 0)
    changed = mask.histogram()[255]
    background = ImageOps.grayscale(canvases[1]).convert("RGB")
    highlight = Image.new("RGB", (width, height), "#dd43b6")
    painted = Image.blend(background, highlight, 0.65)
    overlay = Image.composite(painted, background, mask)
    destination.parent.mkdir(parents=True, exist_ok=True)
    overlay.save(destination)
    return {
        "changed_pixels": changed,
        "total_pixels": width * height,
        "changed_ratio": changed / (width * height),
        "dimensions_changed": before.size != after.size,
        "base_size": list(before.size),
        "head_size": list(after.size),
    }


def compare_pages(base_pages, head_pages, config, output):
    results = []
    for index, (before, after) in enumerate(zip(base_pages, head_pages, strict=True)):
        result = {
            "name": before["name"],
            "path": before["path"],
            "base": before,
            "head": after,
            "status": "incomplete",
        }
        if before["status"] == "captured" and after["status"] == "captured":
            try:
                destination = output / "images" / f"{index}-diff.png"
                result.update(
                    compare_images(
                        output / before["image"],
                        output / after["image"],
                        destination,
                        config["visual"]["pixel_tolerance"],
                    )
                )
                result["diff_image"] = str(destination.relative_to(output))
                result["status"] = (
                    "review"
                    if (
                        result["changed_ratio"] > config["visual"]["threshold"]
                        or result["dimensions_changed"]
                        or after["errors"]
                    )
                    else "unchanged"
                )
            except Exception as exc:
                result["error"] = str(exc)
        results.append(result)
    return results
