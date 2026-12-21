# 02 — 阶段提示词：执行器

## 发送给大模型的提示词

```
在现有 ProbeFuzz 项目上实现 executor.py。

要求：
- 使用 subprocess.Popen，禁止 shell=True
- 支持 stdin 和 argv 两种输入模式
- .py 使用 sys.executable 启动
- stdout 和 stderr 限制保存前 64 KiB
- 支持 timeout
- timeout 后终止整个进程树（taskkill /PID <pid> /T /F）
- 返回完整 ExecutionResult
- 不实现变异器和 GUI 后台线程
- 不修改已完成的目录扫描逻辑
```

## 实现结果

- `code/app/executor.py`：使用两个并发线程分别读取 stdout/stderr
- 每个流最多保留 64 KiB
- 超时后调用 `taskkill`，失败则回退到 `proc.kill()`
- stdin 模式：写入后立即关闭，捕获 BrokenPipeError

## 关键代码片段

```python
proc = subprocess.Popen(
    full_cmd,
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    cwd=str(work_dir),
    shell=False,  # 严禁 shell=True
)
```

## 遇到的问题

- Windows 上 `proc.wait(timeout=...)` 抛出 `TimeoutExpired` 后进程不会自动终止
- 解决方案：在 except 块中调用 `taskkill /T /F` 终止整个进程树
