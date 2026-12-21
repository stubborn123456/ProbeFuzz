# ProbeFuzz 架构与运行数据

本文记录第九轮 C 核对过的实现。后续设计见[开发路线](ROADMAP.md)。平台位于 [code/app](../code/app/)，独立的 WPF 目标位于 [StudentManager](../StudentManager/)。

## 一次测试如何运行

```mermaid
flowchart TB
    UI["main.py → ProbeFuzzApp<br/>选择目录和入口"] --> D["discovery.py<br/>扫描、校验路径、构建命令"]
    D --> T["TargetSpec<br/>目标、入口、模式、固定参数"]
    UI --> A["CaseEditor<br/>控件、操作和断言"]
    UI --> B["GradebookComparison<br/>两版对照与重放"]
    B -->|分阶段启动| G
    S -->|事件和结果| B
    B --> V["comparison.json 和离线对照报告"]
    A -->|保存并使用| UI
    A -->|确认采集或试跑| G
    T -->|GUI| G["GuiCampaign<br/>启动目标进程"]
    T -->|stdin / argv| C["Campaign<br/>取样与文本变异"]
    G --> U["UiaDriver<br/>检查控件或执行用例"]
    U -->|控件快照| A
    U --> X["退出码、stderr、可选 Windows 事件"]
    C --> E["executor.run_target<br/>启动、收集输出与超时处理"]
    E --> K["classifier.py<br/>分类与指纹"]
    X --> K
    K --> S["RunStorage<br/>保存运行、问题与报告数据"]
    U -->|步骤和断言| S
    S --> H["汇总报告与问题详情"]
    S --> RC["本机报告中心"]
    RC --> VC["核对选中用例与原始事件"]
    VC --> BR["按入口编号的离线简报"]
    H --> R["replay_finding<br/>读取原配置并重新执行"]
    R -->|按目标模式分派| T
```

### 界面与进程边界

- [main.py](../code/main.py) 创建 [ProbeFuzzApp](../code/app/ui.py)。选择目录后列出相对路径，用户选定入口，改变目录会清空入口。启动前再次校验路径。扫描可发现四种后缀，GUI 模式只接受 `.py` 和 `.exe`。
- [models.py](../code/app/models.py) 定义 `TargetSpec`、`CampaignConfig`、`ExecutionResult` 和 `Finding`。GUI 独有的 `GuiConfig` 在 [gui_campaign.py](../code/app/gui_campaign.py)。
- [ui_layout.py](../code/app/ui_layout.py) 负责布局和可滚动配置区，[ui_theme.py](../code/app/ui_theme.py) 生成样式和图标。[presentation.py](../code/app/presentation.py) 统一界面与报告中的结果文字。切换目标、模式或图形执行方式时清除已绑定的用例和允许名称。
- 测试和重放运行于后台线程，事件经 `SimpleQueue` 传给 Tk 主线程，界面用 `after` 更新状态、进度、日志和问题表。运行时锁定配置。停止测试通过事件通知执行器。目标工作目录为入口所在目录。
- GUI 启动一个独立子进程，后台读取输出。驱动先按 PID 筛选可见顶层窗口，再核对控件进程。不接管已有实例或其他进程的窗口。任务结束会尝试关闭本次启动的目标进程树。

## 图形报告与跨应用验证

1. 进程启动后，[GuiCampaign](../code/app/gui_campaign.py) 记录 PID 和步骤开始、动作、结束、错误及退出事件。执行断言时，[gui_scenarios.py](../code/app/gui_scenarios.py) 保留控件读数。未取得文本记为 `null`，读到空文本保留空字符串。
2. [gui_results.py](../code/app/gui_results.py) 结合原始计划和事件生成 `report_version = 2` 的结果。`step_results` 保留未执行步骤。`checks_passed`、`checks_failed` 只计得到确定结果的断言，`checks_total` 含未执行的计划断言。`last_action_step` 记录最后一次发出操作的位置，`current_step` 记录最后进入的步骤。仅观察到目标自行退出时填充 `exit_code` 与 `exit_kind`。
3. [gui_html.py](../code/app/gui_html.py) 使用相对链接生成明细、问题页和控件快照入口。手动重放另起进程，`replay_of` 指向原运行。先写入重放结果，再刷新两处 HTML，确保首次重放后即可跳转。`replay_runs` 保存最近一次重放的运行编号、进程和指纹等字段。
4. [ui_reports.py](../code/app/ui_reports.py) 在当前窗口显示本机历史。[report_library.py](../code/app/report_library.py) 仅读取标准目录中的图形摘要，区分正式运行、检查、试跑、重放、修复对照和历史版本。筛选刷新不会执行历史程序或改写旧记录。
5. 导出时，`verify_run` 用配置和原始事件重建步骤，核对控件、读数、PID、计数、问题与重放关系。若证据不符则拒绝本次导出。[report_brief.py](../code/app/report_brief.py) 按程序入口路径分配本次编号，输出限定字段，将独立 HTML 写入 `code/data/exports/`。编号不会泄露路径。核对工作用于发现缺失或矛盾，无法鉴别整套记录是否经过一致改写。

两款自编应用复用上述路径，用例中分别保存控件定位条件和业务期望。示例菜单负责预填配置，运行时也可以直接扫描目录选择入口。详见[八次实测](reports.md)。

## 缺陷与修复对照

- [ComparisonPanel](../code/app/ui_comparison.py)在 Tk 主窗口内展示检查点和五项状态。后台线程串行执行，[主控制器](../code/app/ui.py)通过队列传回步骤事件和阶段快照。对照与首页运行互斥，停止请求传递给当前运行或重放。
- [GradebookComparison](../code/app/gradebook_comparison.py)固定两个教学入口，核对 22 步用例的前 10 步与历史用例一致，另保留 14 步正常用例。每个阶段前及最终判定前核对两个入口与三份用例的 SHA-256。重放使用原问题记录，启动前复核入口与截取的步骤。
- 每次复用 [GuiCampaign](../code/app/gui_campaign.py) 和 [RunStorage](../code/app/storage.py)。通过运行配置、实际步骤事件、摘要和异常现场核对进程、动作、步号、断言读数与退出码。只有缺陷版与独立重放命中同一除零异常、修复版全部通过、两版正常流程都通过时才给出 `verified`。
- 每阶段结束后更新 `code/data/comparisons/compare-<UTC 时间>/comparison.json` 和[离线 HTML](../code/app/compare_report.py)。每个阶段保留独立的 `run-*/`。总报告使用相对链接。若实验中断，已完成的阶段仍可单独查看。详见[对照实验](comparison.md)。

## 可视化用例编辑器

[界面布局](../code/app/ui_editor_layout.py)把控件库、步骤表单和用例步骤嵌在主窗口内。[编辑控制器](../code/app/ui_editor.py)保存当前草稿和已提交步骤，捕获界面事件，将已确认的采集或试跑交给主窗口的启动流程。确认前不会创建运行目录。回调通过主窗口队列更新编辑器，正式运行、试跑与已有重放记录分别保存。

[用例数据层](../code/app/scenario_editor.py)使用 [GuiStep 和 GuiScenario](../code/app/gui_scenarios.py)。定位器优先使用控件类型和 ID，缺少 ID 时考虑可访问名称。在多窗口中增加窗口名，为列表项增加父 ID。筛选只改变展示顺序，仍在全部采集结果中检查定位是否唯一。保存复用运行时解析器，避免产生无法重新载入的文件。

- `Timeline` 存储步骤版本和最多 60 次撤销。表单在点击添加或更新后才提交。新建、打开和离开时检查未保存更改。默认保存用排他创建避免覆盖。另存为经文件对话框确认后，先写同目录临时文件再替换。
- `Snapshot` 关联已执行的步骤序列和控件数据。首页的步骤序列为空。只有前置步骤逐项相同时才展示对应快照。切换程序、模式或固定参数时清除控件缓存。快照不嵌入用例。
- `GuiCampaign` 的 `capture_after` 仅适用于步骤用例。试跑从头执行选定范围，成功后在关闭进程前采集控件。读取失败、目标退出或用户停止时，不发布新的编辑器快照。试跑会保存单独的 `summary.html`，并在运行配置和摘要中标注 `capture_after`。正式运行保持原有流程。
- 个人用例默认保存到 `code/data/scenarios/`，独立于 `code/data/runs/`。两个目录都由 Git 忽略。项目自带用例在 `code/scenarios/` 中维护。

## StudentManager 的应用边界

[windowing.py](../code/app/windowing.py) 读取 Windows 返回的显示器标记与可用区域。ProbeFuzz 在创建界面时选取第一块非主显示器。存在副屏时，图形任务启动子进程会设置 `STARTF_USESHOWWINDOW` 与 `SW_SHOWNOACTIVATE`。自带的图形程序在自身进程内设置窗口位置，后台测试时对自身窗口使用 `WS_EX_NOACTIVATE`。WPF 的手动表单采用常规模态对话框。后台表单以非激活方式显示，禁用所属窗口并在关闭时恢复。没有全局键盘钩子、切换主屏或定时移动其他应用的操作。

[StudentManager](../StudentManager/README.md) 的可执行文件内嵌 XAML 资源。它没有导入 ProbeFuzz 的代码，也不读取测试用例。平台通过和 Gradebook 相同的目录扫描、进程启动、UI Automation 操作、文本断言和退出监测机制测试它。

| 应用模块 | 职责 |
| --- | --- |
| [Domain.cs](../StudentManager/src/Domain.cs) | 定义学生与分数规则、筛选、排序、统计和批量提交。数据保存成功后再更新名册和撤销历史 |
| [Storage.cs](../StudentManager/src/Storage.cs) | 维护本地 JSON 文件、写入锁、上一版备份、CSV 读写与整批校验。`--demo` 使用内存中的独立名册 |
| [Program.cs](../StudentManager/src/Program.cs) | 创建应用、选择工作区、加载内嵌界面和构造列表行 |
| [MainView.cs](../StudentManager/src/MainView.cs) 与 [WindowLayout.cs](../StudentManager/src/WindowLayout.cs) | 名册、翻页、学生详情、快捷键、上下文菜单、拖放、紧凑布局和会话记录 |
| [Analysis.cs](../StudentManager/src/Analysis.cs) 与 [Dialogs.cs](../StudentManager/src/Dialogs.cs) | 分数分布、排名回查、学生编辑、导入预览和导出 |

**测试侧**　首页卡片和菜单只预填入口、固定参数与 JSON 路径。图形引擎读取可见控件并核对文本。学生行的 `AutomationId` 由学号确定，如 `Student_S1004`，排序后仍定位到同一学生。表单步骤附上 `window_name`，下拉选项附上 `parent_id`。应用自己的 C# 测试在项目自检时单独运行，不向平台提供业务数据。

## SumatraPDF 的启动与读数

[阅读器示例](../code/app/sumatra_demo.py)只在用户选定的解压目录中寻找唯一入口。每次确认后创建新的配置目录，复制项目的两页 PDF，通过固定参数传递给 `TargetSpec`。Windows 参数经过 `CommandLineToArgvW` 拆分，可保留带引号的中文文件名、空格和空参数。显示器查询临时采用线程级物理坐标，返回前恢复原 DPI 上下文。若从载入到启动之间工作区改变，要求重新载入。

常规控件快照保留控件名称和可用操作。`assert_value` 仅在按选择器定位到唯一的可见非密码 `Edit` 后读取 ValuePattern 当前值，拒绝跨进程、超长或多行值。空字符串可以作为读数，接口不可用时没有读数。`assert_text` 保持对可访问名称的检查。两个断言共用超时、步骤和导出核对逻辑。`Pane` 可用 `class_name` 定位动态提示，仅允许等待和文本断言。

阅读器示例显式开启 `GuiConfig.close_window`。平台在用例结束后检查启动进程的唯一主窗口、所属进程与系统菜单，向该窗口发送 `WM_CLOSE` 并等待至多 3 秒。关闭成功后 `window_closed` 记录返回码，结束方式仍为平台清理。无法识别或超时时走原来的进程清理逻辑。此配置不改变其余目标的默认行为。见[功能与兼容性实验](sumatra.md)。

## Notepad++ 的编辑与只读重开

1. [文档验证面板](../code/app/ui_notepad.py)和[命令行](../code/scripts/check_notepad.py)共用 [NotepadExperiment](../code/app/notepad_check.py)。[文件模块](../code/app/notepad_files.py)分开定义原件、预期字节以及两份独立启动配置。只在新建的 `code/data/notepad/notepad-*/` 下保存样本和设置。
2. 一次完整验证串联两个 [GuiCampaign](../code/app/gui_campaign.py)，编辑与只读重开各自拥有独立进程和正式报告。使用一致的逻辑坐标比对两次启动前的副屏工作区，显示时以物理坐标核对本次进程主窗口的完整边界。这样 UI Automation 初始化导致的 DPI 模式变化不会被误判为副屏断开。
3. [NotepadDriver](../code/app/notepad_driver.py)核对单一编辑区、窗口标题和三个标签页。通过 UI Automation 读取当前标签、Scintilla 编辑区的短文本及状态栏换行和编码。查询只读标志，验证阶段与实际状态一致。`assert_text` 对 `Pane` 中类名为 `Scintilla` 的编辑区允许最多 256 字符的多行预期，保留 CR 与 LF。
4. 操作仅限当前文档适用的菜单项。每次核对进程、窗口、标题、编号、语言和启用状态后再调用。切换标签后检查标题及真实选中状态，保存后检查修改标志。编辑中若未确认保存，退出时使用受控进程清理，避免弹出等待手工确认的保存对话框。只读阶段仅可调用切换标签的菜单。
5. 每次会话后，验证运行事件与摘要，核对正常关闭和窗口位置记录，再检查三份文档与预期、原件的全部字节。[综合报告](../code/app/notepad_report.py)包含两次文件读数和原始图形报告的链接。用户停止、断言失败、未完成和崩溃分别记录。见[操作指南](notepad.md)。

## 7-Zip 的文件与界面验证

1. [ArchivePanel](../code/app/ui_archive.py) 负责选目录、确认操作、后台执行、停止与打开报告。[命令行](../code/scripts/check_7zip.py)复用同一个 [ArchiveExperiment](../code/app/archive_check.py)。每次在 `code/data/archives/archive-*/` 创建独立任务。输入固定为六个课程样本。
2. `7z.exe` 负责压缩、输出清单、测试、解压。Python `zipfile` 独立读取和生成 ZIP。每阶段核对目录条目、相对路径与文件字节，保留每次命令的输出、错误、返回码和 SHA-256 读数。每次命令可停止，30 秒超时和普通非零退出均不会单独判为崩溃。
3. 启用界面时，[GuiCampaign](../code/app/gui_campaign.py) 新建运行，以刚生成的 7z 作为 `7zFM.exe` 的启动参数。副屏模式用 [windowing.py](../code/app/windowing.py) 请求隐藏启动，定位该进程唯一的 `7-Zip::FM` 主窗口，核对物理坐标后以不激活方式显示。副屏工作区改变会中止该次窗口验证。
4. [ArchiveDriver](../code/app/archive_driver.py) 继承常规 UI Automation 驱动。第 7 步必须观察到目标路径和子目录完整清单。若仍停留在原根目录，只有本次进程、特定窗口、已知压缩包、预期清单和唯一选中的“资料”都匹配时，才调用一次按文字识别的原生菜单“文件 → 打开”。普通用例不启用此逻辑。
5. `assert_selected` 读取目标 `SelectionItem.CurrentIsSelected` 并在事件中保留 `selection`。关闭前额外采集四个条目的状态和状态栏原文。计数差异作为独立观察，见[图文实测](reports/7zip-study.html)。[综合报告](../code/app/archive_report.py)通过 `gui_run` 关联标准图形报告，检查运行记录和目标窗口的正常关闭事件。

## GUI 执行路径

| 操作入口 | 执行方式 | 可查证的结果 |
| --- | --- | --- |
| 检查控件 | `inspect_only` 优先。一轮采集名称、类型、窗口、AutomationId、父 ID、启用状态及可用操作 | `gui_controls.json` 与控件表 |
| 试跑并采集 | 重新启动并执行到指定步骤，成功后保存当前界面，可继续选择弹窗或下拉项 | 独立试跑报告、成功时的 `gui_controls.json` |
| 执行用例 | 读取 JSON 后预览，开始后每一步重新查找唯一匹配的控件，执行操作、等待或断言 | `gui_events.jsonl` 记录步骤，`summary.json` 记录结论 |
| 仅观察 | 连续采集可见按钮和编辑框状态，不自动点击或填值 | 状态摘要与候选描述 |
| 指定控件 | 界面要求填写精确名称，只从允许的候选中选择，优先较少使用的控件 | 状态摘要、候选描述与动作记录 |

**执行范围**　图形目标启动前显示确认框。检查和观察也会启动并关闭目标。检查控件的快照目录独立保留，切换目标后清除。敏感名称拦截和 PID 过滤无法提供沙箱隔离。

[gui_scenarios.py](../code/app/gui_scenarios.py) 接受最多 64 KiB、1 至 30 步的用例。每步要求 `control_type`，通常以 `automation_id` 或 `name` 定位，可添加 `parent_id` 和 `window_name`。等待和检查状态窗格还可按 `class_name` 定位。每次扫描返回至多 200 个控件，跳过密码控件。当前检查窗口显示平面表格，父控件 ID 有可能为空。

WPF 的主窗口控件树中也可能包含刚打开的对话框。详细扫描从直接父控件向上查找同一进程内最近的 `Window`，保留其标题及直接父控件的 ID。最多查询 32 层，找不到时使用本次枚举的顶层标题。每棵窗口树只在当前快照中缓存父控件信息，避免弹窗开合后沿用旧标题。

- `wait` 检查控件是否出现，`assert_text` 检查可访问名称，`assert_value` 检查输入框实际值，`assert_selected` 检查列表项、数据项、树节点或标签页是否已选中。每步等待范围为 0.1 至 15 秒，默认 3 秒。
- `invoke`、`set_text`、`select`、`expand`、`collapse`、`scroll` 依赖目标公开的 UI Automation 操作。控件不唯一时停止该用例，避免猜测。
- 动作执行前记录步骤和最近一次可读控件快照。用例执行过动作时，在结束前额外观察进程退出最多 0.75 秒。延迟发生的错误可能漏报，当前没有通用 GUI 卡死检测。

### 下拉框与目标选项

[gui_combo.py](../code/app/gui_combo.py) 先请求 UI Automation 展开。标准 Win32 下拉框用 `CB_GETDROPPEDSTATE` 核实状态，其他控件使用公开的展开状态。若标准控件仍收起，重新核对目标 PID、句柄、窗口类、可见性、启用状态和密码属性，然后最多发送一次有超时限制的 `CB_SHOWDROPDOWN`，再次读取状态。全程不发送全局按键，不强制切换前台窗口。

实际展开后才产生 `combo_expanded`，其中 `method` 为 `uia` 或 `win32`。紧接的 `select` 步骤在找到唯一可见且可用的目标后产生 `option_ready`，选择操作完成与否仍查 `scenario_step_ended`。未能展开或选项不可用时，诊断包含步骤和窗口名称。选项选择后的业务结果仍需通过后续断言核对。

### 怎样读结果

| 观察 | 记录 | 是否新增崩溃记录 |
| --- | --- | --- |
| 所有步骤完成且通过检查 | `scenario_status=passed` | 否 |
| 已定位但文本、输入框值或选中状态不符合预期 | `assertion_failed` | 否，单独记录断言结果 |
| 控件缺失、匹配歧义、操作不支持 | `incomplete` | 否 |
| 进程提前退出或用户停止 | 可能为 `interrupted` 或 `stopped`，另查进程退出事件 | 需独立的异常证据 |
| 捕获崩溃或未处理异常 | JSON 用例为 `crashed`，任务为 `failed` | 是，保存 `Finding` |

`status` 是任务状态，`scenario_status` 仅在配置用例时出现。界面动作已经返回时，目标可能仍在处理消息。即使 `completed_steps` 达到总步数，仍要检查最终结论和退出证据。

GUI 流程将自然退出码 0 视为正常。异常退出时，[classifier.py](../code/app/classifier.py) 根据已知 Windows 退出码、原生断言信息和异常堆栈特征分类。[windows_crash_events.py](../code/app/windows_crash_events.py) 尝试读取已有的 Application Error 1000 事件，核对 PID、可执行文件路径和时间。普通非零退出只有在匹配到额外崩溃证据时才升级为崩溃。事件不存在或无法读取时仍可使用标准错误和退出码。

## 控制台路径

[Campaign](../code/app/campaign.py) 从默认或自定义 UTF-8 种子开始，经 `corpus.py` 和 `mutation.py` 生成输入，[executor.py](../code/app/executor.py) 运行进程并限制输出、处理取消及超时。正常结果按行为特征加入语料库。普通程序错误单独记录，启动失败终止任务。疑似异常按类型和指纹复验，稳定结果交给 `minimizer.py` 尝试缩短输入。此路径的自动复验和最小化仅针对控制台输入。

## 数据与重放

单次运行由 [RunStorage](../code/app/storage.py) 在 `code/data/runs/run-<UTC 时间>/` 创建独立目录。自动对照在当组目录下创建相同格式的子目录。主要 JSON 文件通过临时文件替换写入，JSONL 逐条追加。部分证据和 HTML 直接写入。中断后应先检查文件是否齐全。

| 相对运行目录 | 内容 |
| --- | --- |
| `campaign.json` | 目标及配置，按模式附加 GUI 配置与用例 |
| `cases.jsonl`、`corpus.json` | 控制台执行明细与语料。GUI 步骤查 `gui_events.jsonl` |
| `summary.json`、`summary.html`、`findings.json` | 任务结论、摘要页面和初次问题列表。`GuiCampaign._write_report` 保存摘要并调用 `reporter.generate_gui_report` 生成页面 |
| `findings/finding-001/` 等 | 元数据、标准输出和错误、问题详情。GUI 异常另存 `gui_evidence.json` |

[replay.py](../code/app/replay.py) 按原目标模式分派。GUI 重放从原配置恢复用例，按证据中的 `scenario_step` 截取步骤，创建新运行并比较类型与指纹。[reporter.py](../code/app/reporter.py) 保存原问题的 `replay_result.json`，更新问题详情和汇总页。`summary.json` 用 `replays` 按问题 ID 记录最新手动重放。原始任务状态、问题数和 `findings.json` 中的自动确认信息保持不变。旧资料不全时单独提示报告更新问题。重放会再次启动目标，历史记录内的绝对路径可能已经失效。

运行资料含本机路径、控件名称、输入和输出，默认由 Git 忽略。另见[限制说明](limitations.md)及[本轮实测](TEST_RESULTS.md)。
