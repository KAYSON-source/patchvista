import json

import pytest

from patchvista.cli import main


def test_init_does_not_overwrite(tmp_path):
    path = tmp_path / "patchvista.json"
    assert main(["init", "--config", str(path), "--visual"]) == 0
    config = json.loads(path.read_text())
    assert config["pages"][0]["path"] == "/"
    before = path.read_text()
    assert main(["init", "--config", str(path)]) == 2
    assert path.read_text() == before


def test_missing_config_returns_usage_error(tmp_path):
    assert main(["run", "--base", "HEAD", "--config", str(tmp_path / "missing.json")]) == 2


@pytest.mark.parametrize(
    ("config", "field"),
    [
        ({"checks": [{"name": "Tests", "command": ["python"], "timeout": 10**400}]}, "timeout"),
        ({"visual": {"threshold": 10**400}}, "visual.threshold"),
    ],
)
def test_oversized_config_numbers_return_usage_error(tmp_path, capsys, config, field):
    path = tmp_path / "patchvista.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    assert main(["run", "--base", "HEAD", "--config", str(path)]) == 2
    assert field in capsys.readouterr().err


def test_cli_runs_real_revisions(repo, tmp_path):
    path, base, head, _ = repo
    config = path / "patchvista.json"
    config.write_text(
        json.dumps({"checks": [{"name": "Tests", "command": ["{python}", "result.py"]}]})
    )
    args = ["run", "--repo", str(path), "--config", str(config), "--base", base, "--head", head]
    assert main([*args, "--output", str(tmp_path / "passing")]) == 0
    assert (
        main(
            [
                "run",
                "--repo",
                str(path),
                "--base",
                head,
                "--head",
                base,
                "--output",
                str(tmp_path / "failing"),
            ]
        )
        == 1
    )
    config.write_text(
        json.dumps(
            {
                "setup": [{"name": "Prepare", "command": ["{python}", "result.py"]}],
                "checks": [{"name": "Tests", "command": ["{python}", "-c", "pass"]}],
            }
        )
    )
    assert main([*args, "--output", str(tmp_path / "blocked")]) == 2


def test_demo_without_visual_dependencies(tmp_path):
    output = tmp_path / "demo"
    assert main(["demo", "--no-visual", "--output", str(output)]) == 0
    report = json.loads((output / "report" / "report.json").read_text())
    assert report["checks"][0]["transition"] == "improved"
    assert report["pages"] == []
    assert main(["demo", "--no-visual", "--output", str(output)]) == 2


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert "0.2.1" in capsys.readouterr().out
