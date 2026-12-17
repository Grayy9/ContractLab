"""Safe subprocess wrapper and stable diagnostic formatting."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
import shlex
import subprocess
from typing import Any

PROCESS_TIMEOUT_S = 10.0
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def _as_text(value: str | bytes | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


@dataclass(frozen=True)
class ToolRun:
    """The observable result of one tool process, including partial output."""

    command: tuple[str, ...]
    returncode: int | None
    stdout: str = ""
    stderr: str = ""
    exception: str = ""
    timed_out: bool = False

    def message(self) -> str:
        rendered = " ".join(shlex.quote(part) for part in self.command)
        exit_code = "未返回" if self.returncode is None else str(self.returncode)
        lines = [f"命令: {rendered}", f"退出码: {exit_code}"]
        if self.exception:
            lines.append(f"异常: {self.exception}")
        lines.extend(
            (
                "标准输出:",
                self.stdout if self.stdout else "<空>",
                "标准错误:",
                self.stderr if self.stderr else "<空>",
            )
        )
        return "\n".join(lines)


def run_command(
    command: Sequence[str],
    *,
    timeout: float = PROCESS_TIMEOUT_S,
    runner: Callable[..., Any] | None = None,
) -> ToolRun:
    """Run one isolated UTF-8 tool process and preserve its raw diagnostics."""
    arguments = tuple(command)
    execute = runner or subprocess.run
    try:
        completed = execute(
            list(arguments),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            cwd=REPOSITORY_ROOT,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        return ToolRun(
            command=arguments,
            returncode=None,
            stdout=_as_text(error.stdout),
            stderr=_as_text(error.stderr),
            exception=f"TimeoutExpired: {error}",
            timed_out=True,
        )
    except Exception as error:  # A broken executable or an injected runner failure.
        return ToolRun(
            command=arguments,
            returncode=None,
            exception=f"{type(error).__name__}: {error}",
        )
    return ToolRun(
        command=arguments,
        returncode=completed.returncode,
        stdout=_as_text(completed.stdout),
        stderr=_as_text(completed.stderr),
    )
