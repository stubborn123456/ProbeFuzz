# 2026-10-18 实际验证记录

- 环境：Windows，本机 `D:\anaconda3\envs\pytorch\python.exe`，设置 `PYTHONIOENCODING=utf-8`。
- 自动化测试：`python -m pytest tests -q`，结果 56 passed。
- 自检：`python scripts/check_project.py`，修改后再次运行通过（含 55 项非集成测试）。
- 演示：`python demo_run.py`，使用随机种子 42、200 个变异用例。
- 结果：1 个 confirmed `unhandled_exception`，首次触发和两次重复验证均为 `OverflowError`。
- 示例输入：`parse  --limit 4294967295`；该异常是演示目标中有意设计的，并非第三方软件漏洞。
- 使用该次运行的工件执行重放：`Reproduced`。最小化输入与原始输入相同；不声称该输入全局最短。
- 本地工件：`code/data/runs/run-20261018-033621/`，该目录被 Git 忽略，运行 ID 使用 UTC 时间。

尚未验证图形界面交互或录制视频；完整原始模型对话及 GitHub 发布也尚未完成。

## 后续修复验证

- 再次核查规格后修复停止、偶发问题重复确认、异常指纹、目标工作目录、报告和工件等问题。
- 完整测试：67 passed；自检也包含实际 demo campaign 集成测试并通过。
- Windows 批处理入口补充验证了带空格路径、固定参数和特殊参数限制。
- 再次执行 `demo_run.py`，200 个变异用例产生两条已确认 OverflowError 记录。异常消息中的数字不同，因此按当前指纹分为两条记录；它们不一定是两个独立根本原因。
- 本地运行工件：`code/data/runs/run-20261018-044624-324164/`。对新工件和早期工件分别重放，均显示 `Reproduced`。
- GUI 的实际操作、录像、原始完整对话和 GitHub 发布仍待完成。
