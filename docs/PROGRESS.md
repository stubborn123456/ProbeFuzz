# ProbeFuzz 项目进度

更新于 2026-12-21 · 第十一轮 · GitHub 开源与独立下载验证

**公开仓库**　[stubborn123456/ProbeFuzz](https://github.com/stubborn123456/ProbeFuzz)　·　[项目 ZIP](https://github.com/stubborn123456/ProbeFuzz/archive/refs/heads/main.zip)　·　[独立验证记录](TEST_RESULTS.md)

**第十轮交付**　[实录 MP4](../video/demo.mp4) · [视频章节与操作指南](../video/README.md) · [实录简报](../video/brief.html) · [逐条对话](../prompt/README.md) · [课程核对表](SUBMISSION.md)

录像中 Gradebook 捕获一个可复现的教学缺陷，修复版通过同一条 22 步用例。StudentManager 和 Notepad++ 的演示流程通过。核对材料时修复了平台在同一时刻连续导出简报可能重名的问题。

**第九轮 C**　点 **载入示例 → Notepad++ · 编辑、转码与重开**，选择含 `notepad++.exe` 的目录。简体中文和英文界面分别完成 41 步、26 条断言和 6 次完整文件比对。新进程读回三份文档，正文和格式都符合预期。另验中文路径、错误编码预期和主动停止。未观察到编辑器崩溃。见[图文报告](reports/notepad-study.html)、[复跑指南](notepad.md)和[编号简报](reports/notepad-brief.html)。

**压缩工具**　点 **载入示例 → 7-Zip · 压缩、浏览与还原**，选择 7-Zip 程序目录。两次正式运行各通过 24 次文件比对、14 个界面步骤和 6 条断言。中文路径首次超时，增加目录核对后复测通过。平台能定位解压副本的人为单字节差异。观察到选中状态和状态栏计数不同，未见目标崩溃。见[图文报告](reports/7zip-study.html)、[操作指南](7zip.md)和[编号简报](reports/7zip-brief.html)。

**第三方阅读器**　点 **载入示例 → SumatraPDF · 双页阅读与缩放**，选择独立解压的阅读器目录。两次正式运行共 24 步、14 项断言全部通过，另一次中文路径验证通过。对照用例故意写错预期，平台在第 4 步报告期望 1、实际 2。没有观察到阅读器崩溃。见[图文报告](reports/sumatra-study.html)、[复现步骤](sumatra.md)和[编号简报](reports/sumatra-brief.html)。

**自编应用**　Gradebook 和 StudentManager 的八次正式运行分别得到三次通过、两次断言失败、两次流程未完成和一次目标崩溃。四次负向实验来自故意改动的用例，唯一崩溃是已知教学缺陷。见[逐项复现](reports.md)、[实测简报](reports/desktop-brief.html)和[报告中心截图](images/report-center.png)。

**目前可以演示**　双击 [ProbeFuzz.cmd](../code/ProbeFuzz.cmd)，在[首页](images/workspace-comparison.png)点 **修复对照 → 开始对照**。从[对照页面](images/gradebook-comparison.png)检查 Gradebook 的缺陷、重放、修复和两版正常流程。三组正式对照均通过。详见[实验说明](comparison.md)和[验证记录](TEST_RESULTS.md)。继续开发前请读[接续说明](HANDOVER.md)。

**自己创建用例**　从源码首次使用 StudentManager 时先运行 [build.cmd](../StudentManager/build.cmd)。选择“载入示例 → 编辑器示例”，也可按照[配置表](editor.md)从空白开始，试跑部分步骤后采集弹窗和下拉选项。

## 课程要求核对

答辩参考材料包括[两页实验报告](../output/pdf/ProbeFuzz-Desktop-Study.pdf)和[离线网页](reports/desktop-study.html)。第十轮实录和[对应的四条正式记录](../video/brief.html)独立于第八轮报告。

| 要求 | 当前状态 | 可核对的材料 |
| --- | --- | --- |
| 使用大模型开发测试平台 | 已实施 | [Antigravity 和 Codex 的开发、调试交流](../prompt/README.md) |
| 输入待测目录 | 已验证 | [扫描逻辑](../code/app/discovery.py)与[界面入口](../code/app/ui.py)，由用户明确选择入口 |
| 动态执行桌面软件 | 已验证 | 平台操作 [C# 学生管理应用](../StudentManager/README.md)、[Python 成绩统计器](../demo_target/gradebook.py)、[SumatraPDF](sumatra.md)、[7-Zip 文件管理器](7zip.md) 和 [Notepad++](notepad.md) 的可见控件 |
| 捕获崩溃并输出 Bug | 已验证教学样例 | [同一个除零缺陷](comparison.md)在三组对照中均复现。修复版每次 22 步和 8 次断言通过，另核对两版的 14 步正常流程 |
| README 和 code | 已有，随版本更新 | [使用说明](../README.md) · [源代码](../code/) · [测试说明](testing.md) |
| video | 已录制并回读 | [副屏实录](../video/demo.mp4)含中文旁白、字幕和章节，另附[实录数据](../video/evidence.json) |
| prompt 开发与调试对话 | 已整理可取得的记录 | [逐章原文及三份附件](../prompt/README.md)保留分支和中断，列明来源、脱敏、早期转贴和第十轮截点 |
| GitHub 开源 | 已公开 | [stubborn123456/ProbeFuzz](https://github.com/stubborn123456/ProbeFuzz) · [下载与独立复核](SUBMISSION.md) |

## 当前边界

- StudentManager 使用 12 名虚构学生验证正常流程、数据校验和复杂交互。Gradebook 在空列表上求平均值会实际抛出 `ZeroDivisionError`，用于异常捕获与重放。另一个 `gui_demo.py` 仅模拟退出码。
- GUI 通过界面创建和保存用例。用户指定操作顺序与预期结果，平台通过 UI Automation 查找控件并执行。跨进程窗口、既有实例和通用卡死检测尚未覆盖。
- 已修复 Gradebook 下拉框在后台静默收起导致筛选超时的问题。平台确认控件实际展开后，再检查目标项是否可操作。原生补救仅适用于当前测试进程的标准 Win32 `ComboBox`。其他控件仍取决于自身提供的可访问接口。
- 目前支持等待出现、断言文本、断言输入框值和断言选中状态。试跑会从头执行，需考虑数据变化。第三方兼容性结论限于本机实际验证的 SumatraPDF、7-Zip 和 Notepad++ 版本、语言、样本与路径。

## 交接

第十轮使用独立的运行目录，仓库只保留选定的实录、课程简报、核对数据和对话公开版。在仓库根目录运行 `python code/scripts/check_submission.py` 可检查交付文件。

第九轮 C 新增两份 `code/data/notepad/` 综合记录、四份 `code/data/runs/` 正式界面记录和两份 `code/data/exports/` 简报。第二份简报汇总全部四条记录。早期缩放误判与复测、中文路径、错误预期和主动停止的记录另存在第九轮 C 备份的 `verification/` 中。历史运行资料保留。后续工作见[开发计划](ROADMAP.md)和[恢复说明](HANDOVER.md)。

每轮结束时更新本页、变更记录、验证结果和接续说明。对尚未运行或无法核对的项目保留“待验证”，不要根据目录存在推断已交付。
