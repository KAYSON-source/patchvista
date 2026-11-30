"""Bounded command execution and process-group cleanup."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
import time

LOG_LIMIT = 80_000


def expand(argv, port=None):
    # Deliberate replacements preserve braces in user scripts and avoid shell interpolation.
    result = []
    for arg in argv:
        arg = arg.replace("{python}", sys.executable)
        if port is not None:
            arg = arg.replace("{port}", str(port))
        result.append(arg)
    return result


def launch(argv, cwd, output):
    kwargs = {
        "cwd": str(cwd),
        "stdout": output,
        "stderr": subprocess.STDOUT,
        "stdin": subprocess.DEVNULL,
    }
    env = os.environ.copy()
    env.update({"NO_COLOR": "1", "PYTHONUNBUFFERED": "1", "PYTHONDONTWRITEBYTECODE": "1"})
    # A worktree must resolve modules from itself, not a caller-supplied source path.
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    kwargs["env"] = env
    if os.name == "posix":
        kwargs["start_new_session"] = True
    elif os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    return subprocess.Popen(argv, **kwargs)


def stop(process):
    if os.name == "posix":
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            return
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            pass
        # Descendants can outlive the parent (including a shell that has already exited).
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        except PermissionError:
            # The group can become inaccessible after its leader has exited.
            if process.poll() is None:
                raise
        process.wait()
    elif process.poll() is None:
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
        process.wait()


def read_log(output):
    output.flush()
    output.seek(0)
    data = output.read(LOG_LIMIT + 1)
    truncated = len(data) > LOG_LIMIT
    text = data[:LOG_LIMIT].decode("utf-8", errors="replace")
    if truncated:
        text += "\n[Log truncated at 80 KB]"
    return text


def run_command(argv, cwd, timeout):
    started = time.monotonic()
    result = {"command": argv, "status": "error", "exit_code": None, "log": "", "duration": 0}
    with tempfile.TemporaryFile() as output:
        try:
            process = launch(argv, cwd, output)
        except OSError as exc:
            result["log"] = str(exc)
            return result
        try:
            process.wait(timeout=timeout)
            result["status"] = "passed" if process.returncode == 0 else "failed"
        except subprocess.TimeoutExpired:
            result["status"] = "timeout"
        finally:
            stop(process)
        result["exit_code"] = process.returncode
        result["log"] = read_log(output)
        result["duration"] = round(time.monotonic() - started, 3)
    return result
