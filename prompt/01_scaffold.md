# 01 — 阶段提示词：项目骨架

## 发送给大模型的提示词

```
实现 ProbeFuzz 的第一阶段。

只完成 Python 项目骨架、Tkinter 主窗口、目录选择、候选入口扫描、
CampaignConfig 数据结构和 JSON 配置保存。

禁止实现模糊测试、子进程运行、报告或最小化。

要求：
- 目录结构严格按给定规格创建
- 使用 pathlib
- 入口扫描支持 .exe、.py、.bat、.cmd
- 忽略 .git、.venv、node_modules、__pycache__
- UI 可选择目录和入口文件
- 添加 discovery 单元测试
- 运行 pytest 并报告结果
```

## 实现结果

创建了以下文件：
- `code/app/__init__.py`
- `code/app/models.py`（TargetSpec、CampaignConfig、ExecutionResult、Finding）
- `code/app/discovery.py`（scan_directory、validate_entry、build_command）
- `code/tests/test_discovery.py`（11 个测试用例）
- `code/main.py`（入口点）
- `code/app/ui.py`（Tkinter 主窗口骨架）

## 关键决策

- `discovery.py` 使用 `path.resolve().relative_to(target_dir)` 进行安全验证
- `.py` 使用 `sys.executable`，`.bat/.cmd` 使用 `cmd.exe /d /s /c`
- 忽略目录列表：`.git`, `.venv`, `node_modules`, `__pycache__`, `data`
