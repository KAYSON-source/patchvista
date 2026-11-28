"""Build a reproducible two-commit project with an observable pricing fix."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from .config import PatchVistaError
from .runner import run

TESTS = """import unittest
from pricing import total

class PricingTests(unittest.TestCase):
    def test_discount_is_subtracted(self):
        self.assertEqual(total(240, 20), 192)

    def test_zero_discount(self):
        self.assertEqual(total(240, 0), 240)

    def test_total_cannot_be_negative(self):
        self.assertEqual(total(100, 150), 0)

if __name__ == "__main__":
    unittest.main()
"""

STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f5f5f2;color:#222b2a;font:14px -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}aside{position:absolute;left:0;top:0;bottom:0;width:195px;background:#1d302a;color:#a9bab1;padding:35px 23px}.logo{color:white;font-size:24px;font-weight:650;letter-spacing:-1px;margin-bottom:48px}.menu{padding:13px 12px;margin-bottom:7px;font-size:12px;border-radius:5px}.menu.active{color:#fff;background:#32483e}.aside-bottom{position:absolute;bottom:32px;font-size:11px;line-height:1.8}main{margin-left:195px;padding:35px 46px}.top{display:flex;justify-content:space-between;font-size:11px;color:#8e9791;margin-bottom:38px}.avatar{background:#e7dfd0;border-radius:50%;padding:8px;color:#7f6c50}h1{font-size:30px;letter-spacing:-1px;font-weight:550;margin:8px 0 10px}.intro{color:#8c968e;font-size:12px}.eyebrow{font-size:9px;letter-spacing:2px;color:#88968d}.grid{display:grid;grid-template-columns:1fr 330px;gap:24px;margin-top:32px}.card{background:white;border:1px solid #e5e8e1;border-radius:10px;padding:25px}.card h2{font-size:15px;font-weight:600;margin:0 0 24px}.order{display:flex;gap:15px;align-items:center;padding:18px 0;border-bottom:1px solid #edf0eb}.product{height:70px;width:70px;border-radius:8px;display:grid;place-items:center;background:#e9e3d8;font-size:24px;color:#a78b61}.product.second{background:#dce6df;color:#6e8a73}.item-title{font-weight:600;font-size:12px}.item-detail{font-size:10px;color:#97a097;margin-top:8px}.price{margin-left:auto;font-size:13px}.shipping{margin-top:30px}.shipping h3{font-size:12px;margin-bottom:12px}.address{font-size:11px;color:#8b978e;line-height:1.9}.cost{display:flex;justify-content:space-between;font-size:12px;color:#8c968f;padding:11px 0}.discount{color:DISCOUNTCOLOR}.total{border-top:1px solid #e8ece6;margin-top:12px;padding-top:20px;color:#273e30;font-weight:600}.total strong{font-size:27px;letter-spacing:-1px}.coupon{background:#f4f6f2;border:1px dashed #d7dfd2;border-radius:5px;padding:12px;font-size:10px;color:#879580;margin:20px 0}.coupon b{color:#65795b}.checkout{background:BUTTONCOLOR;color:white;padding:15px;border-radius:6px;border:0;width:100%;font-size:12px}.secure{text-align:center;font-size:9px;color:#a2aba3;padding-top:15px}.note{background:#ecf2ea;color:#71836b;font-size:11px;padding:16px;margin-top:20px;border-radius:6px}.tiny{font-size:9px;color:#a2aba3;margin-top:25px}.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:15px;margin-top:32px}.metric{background:#fff;border:1px solid #e5e8e1;border-radius:9px;padding:22px}.metric span{font-size:10px;color:#93a095}.metric p{font-size:28px;margin:12px 0}.metric small{font-size:10px;color:#59936a}.bar-row{display:flex;gap:13px;align-items:center;margin:24px 0;font-size:11px;color:#8b968e}.bar{height:8px;border-radius:5px;background:#829e78}.table{display:flex;justify-content:space-between;padding:16px 0;border-bottom:1px solid #edf0eb;font-size:11px;color:#849084}.pill{background:#eaf2e6;border-radius:4px;padding:4px 8px;font-size:9px;color:#66815b}
"""


def storefront(fixed, dashboard=False):
    discount, amount = ("−$48.00", "$192.00") if fixed else ("+$48.00", "$288.00")
    style = STYLE.replace("DISCOUNTCOLOR", "#51885b" if fixed else "#ab6961").replace(
        "BUTTONCOLOR", "#3e6346" if fixed else "#a9b49f"
    )
    checkout = f"""<div class="grid"><section class="card"><h2>Your order <span style="float:right;color:#a2aba3;font-size:11px">2 items</span></h2><div class="order"><div class="product">◒</div><div><div class="item-title">Arc desk lamp</div><div class="item-detail">Sand · Qty 1</div></div><span class="price">$160.00</span></div><div class="order"><div class="product second">▱</div><div><div class="item-title">Everyday tray</div><div class="item-detail">Sage · Qty 2</div></div><span class="price">$80.00</span></div><div class="shipping"><h3>Shipping to</h3><div class="address">Demo customer<br>123 Example Lane<br>Sample City, EX 00000</div></div><div class="note">Your order includes complimentary carbon-neutral delivery.</div></section><section class="card"><h2>Order summary</h2><div class="cost"><span>Subtotal</span><span>$240.00</span></div><div class="cost discount"><span>Welcome discount (20%)</span><span>{discount}</span></div><div class="cost"><span>Delivery</span><span>Free</span></div><div class="cost total"><span>Total</span><strong>{amount}</strong></div><div class="coupon">✓ &nbsp; <b>WELCOME20</b> applied</div><button class="checkout">Continue to payment &nbsp; →</button><div class="secure">♧ &nbsp; Secure, encrypted checkout</div><div class="tiny">This is a local demonstration. No payment is collected.</div></section></div>"""
    dashboard_content = f"""<div class="stats"><div class="metric"><span>Today's revenue</span><p>{amount}</p><small>Includes WELCOME20</small></div><div class="metric"><span>Orders</span><p>12</p><small>↑ 3 from yesterday</small></div><div class="metric"><span>Conversion rate</span><p>4.8%</p><small>↑ 0.6% this week</small></div></div><div class="grid"><section class="card"><h2>Sales by collection</h2><div class="bar-row"><span style="width:70px">Lighting</span><div class="bar" style="width:65%"></div></div><div class="bar-row"><span style="width:70px">Accessories</span><div class="bar" style="width:43%;background:#c7d1bd"></div></div><div class="bar-row"><span style="width:70px">Furniture</span><div class="bar" style="width:27%;background:#e3d7c4"></div></div></section><section class="card"><h2>Recent orders</h2><div class="table"><span>#EX-1024</span><b>{amount}</b><span class="pill">Paid</span></div><div class="table"><span>#EX-1023</span><b>$80.00</b><span class="pill">Paid</span></div><div class="tiny">Synthetic demo data · local preview</div></section></div>"""
    title = "Store overview" if dashboard else "Your checkout"
    body = dashboard_content if dashboard else checkout
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Forma · {title}</title><style>{style}</style><body><aside><div class="logo">forma<span style="color:#a9bd8d">.</span></div><div class="eyebrow" style="margin-bottom:20px">YOUR STORE</div><div class="menu {"active" if dashboard else ""}">▦ &nbsp; Overview</div><div class="menu {"active" if not dashboard else ""}">▱ &nbsp; Orders</div><div class="menu">◈ &nbsp; Products</div><div class="menu">♙ &nbsp; Customers</div><div class="menu">⌘ &nbsp; Analytics</div><div class="aside-bottom">Forma Studio<br><span style="color:#738c7b">Demo workspace</span></div></aside><main><header class="top"><span>Workspace &nbsp; / &nbsp; {title}</span><span>Example store &nbsp; <b class="avatar">F</b></span></header><div class="eyebrow">{"BUSINESS AT A GLANCE" if dashboard else "ALMOST THERE"}</div><h1>{title}</h1><p class="intro">{"A little clarity for your everyday business." if dashboard else "Thoughtful essentials. One step closer to your space."}</p>{body}</main></body></html>"""


def create_demo(directory: Path):
    directory.mkdir(parents=True, exist_ok=True)
    if any(directory.iterdir()):
        raise PatchVistaError(f"Demo needs a new or empty directory: {directory}")
    repo = directory / "repository"
    repo.mkdir()

    def git(*args):
        result = subprocess.run(
            [
                "git",
                "-c",
                "core.hooksPath=",
                "-c",
                "commit.gpgsign=false",
                "-c",
                "user.name=PatchVista Demo",
                "-c",
                "user.email=demo@example.invalid",
                "-C",
                str(repo),
                *args,
            ],
            capture_output=True,
            text=True,
        )
        if result.returncode:
            raise PatchVistaError(result.stderr.strip())
        return result.stdout.strip()

    git("init", "-b", "main")
    (repo / "tests").mkdir()
    (repo / "tests" / "test_pricing.py").write_text(TESTS, encoding="utf-8")
    for fixed in (False, True):
        formula = (
            "max(subtotal * (1 - percent / 100), 0)" if fixed else "subtotal * (1 + percent / 100)"
        )
        (repo / "pricing.py").write_text(
            f'"""Compute a discounted order total."""\n\ndef total(subtotal, percent):\n    return round({formula}, 2)\n',
            encoding="utf-8",
        )
        (repo / "index.html").write_text(storefront(fixed, dashboard=True), encoding="utf-8")
        (repo / "checkout.html").write_text(storefront(fixed), encoding="utf-8")
        git("add", ".")
        git(
            "commit",
            "-m",
            "Fix discount calculation and refresh checkout"
            if fixed
            else "Add storefront with initial pricing",
        )
    config = {
        "version": 1,
        "title": "Checkout, verified.",
        "checks": [
            {
                "name": "Pricing regression tests",
                "command": ["{python}", "-m", "unittest", "discover", "-s", "tests", "-v"],
                "timeout": 30,
            }
        ],
        "server": {
            "command": ["{python}", "-m", "http.server", "{port}", "--bind", "127.0.0.1"],
            "timeout": 15,
        },
        "pages": [
            {"name": "Store overview", "path": "/", "wait_for": ".stats"},
            {"name": "Checkout", "path": "/checkout.html", "wait_for": ".checkout"},
        ],
        # Show every deliberate fixture change, regardless of OS font rasterization.
        "visual": {"threshold": 0, "pixel_tolerance": 16},
    }
    (repo / "patchvista.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    return repo, config


def demo(directory, no_visual=False, progress=print):
    repo, config = create_demo(directory)
    if no_visual:
        config["pages"] = []
        config["server"] = None
    return run(repo, "HEAD~1", "HEAD", config, directory / "report", progress)
