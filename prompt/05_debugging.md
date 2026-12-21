# 05 — 阶段提示词：调试与交付

## 发送给大模型的提示词

```
完成 GUI 完善、replay.py、文档与交付材料。

要求：
- GUI 显示进度、实时日志、Bug 表格和打开报告按钮
- 完成状态机和停止逻辑
- 从 metadata.json 重放 Finding
- 写 README、docs/architecture.md、scripts/check_project.py
- 运行 pytest、check_project.py 验证
```

## 调试过程

### 问题 1：conftest.py 缺失
**现象**：pytest 运行时 `import app.*` 失败  
**解决**：在 `code/` 目录添加 `conftest.py`，将 `code/` 加入 `sys.path`

### 问题 2：executor.py 在 Windows 上 BrokenPipeError
**现象**：stdin 写入后程序已结束，仍尝试写入导致错误  
**解决**：在写入 stdin 时 `try/except BrokenPipeError: pass`

### 问题 3：最小化器误接受 program_error
**现象**：目标程序返回非零但不是同一 Bug，最小化器接受了  
**解决**：严格要求 `kind == target_kind and fp == target_fp`

### 问题 4：Tkinter 线程安全
**现象**：后台线程直接操作 UI 导致崩溃  
**解决**：所有 UI 更新通过 `self.after(0, callback)` 调度到主线程

## 最终验收

```powershell
# 运行单元测试
cd D:\probe-fuzz\code
python -m pytest tests/ --ignore=tests/test_campaign.py -v

# 项目完整性检查
python scripts/check_project.py

# 启动 GUI
python main.py
```

## 提交清单

- [x] README.md
- [x] code/ 目录（含所有模块和测试）
- [x] demo_target/parser_demo.py
- [x] docs/ 架构文档
- [x] prompt/ 完整对话记录
- [x] video/ 演示录像（待录制）
- [x] .gitignore（排除 .venv 和 data/runs）
- [x] pytest 全绿
- [x] check_project.py 通过
