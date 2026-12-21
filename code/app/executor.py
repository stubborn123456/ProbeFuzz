"""
executor.py — 子进程执行模块

安全地启动被测程序，收集 stdout/stderr（各限 64 KiB），
支持 stdin 和 argv 两种输入模式，超时后通过 taskkill 终止整个进程树。
"""

from __future__ import annotations

import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from app.models import ExecutionResult

# 单次输出最大保留字节数
MAX_OUTPUT_BYTES = 64 * 1024  # 64 KiB


def _read_stream(stream, container: list, max_bytes: int):
    """线程函数：持续读取流，最多保留 max_bytes 字节。"""
    chunks = []
    total = 0
    try:
        for chunk in iter(lambda: stream.read(4096), b""):
            if total < max_bytes:
                take = min(len(chunk), max_bytes - total)
                chunks.append(chunk[:take])
                total += take
    except Exception:
        pass
    container.append(b"".join(chunks))


def run_target(
    case_id: int,
    input_text: str,
    command: List[str],
    input_mode: str,          # "stdin" | "argv"
    timeout_seconds: float,
    work_dir: Path,
    cancel_event: Optional[threading.Event] = None,
) -> ExecutionResult:
    """
    执行一次被测程序，返回 ExecutionResult。

    参数
    ----
    case_id       : 当前测试用例编号
    input_text    : 测试输入（UTF-8 文本）
    command       : 基础启动命令列表（不含输入部分）
    input_mode    : 输入模式
    timeout_seconds : 超时秒数
    work_dir      : 工作目录（目标程序所在目录）
    """
    # 构造最终命令
    if input_mode == "argv":
        full_cmd = command + [input_text]
        stdin_data: Optional[bytes] = None
    else:  # stdin
        full_cmd = command[:]
        stdin_data = input_text.encode("utf-8", errors="replace")

    started_at = datetime.now(timezone.utc).isoformat()
    t0 = time.monotonic()

    stdout_container: list = []
    stderr_container: list = []
    timed_out = False
    cancelled = False
    terminated = False
    proc: Optional[subprocess.Popen] = None
    launch_error = None

    try:
        popen_command = full_cmd
        if sys.platform == "win32" and Path(full_cmd[0]).name.lower() == "cmd.exe" and full_cmd[1:4] == ["/d", "/s", "/c"]:
            # cmd.exe /s /c requires an outer quoted command when the script path contains spaces.
            # Percent expansion and embedded quotes cannot safely be passed as batch arguments here.
            if any(any(c in arg for c in '"%!\r\n\x00') for arg in full_cmd[4:]):
                raise ValueError("批处理路径或参数包含不支持的特殊字符（引号、%、! 或换行）")
            script, *args = full_cmd[4:]
            def quote_batch_arg(arg: str) -> str:
                return '"' + arg + '"' if not arg or any(c in arg for c in ' \t&|<>^()') else arg
            quoted_args = " ".join(['"' + script + '"'] + [quote_batch_arg(arg) for arg in args])
            popen_command = subprocess.list2cmdline(full_cmd[:4]) + ' "' + quoted_args + '"'
        proc = subprocess.Popen(
            popen_command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=str(work_dir),
            shell=False,          # 严禁 shell=True
        )

        # 启动并发读取线程
        t_out = threading.Thread(
            target=_read_stream, args=(proc.stdout, stdout_container, MAX_OUTPUT_BYTES), daemon=True
        )
        t_err = threading.Thread(
            target=_read_stream, args=(proc.stderr, stderr_container, MAX_OUTPUT_BYTES), daemon=True
        )
        t_out.start()
        t_err.start()

        # 写入也可能阻塞，因此不能在等待超时的线程中执行。
        def write_stdin():
            try:
                if stdin_data is not None:
                    proc.stdin.write(stdin_data)
                proc.stdin.close()
            except (BrokenPipeError, OSError, ValueError):
                pass

        threading.Thread(target=write_stdin, daemon=True).start()

        # 轮询以便停止请求能中断当前目标进程。
        deadline = time.monotonic() + timeout_seconds
        while proc.poll() is None:
            cancelled = cancel_event is not None and cancel_event.is_set()
            timed_out = not cancelled and time.monotonic() >= deadline
            if not cancelled and not timed_out:
                try:
                    proc.wait(timeout=min(0.1, max(0.001, deadline - time.monotonic())))
                except subprocess.TimeoutExpired:
                    continue
                break
            try:
                killed = subprocess.run(
                    ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                    capture_output=True,
                    timeout=5,
                )
                terminated = killed.returncode == 0
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=5)
            break

        # 等待读取线程结束
        t_out.join(timeout=2)
        t_err.join(timeout=2)

        return_code: Optional[int] = proc.returncode

    except FileNotFoundError as exc:
        return_code = None
        launch_error = str(exc)
        stdout_container = [b""]
        stderr_container = [f"[ProbeFuzz] 启动失败: {exc}".encode()]
    except OSError as exc:
        return_code = None
        if proc is None:
            launch_error = str(exc)
        stdout_container = [b""]
        stderr_container = [f"[ProbeFuzz] {'启动失败' if proc is None else '执行失败'}: {exc}".encode()]
    except Exception as exc:
        return_code = None
        stdout_container = [b""]
        stderr_container = [f"[ProbeFuzz] 未知错误: {exc}".encode()]

    elapsed_ms = int((time.monotonic() - t0) * 1000)

    stdout_bytes = stdout_container[0] if stdout_container else b""
    stderr_bytes = stderr_container[0] if stderr_container else b""

    return ExecutionResult(
        case_id=case_id,
        input_text=input_text,
        command=full_cmd,
        started_at=started_at,
        duration_ms=elapsed_ms,
        return_code=return_code,
        stdout=stdout_bytes.decode("utf-8", errors="replace"),
        stderr=stderr_bytes.decode("utf-8", errors="replace"),
        timed_out=timed_out,
        terminated_process_tree=terminated,
        cancelled=cancelled,
        launch_error=launch_error,
    )
