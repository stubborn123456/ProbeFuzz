# 测试说明

## 单元测试结构

| 测试文件 | 测试内容 |
|----------|----------|
| `test_discovery.py` | 目录扫描、路径安全验证、命令构造 |
| `test_mutation.py` | 9 种变异算子、边界值生成、种子可重复性 |
| `test_classifier.py` | Windows 崩溃码、Python traceback、超时、优先级 |
| `test_minimizer.py` | Delta debugging、指纹一致性、budget 限制 |
| `test_campaign.py` | 集成测试：对 demo_target 发现 OverflowError |
| `test_executor_replay.py` | 大输出、超时和重放配置 |
| `test_acceptance_regressions.py` | 停止、偶发问题确认、指纹、工作目录和报告 |
| `test_gui_campaign.py` | GUI 白名单、只观察、启动等待，以及原生演示程序的模拟崩溃与重放 |
| `test_gui_scenarios.py` | JSON 用例校验、定位与等待、区别断言失败和流程未完成、成绩统计流程、真实异常退出及重放 |
| `test_gui_combo.py` | 验证展开、停止和 PID 归属，区分未展开与缺少选项，模拟首次展开无效果后用真实窗口完成筛选 |
| `test_scenario_editor.py` | 定位建议、重名检查、筛选、参数、历史、体积、保存保护、原格式兼容和试跑快照发布 |
| `test_ui_workspace.py` | Tk 入口与模式、确认、快照、停止、重放、控制台、StudentManager、编辑器、修复对照、跨应用运行和报告中心 |
| `test_gui_reports.py` | 验证对照用例只改变一项条件、空值与缺失读数、结果分类、旧记录兼容、HTML 转义、简报字段和异常证据拒绝 |
| `test_gradebook_comparison.py` | 两版输入与校验、异常重放匹配、实际读数、证据不足、保存与取消、错误预期、缺失控件、零分和及格线 |
| `test_student_manager.py` | 核对菜单和 JSON、独立编译与业务检查、演示模式保护、临时名册跨进程保存和界面回查 |
| `test_windows_crash_events.py` | Windows 应用错误事件的进程、路径和时间归属校验 |
| `test_custom_seeds.py` | 多行自定义种子、大小和编码限制、启动失败停止与报告 |
| `test_sumatra_demo.py` | 阅读器入口、带空格参数、配置与屏幕位置、输入框实际值、控件范围和报告读数核对 |
| `test_archive_check.py` | 7-Zip 目录检查、课程样本、ZIP 互读模拟、内容变化、停止与超时、进程退出分类、目录进入、选中状态和兼容性观察 |
| `test_notepad_check.py` | Notepad++ 独立配置、三个文档、字节与 BOM、菜单状态、选中标签、多行正文、错误分类、停止和断开副屏 |

## 运行测试

从仓库根目录进入 `code`。以下命令各自独立。执行完整测试或标有 `desktop` 的测试时，演示窗口会短暂出现。请在可交互的 Windows 桌面上运行。

只检查第十轮课程材料时，运行 `python scripts/check_submission.py`。在尚未构建或运行测试的干净导出目录，可额外加 `--release` 检查临时目录与生成物。该命令只用标准库。完整回归另包含[材料损坏与缺失的反例](../code/tests/test_submission.py)以及简报同一时间戳连续导出的测试。

```powershell
Set-Location -LiteralPath 'D:\probe-fuzz\code'
$env:PYTHONIOENCODING = 'utf-8'
$python = 'D:\anaconda3\envs\pytorch\python.exe'

# 先确认哪些测试需要桌面，不启动样例
& $python -m pytest tests --collect-only -q -m desktop --strict-markers

# 日常验证，保留控制台集成测试和使用模拟驱动的 GUI 逻辑测试
& $python -m pytest tests -q -m 'not desktop' --strict-markers

# 只验证自带窗口，保持桌面可交互，避免切换前台应用
& $python -m pytest tests -q -m desktop --strict-markers

# 含全部桌面集成测试
& $python -m pytest tests -q --strict-markers

# 项目自检，检查文件、模块、演示入口，并分两次运行非桌面测试
& $python scripts/check_project.py
```

自检单独运行 `test_campaign.py`。桌面用例的 `deselected` 表示已按标记排除。完整验收时需核对 `skipped` 和 `deselected` 数量，避免把缺失的 GUI 验证算成通过。

新增需要真实图形窗口的测试时使用 `@pytest.mark.desktop`，保留对应平台的跳过条件。标记注册在 [pytest.ini](../code/pytest.ini)。本轮实测数据见[结果索引](TEST_RESULTS.md)。

### Notepad++ 功能与兼容性专项

在 `code` 目录执行下列命令。首组使用离线数据与驱动替身。第二组只创建平台界面，核对目录、切换语言、取消确认、文件不一致与报告入口。两组都不需要安装 Notepad++。

```powershell
python -m pytest tests/test_notepad_check.py -q --strict-markers
python -m pytest tests/test_ui_workspace.py -q -k 'notepad_panel or external_panels' --strict-markers
```

以下命令明确启动真实编辑器。程序目录应来自可信来源。`--require-secondary` 在缺少副屏时阻止启动。中英文分别验证编辑 30 步、只读重开 11 步和两轮文件核对。默认 pytest 不运行外部编辑器。[复跑指南](notepad.md)说明有效结果、失败分类和本机报告位置。

```powershell
python .\scripts\check_notepad.py --require-secondary --demo 'D:\probe-fuzz-lab\NotepadPlusPlus-8.9.9.1-x64'
python .\scripts\check_notepad.py --require-secondary --language en 'D:\probe-fuzz-lab\NotepadPlusPlus-8.9.9.1-x64'
```

### 7-Zip 功能与兼容性专项

在 `code` 目录运行以下命令。首组使用临时文件及模拟进程，第二组在平台窗口中检查确认前的行为和编辑器保存，不执行临时的程序占位文件。默认测试无需安装 7-Zip。

```powershell
python -m pytest tests/test_archive_check.py -q
python -m pytest tests/test_ui_workspace.py -k 'archive_panel or archive_editor' -q
```

以下命令明确运行真实的 7-Zip。第一条不启动文件管理器，第二条需要副屏。检查综合报告的 24 项比对、命令返回码和原始读数。需要界面时，另核对 14 步、6 条断言和正常关闭记录。不同运行的目录进入方式可能不同。详见[复跑指南](7zip.md)及[实测报告](reports/7zip-study.html)。

```powershell
python .\scripts\check_7zip.py --files-only 'D:\probe-fuzz-lab\7-Zip-26.06-x64'
python .\scripts\check_7zip.py --require-secondary 'D:\probe-fuzz-lab\7-Zip-26.06-x64'
```

### SumatraPDF 功能与兼容性专项

```powershell
python -m pytest tests/test_sumatra_demo.py -q
python -m pytest tests/test_ui_workspace.py -k 'reader_example or reader_editor' -q
```

以上两组测试只使用临时文件和平台窗口。默认回归测试不需要第三方阅读器。实际桌面验证见[实测报告](reports/sumatra-study.html)和[复跑指南](sumatra.md)。在 `code` 目录，以下命令会明确启动所选目录里的阅读器。它要求有副屏，结束时核对页码、缩放、运行报告和关闭返回码。

```powershell
python .\scripts\check_sumatra.py --require-secondary 'D:\probe-fuzz-lab\SumatraPDF-3.6.1-x64'
```

### 通用性与报告专项

从 `code` 目录使用上文设置的解释器。第一条不打开窗口，第二条需要交互桌面。

```powershell
& $python -m pytest tests/test_gui_reports.py -q --strict-markers
& $python -m pytest tests/test_ui_workspace.py -q --strict-markers -k "cross_framework_reports or report_center_empty or desktop_crash_replay or closing_editor_releases"
```

- `test_cross_framework_reports` 在含中文和空格的临时路径复制 Gradebook 两个版本、重新编译 StudentManager。通过 Tk 主界面选择入口和用例，实际启动目标，核对两次检查、八次正式执行和一次重放。它核对执行器、界面、运行记录和导出文件，避免把检查和重放算进正式用例。
- `test_report_center_empty_and_damaged_history` 检查空目录和损坏历史。首次重放测试还检查两级报告链接，并模拟重放指纹不一致。测试用临时副本，不改本机历史。
- 非桌面测试在副本上更改 PID、操作、计数、控件或读数，检查导出前能否识别不一致，核对离线简报没有带入原始文字或路径。
- 关闭报告中心和编辑器后检查 Tk 变量是否及时释放。需要严格检查线程与资源清理时，在 pytest 命令末尾追加 `-W error::pytest.PytestUnraisableExceptionWarning -W error::pytest.PytestUnhandledThreadExceptionWarning`。
- 手动复核请参照[从目录开始复现实验](reports.md#从目录开始复现八次运行)。错误预期与缺失控件分别用于验证不同失败类型。比较两版时选用同一份 22 步用例。

### 缺陷与修复对照专项

从 `code` 目录运行。第二条命令会打开两版 Gradebook 和测试平台的窗口。使用双屏时先检查副屏已连接且桌面处于扩展模式。

```powershell
& $python -m pytest tests/test_gradebook_comparison.py -q -m "not desktop" --strict-markers
& $python -m pytest tests -q -k "gradebook_comparison" -m desktop --strict-markers
```

第一组验证用例是否相同、缺失证据时能否拒绝通过、记录能否保存。第二组运行真实的对照界面，额外检查停止重放、错误文本、缺失控件和 25 步边界用例。自动测试使用临时目录并代答确认框。要保留一份便于讲解的完整报告，按[实验说明](comparison.md)从首页启动。测试树中的 `test_gradebook_comparison_workspace` 同时检查各级报告路径，无需自动启动浏览器。

### 编辑器专项

从 `code` 目录运行。第一条无需桌面，第二条会启动 Tk 和自带目标。验收时保持扩展显示器连接，避免桌面被锁定。

```powershell
python -m pytest tests/test_scenario_editor.py -q --strict-markers
python -m pytest tests/test_ui_workspace.py -k "test_editor or visual_authoring" -v --strict-markers
```

- 真实窗口测试通过 Tk 控件事件和按钮回调操作平台。确认提示由测试代码应答，打开与另存为对话框由测试提供临时路径。采集、目标进程、UI Automation 交互、文件写入、重开、断言和报告实际执行。
- 有副屏时，`test_ui_workspace.py` 将自动测试专用的 Tk 主窗口标为 `WS_EX_NOACTIVATE` 和 `WS_EX_TOOLWINDOW`，减少前台切换和任务栏干扰。手动启动的 ProbeFuzz 保持正常输入和任务栏行为。窗口位置和前台焦点分别记录，无法保证系统或用户永不切换前台。
- `test_visual_authoring_from_empty_through_student_dialog` 从空白配置[十步用例](editor.md)，试跑到第 2、4、7 步，检查窗口和父 ID，保存后重新载入正式执行。检查 10 步完成、6 次操作和 0 个问题。
- `test_editor_uses_real_home_row_and_keeps_snapshot_on_failure_or_stop` 从 Gradebook 控件表创建用例，故意断言错误、停止再次试跑，再修正预期。核对失败时不新增崩溃、快照仍可用、前置步骤变更后旧快照隐藏、撤销后可恢复。
- 其他编辑器检查包括撤销重做、步数上限、试跑范围、拒绝启动、保护内置示例、外部文件已改动、滚动方向、等待与换目标。人工复核时可用[十步配置表](editor.md)，另行检查 Windows 文件选择框。

### StudentManager 专项

平台测试从临时副本构建 C# 应用，使用包含中文和空格的路径。自动化测试不会使用用户的日常名册。窗口专项必须在 Windows 桌面上运行，需要 .NET Framework 4.8 或 4.8.1 和系统编译器。下列命令从仓库根目录执行。

```powershell
.\StudentManager\build.cmd
.\StudentManager\build.cmd test
.\StudentManager\build.cmd test-ui
Set-Location -LiteralPath .\code
python -m pytest tests/test_student_manager.py tests/test_ui_workspace.py -k student -v --strict-markers
```

- 手动从目录运行时，给 `StudentManager.exe` 设置固定参数 `--demo`。如果本地模式显示“本地保存”，第一步“演示模式”断言应失败，后续业务动作数应为 0。手动重测使用平台预设最方便。
- WPF 打开下拉框时，系统可能同时公开弹出层和主窗口下的同名项。先核对 `combo_expanded`，再对 `select` 使用下拉框的 `parent_id`。不要随机选取第一个同名条目。
- 当弹窗和主窗口同时存在时，用编辑或新增窗口的标题限定 `window_name`。示例中的列表项使用固定学号 ID。若变更显示语言、学号或初始数据，应核对用例对界面的预期。
- 单独执行 `python -m pytest tests/test_student_manager.py -k only_owner -q` 可验证只从主窗口开始扫描时的弹窗定位。测试限制扫描起点，新增弹窗、姓名输入、下拉选择与取消都在实际 WPF 窗口上执行。
- `student-import.json` 使用“填入示例”，验证整批校验、导入、撤销和重做。单独验证文件选择框时可选择 [sample.csv](../StudentManager/sample.csv)，导入后按软件一班筛选，导出的文件应包含 5 行学生记录。系统文件选择框的 ID 可能随 Windows 环境而变。
- [WPF 事件测试](../StudentManager/tests/StudentGestures.cs) 在单独的应用测试进程内构造鼠标和文件拖放事件，辅助验证窗口的事件处理逻辑。平台的六条 JSON 用例通过独立进程执行，未调用这些应用内部测试。

### 双屏与前台焦点

在 `code` 目录中运行 `python -m pytest tests -k "secondary or single_display or same_monitor or only_owner" -q`。位置计算测试涵盖主屏右侧、左侧、上方和单屏。桌面用例核对实际平台窗口与“更多运行参数”是否同屏，并核对 StudentManager 主窗口、编辑表单及后台启动样式。

系统对屏幕的编号与主屏身份无固定对应关系。多屏时按主屏标志选择第一块副屏。窗口位置由应用在显示前计算，启动后可以手动移动。第三方程序是否接受后台显示请求取决于其自身的窗口实现。

### Gradebook 筛选项超时

正常用例的第 11、12 步和教学缺陷用例的第 6、7 步分别展开下拉框并选择 `Passing grades`。先在实时日志或 `gui_events.jsonl` 中核对以下记录。

| 观察 | 含义 |
| --- | --- |
| 展开步骤报“仍未展开” | 未确认实际展开。核对目标窗口、控件类型、可用性和桌面会话 |
| 出现 `combo_expanded` | 已确认展开。`uia` 表示首次请求生效，`win32` 表示标准控件收起后经补充请求展开 |
| 已展开但未出现 `option_ready` | 查看下一步的定位提示。可能是选项不可见、不可用、缺失或存在同名项 |
| 出现 `option_ready` | 已找到选项。还要检查 `select` 的结束事件和筛选后的文本断言 |

未完成的操作记为 `incomplete`，重放无法完成时记为 `Replay failed`。缺少选项不会单独生成崩溃问题。保留失败记录，确认桌面已解锁且窗口可见，再单独运行桌面专项。

## 测试设计原则

- 文件读写和集成测试使用临时目录，避免修改已有报告
- 最小化器测试使用 mock oracle，不依赖真实子进程
- 集成测试对 demo_target 运行最多 150 个变异用例
- 使用固定随机种子（42）；行为反馈包含耗时，完整运行序列仍可能因执行环境而变化
- GUI 集成测试需要可交互的 Windows 桌面。成绩统计器用例验证填值、点击、列表选择和展开。模拟崩溃用例由项目自带窗口主动返回预设状态码。
