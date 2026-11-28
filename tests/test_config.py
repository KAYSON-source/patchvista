import math

import pytest

from patchvista.config import PatchVistaError, validate_config


@pytest.mark.parametrize(
    "raw",
    [
        [],
        {"version": 2},
        {"version": True},
        {"typo": 1},
        {"title": ""},
        {"checks": "test"},
        {"checks": [{"name": "a", "command": "echo a"}]},
        {"checks": [{"name": "a", "command": []}]},
        {"checks": [{"name": "a", "command": ["echo"], "timeout": math.inf}]},
        {"checks": [{"name": "a", "command": ["echo"], "timeout": True}]},
        {"checks": [{"name": "a", "command": ["echo"]}, {"name": "a", "command": ["echo"]}]},
        {"visual": {"threshold": math.nan}},
        {"visual": {"threshold": 1.1}},
        {"visual": {"pixel_tolerance": -1}},
        {"visual": {"pixel_tolerance": True}},
        {"pages": [{"path": "/"}]},
        {"server": {"command": ["serve"]}},
    ],
)
def test_invalid_configuration_is_rejected(raw):
    with pytest.raises(PatchVistaError):
        validate_config(raw)


@pytest.mark.parametrize("path", ["https://example.com", "//example.com", "/\\example.com", "/\n"])
def test_pages_cannot_specify_remote_urls(path):
    with pytest.raises(PatchVistaError):
        validate_config({"server": {"command": ["serve", "{port}"]}, "pages": [{"path": path}]})


def test_defaults_and_visual_config():
    config = validate_config(
        {
            "checks": [{"name": "Test", "command": ["{python}", "test.py"]}],
            "server": {"command": ["serve", "{port}"]},
            "pages": [{"name": "Home", "path": "/", "mask": [".clock"]}],
        }
    )
    assert config["checks"][0]["timeout"] == 120
    assert config["pages"][0]["width"] == 1280
    assert config["pages"][0]["mask"] == [".clock"]
