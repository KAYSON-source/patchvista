import os
import sys
import time

import pytest

from patchvista.process import expand, run_command


def test_argument_arrays_are_not_shell_commands(tmp_path):
    text = "$(touch should-not-exist); `whoami`"
    result = run_command([sys.executable, "-c", "import sys;print(sys.argv[1])", text], tmp_path, 5)
    assert result["status"] == "passed"
    assert text in result["log"]
    assert not (tmp_path / "should-not-exist").exists()


def test_timeouts_keep_partial_output(tmp_path):
    result = run_command(
        [sys.executable, "-u", "-c", "import time;print('started');time.sleep(30)"], tmp_path, 0.1
    )
    assert result["status"] == "timeout"
    assert "started" in result["log"]


def test_missing_executable_is_an_error(tmp_path):
    result = run_command([str(tmp_path / "missing")], tmp_path, 1)
    assert result["status"] == "error"
    assert result["exit_code"] is None


def test_logs_are_bounded(tmp_path):
    result = run_command([sys.executable, "-c", "print('x'*100000)"], tmp_path, 5)
    assert result["status"] == "passed"
    assert len(result["log"]) < 81_000
    assert "truncated" in result["log"]


def test_expand_preserves_literal_braces():
    assert expand(["{python}", "{port}", "print({'a':1})"], 123) == [
        sys.executable,
        "123",
        "print({'a':1})",
    ]


@pytest.mark.skipif(os.name != "posix", reason="POSIX process group assertion")
def test_timeout_stops_descendants(tmp_path):
    marker = tmp_path / "escaped"
    child = f"import time,pathlib;time.sleep(0.6);pathlib.Path({str(marker)!r}).write_text('bad')"
    parent = f"import subprocess,sys,time;subprocess.Popen([sys.executable,'-c',{child!r}]);time.sleep(30)"
    result = run_command([sys.executable, "-c", parent], tmp_path, 0.1)
    assert result["status"] == "timeout"
    time.sleep(0.8)
    assert not marker.exists()
