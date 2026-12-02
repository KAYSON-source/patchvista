import json
import os

import pytest

from patchvista.visual import compare_images

Image = pytest.importorskip("PIL.Image")


def test_pixel_tolerance_and_highlight(tmp_path):
    base, head, diff = (tmp_path / name for name in ("base.png", "head.png", "diff.png"))
    Image.new("RGB", (10, 10), (100, 100, 100)).save(base)
    after = Image.new("RGB", (10, 10), (110, 100, 100))
    after.putpixel((3, 3), (200, 100, 100))
    after.save(head)
    result = compare_images(base, head, diff, tolerance=16)
    assert result["changed_pixels"] == 1
    assert result["changed_ratio"] == 0.01
    assert not result["dimensions_changed"]
    assert diff.exists()


def test_dimensions_are_recorded_even_for_blank_pages(tmp_path):
    base, head, diff = (tmp_path / name for name in ("base.png", "head.png", "diff.png"))
    Image.new("RGB", (10, 10), "white").save(base)
    Image.new("RGB", (10, 20), "white").save(head)
    result = compare_images(base, head, diff)
    assert result["dimensions_changed"]
    assert result["base_size"] == [10, 10]
    assert result["head_size"] == [10, 20]


@pytest.mark.visual
@pytest.mark.skipif(
    os.environ.get("PATCHVISTA_BROWSER_TESTS") != "1",
    reason="Set PATCHVISTA_BROWSER_TESTS=1 with Chromium installed",
)
def test_demo_and_report_controls(tmp_path):
    from playwright.sync_api import sync_playwright

    from patchvista.demo import demo

    output = tmp_path / "demo"
    report = demo(output, progress=lambda _: None)
    assert report["verdict"] == "review"
    assert report["checks"][0]["transition"] == "improved"
    assert len(report["pages"]) == 2
    assert all(page["status"] == "review" for page in report["pages"])
    assert all(page["changed_pixels"] > 0 for page in report["pages"])
    summary = (output / "report" / "summary.md").read_text(encoding="utf-8")
    for comparison in report["pages"]:
        assert (
            f"| {comparison['name']} | captured | captured | review | "
            f"{comparison['changed_ratio']:.2%} |"
        ) in summary
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chromium")
        page = browser.new_page(viewport={"width": 1440, "height": 1100})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto((output / "report" / "index.html").as_uri())
        assert page.title() == "Checkout, verified. · PatchVista"
        assert json.loads(page.locator("#summary-data").text_content()) == summary
        page.get_by_role("button", name="Screenshots 2").click()
        assert page.locator("#checks").is_hidden()
        assert page.locator("#visual").is_visible()
        page.get_by_role("button", name="Diff", exact=True).first.click()
        assert page.locator(".diff-image").first.is_visible()
        assert page.locator(".comparison").first.is_hidden()
        page.get_by_role("button", name="Compare", exact=True).first.click()
        slider = page.get_by_role("slider").first
        slider.fill("75")
        slider.dispatch_event("input")
        assert (
            page.locator(".comparison").first.evaluate(
                "element => element.style.getPropertyValue('--split')"
            )
            == "75%"
        )
        with page.expect_download() as download:
            page.get_by_role("button", name="Export JSON").click()
        assert download.value.suggested_filename == "patchvista-report.json"
        page.get_by_role("button", name="Copy PR summary").click()
        page.wait_for_function(
            "document.querySelector('.toast').textContent.includes('summary') || document.querySelector('.toast').textContent.includes('Summary')"
        )
        page.get_by_role("button", name="All evidence", exact=True).click()
        assert page.locator("#checks").is_visible()
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors
        browser.close()


@pytest.mark.visual
@pytest.mark.skipif(
    os.environ.get("PATCHVISTA_BROWSER_TESTS") != "1", reason="Set PATCHVISTA_BROWSER_TESTS=1"
)
def test_failed_preview_produces_incomplete_evidence(repo, tmp_path):
    from patchvista.runner import run

    path, base, head, git = repo
    before = git("worktree", "list", "--porcelain")
    config = {
        "server": {"command": ["{python}", "-c", "raise SystemExit(3)", "{port}"], "timeout": 2},
        "pages": [{"name": "Home", "path": "/"}],
    }
    report = run(path, base, head, config, tmp_path / "report", progress=lambda _: None)
    assert report["verdict"] == "incomplete"
    assert "before it was ready" in report["pages"][0]["base"]["error"]
    assert git("worktree", "list", "--porcelain") == before


@pytest.mark.visual
@pytest.mark.skipif(
    os.environ.get("PATCHVISTA_BROWSER_TESTS") != "1", reason="Set PATCHVISTA_BROWSER_TESTS=1"
)
@pytest.mark.parametrize("captured, skipped", [("head", "base"), ("base", "head")])
def test_incomplete_report_embeds_the_available_screenshot(repo, tmp_path, captured, skipped):
    from playwright.sync_api import sync_playwright

    from patchvista.runner import run

    path, base, head, _ = repo
    if captured == "base":
        base, head = head, base
    config = {
        "setup": [{"name": "Prepare preview", "command": ["{python}", "result.py"]}],
        "server": {
            "command": ["{python}", "-m", "http.server", "{port}", "--bind", "127.0.0.1"],
        },
        "pages": [{"name": "Home", "path": "/"}],
    }
    output = tmp_path / "report"
    report = run(path, base, head, config, output, progress=lambda _: None)
    assert report["verdict"] == "incomplete"
    evidence = report["pages"][0]
    assert evidence[captured]["status"] == "captured"
    assert evidence[skipped]["status"] == "skipped"

    # The offline HTML keeps the image after the original PNG is removed.
    (output / evidence[captured]["image"]).unlink()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chromium")
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.goto((output / "index.html").as_uri())
        card = page.locator("#visual article")
        image = card.get_by_role("img", name=f"Home ({captured.upper()} screenshot)")
        assert image.is_visible()
        assert image.evaluate("element => element.complete && element.naturalWidth > 0")
        assert card.get_by_text("Skipped because setup step", exact=False).is_visible()
        assert card.get_by_role("slider").count() == 0
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        browser.close()
