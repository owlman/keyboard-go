from __future__ import annotations

import contextlib
import logging
import queue
import subprocess
import threading
import time
from collections.abc import Sequence
from pathlib import Path

logger = logging.getLogger(__name__)


class GtpError(Exception):
    pass


class GtpProcessError(GtpError):
    pass


class GtpTimeoutError(GtpError):
    pass


class GtpCommandError(GtpError):
    def __init__(self, command: str, message: str) -> None:
        super().__init__(f"GTP 命令失败 [{command}]: {message}")
        self.command = command
        self.message = message


class GtpClient:
    """Synchronous GTP client backed by a persistent subprocess."""

    def __init__(self) -> None:
        self._proc: subprocess.Popen[str] | None = None
        self._lines: queue.Queue[str | None] = queue.Queue()
        self._lock = threading.RLock()

    def is_alive(self) -> bool:
        proc = self._proc
        return proc is not None and proc.poll() is None

    def start(
        self,
        executable: str | Path,
        args: Sequence[str] = (),
        startup_timeout_s: float = 10.0,
    ) -> None:
        del startup_timeout_s  # readiness is verified by the caller's first command
        with self._lock:
            if self.is_alive():
                return
            exe = Path(executable)
            if not exe.is_file():
                raise GtpProcessError(f"GTP 可执行文件不存在：{exe}")
            try:
                self._proc = subprocess.Popen(
                    [str(exe), *[str(arg) for arg in args]],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    bufsize=1,
                )
            except OSError as exc:
                raise GtpProcessError(f"无法启动 GTP 进程：{exc}") from exc
            self._lines = queue.Queue()
            threading.Thread(target=self._read_stdout, daemon=True).start()
            threading.Thread(target=self._read_stderr, daemon=True).start()

    def _read_stdout(self) -> None:
        proc = self._proc
        if proc is None or proc.stdout is None:
            self._lines.put(None)
            return
        try:
            for line in proc.stdout:
                self._lines.put(line.rstrip("\r\n"))
        except (OSError, ValueError):
            pass
        finally:
            self._lines.put(None)

    def _read_stderr(self) -> None:
        proc = self._proc
        if proc is None or proc.stderr is None:
            return
        try:
            for line in proc.stderr:
                logger.debug("GTP stderr: %s", line.rstrip())
        except (OSError, ValueError):
            pass

    def send(self, command: str, timeout_s: float = 30.0) -> str:
        with self._lock:
            proc = self._proc
            if proc is None or proc.poll() is not None or proc.stdin is None:
                raise GtpProcessError("GTP 进程未运行")
            try:
                proc.stdin.write(command + "\n")
                proc.stdin.flush()
            except OSError as exc:
                self._close_unlocked()
                raise GtpProcessError(f"写入 GTP 命令失败：{exc}") from exc

            deadline = time.monotonic() + max(0.0, timeout_s)
            response_lines: list[str] = []
            error_message: str | None = None
            first = True
            while True:
                remaining = deadline - time.monotonic()
                try:
                    line = self._lines.get(timeout=max(0.0, remaining)) if remaining > 0 else self._lines.get_nowait()
                except queue.Empty:
                    self._close_unlocked()
                    raise GtpTimeoutError(f"GTP 命令超时：{command}") from None
                if line is None:
                    self._close_unlocked()
                    raise GtpProcessError(f"GTP 进程提前退出（命令：{command}）")
                if line.strip() == "":
                    break
                if first:
                    first = False
                    if line.startswith("="):
                        content = line[1:].strip()
                        if content:
                            response_lines.append(content)
                    elif line.startswith("?"):
                        error_message = line[1:].strip()
                    else:
                        response_lines.append(line)
                else:
                    if error_message is not None:
                        error_message = f"{error_message}\n{line}"
                    else:
                        response_lines.append(line)
            if error_message is not None:
                raise GtpCommandError(command, error_message)
            return "\n".join(response_lines)

    def close(self) -> None:
        with self._lock:
            self._close_unlocked()

    def _close_unlocked(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is None:
            return
        try:
            if proc.poll() is None and proc.stdin is not None:
                try:
                    proc.stdin.write("quit\n")
                    proc.stdin.flush()
                except OSError:
                    pass
                try:
                    proc.wait(timeout=1.0)
                except subprocess.TimeoutExpired:
                    proc.terminate()
                    try:
                        proc.wait(timeout=1.0)
                    except subprocess.TimeoutExpired:
                        proc.kill()
        finally:
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                if stream is not None:
                    with contextlib.suppress(OSError):
                        stream.close()
