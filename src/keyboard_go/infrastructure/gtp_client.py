from __future__ import annotations

import contextlib
import logging
import os
import queue
import subprocess
import threading
import time
from collections.abc import Sequence
from pathlib import Path

logger = logging.getLogger(__name__)

# Windows windowed 应用没有控制台；启动 KataGo 等控制台子进程时必须显式
# 禁止创建新控制台窗口，否则用户下棋时桌面会弹出命令行终端。
_CREATE_NO_WINDOW = (
    getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
)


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
    """Synchronous GTP client backed by a persistent subprocess.

    A dedicated command lock serializes requests, while a separate short-lived
    state lock protects process ownership. ``close()`` never waits for an
    in-flight command: it terminates the process and wakes the waiter with a
    process error so UI shutdown stays responsive during engine thinking.
    """

    def __init__(self) -> None:
        self._proc: subprocess.Popen[str] | None = None
        self._lines: queue.Queue[str | None] = queue.Queue()
        self._state_lock = threading.RLock()
        self._command_lock = threading.Lock()
        self._epoch = 0

    def is_alive(self) -> bool:
        with self._state_lock:
            proc = self._proc
            return proc is not None and proc.poll() is None

    def start(
        self,
        executable: str | Path,
        args: Sequence[str] = (),
        startup_timeout_s: float = 10.0,
    ) -> None:
        del startup_timeout_s  # readiness is verified by the caller's first command
        exe = Path(executable)
        if not exe.is_file():
            raise GtpProcessError(f"GTP 可执行文件不存在：{exe}")
        old_proc: subprocess.Popen[str] | None = None
        old_lines: queue.Queue[str | None] | None = None
        with self._state_lock:
            if self._proc is not None and self._proc.poll() is None:
                return
            old_proc = self._proc
            old_lines = self._lines
            self._proc = None
            self._lines = queue.Queue()
            epoch = self._epoch
        if old_lines is not None:
            old_lines.put(None)
        if old_proc is not None:
            self._dispose_process(old_proc)
        try:
            proc = subprocess.Popen(
                [str(exe), *[str(arg) for arg in args]],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=_CREATE_NO_WINDOW,
            )
        except OSError as exc:
            raise GtpProcessError(f"无法启动 GTP 进程：{exc}") from exc
        rejected: str | None = None
        with self._state_lock:
            # A concurrent close()/invalidate() while Popen was running should
            # not leak the new process or resurrect a closed client. Another
            # concurrent start() must not overwrite the winner's process.
            if self._epoch != epoch:
                rejected = "GTP 客户端已关闭"
            elif self._proc is not None:
                rejected = "GTP 进程正在启动"
            else:
                self._proc = proc
                lines = self._lines
        if rejected is not None:
            self._dispose_process(proc)
            raise GtpProcessError(rejected)
        threading.Thread(
            target=self._read_stdout, args=(proc, lines), daemon=True
        ).start()
        threading.Thread(target=self._read_stderr, args=(proc,), daemon=True).start()

    def _read_stdout(
        self, proc: subprocess.Popen[str], lines: queue.Queue[str | None]
    ) -> None:
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                lines.put(line.rstrip("\r\n"))
        except (OSError, ValueError):
            pass
        finally:
            lines.put(None)

    def _read_stderr(self, proc: subprocess.Popen[str]) -> None:
        try:
            assert proc.stderr is not None
            for line in proc.stderr:
                logger.debug("GTP stderr: %s", line.rstrip())
        except (OSError, ValueError):
            pass

    def send(self, command: str, timeout_s: float = 30.0) -> str:
        with self._command_lock:
            with self._state_lock:
                proc = self._proc
                lines = self._lines
            if proc is None or proc.poll() is not None or proc.stdin is None:
                raise GtpProcessError("GTP 进程未运行")
            try:
                proc.stdin.write(command + "\n")
                proc.stdin.flush()
            except (OSError, ValueError) as exc:
                self._invalidate(proc)
                raise GtpProcessError(f"写入 GTP 命令失败：{exc}") from exc

            deadline = time.monotonic() + max(0.0, timeout_s)
            response_lines: list[str] = []
            error_message: str | None = None
            first = True
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    self._invalidate(proc)
                    raise GtpTimeoutError(f"GTP 命令超时：{command}") from None
                try:
                    line = lines.get(timeout=remaining)
                except queue.Empty:
                    self._invalidate(proc)
                    raise GtpTimeoutError(f"GTP 命令超时：{command}") from None
                if line is None:
                    self._invalidate(proc)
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
        with self._state_lock:
            proc = self._proc
            lines = self._lines
            self._proc = None
            self._lines = queue.Queue()
            self._epoch += 1
        lines.put(None)
        if proc is not None:
            self._dispose_process(proc)

    def _invalidate(self, proc: subprocess.Popen[str]) -> None:
        with self._state_lock:
            if self._proc is not proc:
                return
            self._proc = None
            self._lines = queue.Queue()
            self._epoch += 1
        self._dispose_process(proc)

    def _dispose_process(self, proc: subprocess.Popen[str]) -> None:
        try:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=0.5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    with contextlib.suppress(subprocess.TimeoutExpired):
                        proc.wait(timeout=0.5)
        except OSError:
            pass
        finally:
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                if stream is not None:
                    with contextlib.suppress(OSError, ValueError):
                        stream.close()
