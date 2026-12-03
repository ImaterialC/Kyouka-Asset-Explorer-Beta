"""Cancellable, bounded execution of external converter processes."""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import time
from typing import Any, Sequence


class ExternalProcessCancelledError(RuntimeError):
    """Raised after an active external process tree is stopped by user cancellation."""


def _terminate_process_tree(
    process: subprocess.Popen[str],
    *,
    grace_seconds: float = 1.5,
) -> tuple[str | None, str | None]:
    """Stop the converter and descendants, then drain its captured output."""
    if os.name == "nt":
        taskkill = shutil.which("taskkill")
        if taskkill:
            try:
                subprocess.run(
                    [taskkill, "/PID", str(process.pid), "/T", "/F"],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                    timeout=5.0,
                    creationflags=int(getattr(subprocess, "CREATE_NO_WINDOW", 0)),
                )
            except (OSError, subprocess.SubprocessError):
                pass
        if process.poll() is None:
            process.kill()
        try:
            return process.communicate(timeout=grace_seconds)
        except subprocess.TimeoutExpired:
            process.kill()
            return process.communicate()

    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        return process.communicate(timeout=grace_seconds)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        return process.communicate()


def run_external_process(
    args: Sequence[str],
    *,
    timeout: float,
    cwd: str | os.PathLike[str] | None = None,
    creationflags: int = 0,
    cancel_event: Any | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run a converter with the normal subprocess contract and optional cancellation.

    Without a cancellation event, this delegates to subprocess.run for backward
    compatibility. With an event, it polls communicate() so stdout/stderr are
    continuously drained, and stops the complete process group/tree when asked.
    """
    command = list(args)
    if cancel_event is None:
        return subprocess.run(
            command,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            creationflags=creationflags,
        )

    if cancel_event.is_set():
        raise ExternalProcessCancelledError("External converter cancelled before launch.")

    popen_kwargs: dict[str, Any] = {
        "cwd": cwd,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "text": True,
        "creationflags": creationflags,
    }
    if os.name != "nt":
        # A separate process group lets cancellation stop helper processes too.
        popen_kwargs["start_new_session"] = True

    process = subprocess.Popen(command, **popen_kwargs)
    started_at = time.monotonic()
    try:
        while True:
            if cancel_event.is_set():
                _terminate_process_tree(process)
                raise ExternalProcessCancelledError(
                    "External converter process tree was stopped by user cancellation."
                )

            remaining = float(timeout) - (time.monotonic() - started_at)
            if remaining <= 0:
                stdout, stderr = _terminate_process_tree(process)
                raise subprocess.TimeoutExpired(
                    command,
                    timeout,
                    output=stdout,
                    stderr=stderr,
                )

            try:
                stdout, stderr = process.communicate(timeout=min(0.1, remaining))
            except subprocess.TimeoutExpired:
                continue

            return subprocess.CompletedProcess(
                command,
                process.returncode,
                stdout,
                stderr,
            )
    except KeyboardInterrupt:
        _terminate_process_tree(process)
        raise
