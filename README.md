# ProbeFuzz

**Windows 桌面应用测试平台 · 软件安全课程项目**

输入待测软件所在目录，选定入口和测试用例，ProbeFuzz 就会启动目标、操作窗口并检查结果。若进程异常退出，平台会保留最后操作、退出码与可用的异常栈，并支持在独立进程中重放。

**[下载演示视频 · 3 分 08 秒](https://raw.githubusercontent.com/stubborn123456/ProbeFuzz/main/video/demo.mp4)**　·　[视频章节与复现步骤](video/README.md)　·　[开发与调试对话](prompt/README.md)　·　[课程核对表](docs/SUBMISSION.md)

[下载完整项目 ZIP](https://github.com/stubborn123456/ProbeFuzz/archive/refs/heads/main.zip) 后解压，双击 `video/index.html` 可按章节播放，双击 `prompt/index.html` 可搜索对话。离线阅读和观看无需安装 Python。

[![演示视频封面，点击查看仓库内的 MP4 文件](video/poster.jpg)](video/demo.mp4)

**录像中的问题**　Gradebook 添加 48 分后筛选及格成绩，列表变空。第 10 步计算平均值时触发 `ZeroDivisionError`，平台在第 11 步观察到进程退出。重放指纹一致，修复版通过同一份 22 步用例。这是自编程序中保留的教学缺陷。

同一段录像还展示了 StudentManager 新增学生的 10 步用例，以及 Notepad++ 的 41 步文档验证。[四次正式运行的简报](video/brief.html)中三次通过、一次目标崩溃。离线简报和其他 HTML 报告请在解压后打开。

[课程实验报告 · 两页 PDF](output/pdf/ProbeFuzz-Desktop-Study.pdf) · [同内容离线网页](docs/reports/desktop-study.html)

**第三方应用实测**

- [Notepad++ 编辑、转码与重开](docs/reports/notepad-study.html)使用三份课程文档，在简体中文和英文界面共完成 82 步，52 条界面断言与 12 次文件比对均通过。另做了一次错误编码预期对照，见[复跑指南](docs/notepad.md)。
- [7-Zip 压缩、浏览与还原](docs/reports/7zip-study.html)每次比对 6 个文件的 4 种读回结果。两次正式运行各完成 14 步和 6 条选中状态断言。报告保留了列表与状态栏计数不一致的截图。见[复跑指南](docs/7zip.md)。
- [SumatraPDF 双页阅读与缩放](docs/reports/sumatra-study.html)在 Windows 11 上完成两次正式运行，共 24 步、14 项断言全部通过。另用中文路径和故意写错的页码预期验证兼容性与失败分类。见[操作指南](docs/sumatra.md)。

**先看实测结果**　[打开八次测试的离线简报](docs/reports/desktop-brief.html)或查看[报告中心截图与复现实验](docs/reports.md)。同一套平台操作了 Win32 和 WPF 两款桌面应用。八次运行中，三次通过，两次断言失败，两次找不到控件，一次触发了 Gradebook 已知的除零缺陷。四条故意写错的测试用例用来检查平台是否会误报崩溃。

第一次使用可以点 **修复对照 → 开始对照**，观察 [Gradebook 同一条用例在两个版本上的结果](#缺陷与修复对照)。平台会捕获除零异常、在新进程中重放，再验证修复版可以继续录入并正确计算均分。要自己设计用例，点 **载入示例 → 编辑器示例** 打开[可视化用例编辑器](#可视化用例编辑器)，用鼠标选取控件、设置操作和断言，检查 [StudentManager](#studentmanager-学生管理) 中新增学生后的结果。

[当前进度](docs/PROGRESS.md) · [架构](docs/architecture.md) · [实测结果](docs/TEST_RESULTS.md) · [变更记录](docs/CHANGELOG.md) · [开发计划](docs/ROADMAP.md) · [中断后接续](docs/HANDOVER.md)

---

## 目录

- [项目简介](#项目简介)
- [环境要求](#环境要求)
- [安装](#安装)
- [使用方法](#使用方法)
- [Notepad++ 文档验证](#notepad-文档验证)
- [7-Zip 压缩与浏览](#7-zip-压缩与浏览)
- [SumatraPDF 双页阅读](#sumatrapdf-双页阅读)
- [报告中心与跨应用验证](#报告中心与跨应用验证)
- [缺陷与修复对照](#缺陷与修复对照)
- [可视化用例编辑器](#可视化用例编辑器)
- [StudentManager 学生管理](#studentmanager-学生管理)
- [输入说明](#输入说明)
- [输出与报告](#输出与报告)
- [重放功能](#重放功能)
- [运行单元测试](#运行单元测试)
- [限制与说明](#限制与说明)
- [合法使用声明](#合法使用声明)

---

## 项目简介

ProbeFuzz 从待测软件目录选择入口，在独立进程中运行目标。Windows 图形模式可以读取可访问控件、执行多步操作、检查文本、输入框值和选中状态、捕获异常退出并重放。控制台模式保留了 UTF-8 文本测试功能。

| 想做什么 | 从哪里开始 |
| --- | --- |
| 看一次完整的测试与缺陷重放 | [录像与复现步骤](video/README.md) · [四次正式运行的简报](video/brief.html) |
| 运行或修改平台 | [源代码](code/) · [程序入口](code/main.py) · [测试用例](code/scenarios/) |
| 查看两款独立教学应用 | [成绩统计器](demo_target/gradebook.py) · [学生管理系统](StudentManager/README.md) |
| 查阅与大模型的开发过程 | [对话与附件索引](prompt/README.md) · [第十轮调试摘要](prompt/16_round10.md) |

- 自动扫描目标目录，发现 `.exe` / `.py` / `.bat` / `.cmd` 入口
- 通过文本变异（9 种算子）生成测试输入
- 捕获崩溃（Windows 异常码）、未处理异常、超时
- 控制台模式支持重复验证和输入最小化（delta debugging）
- Tkinter 图形界面 + HTML 报告生成
- 按异常类型和指纹重放验证
- 图形模式通过 Windows UI Automation 访问本次启动进程的可见控件。可视化编辑器可以创建、试跑并保存多步用例，兼容已有 JSON 文件
- 控制台模式可选择 UTF-8 文本种子文件，让测试从适合目标格式的输入开始变异；程序无法启动时立即停止并保存原因

较早的控制台实验记录见 [jq 1.6](docs/jq-experiment.md) 和 [XML、Base64](docs/other-software-experiments.md)。当前主线使用本仓库自带的 Windows 界面程序。

## 环境要求

- Windows 10/11
- Python 3.9+（推荐使用 Anaconda 环境）
- 平台界面需要 Tkinter 和 `Pillow>=9.2`。图形测试需要交互式 Windows 桌面、`pywinauto` 及其依赖。自动化测试需要 `pytest`
- 独立的 [StudentManager](StudentManager/README.md) 使用 Windows 的 .NET Framework 4.8 或 4.8.1，构建脚本调用系统 C# 编译器。目标程序本身无需 Python

## 安装

[下载项目 ZIP](https://github.com/stubborn123456/ProbeFuzz/archive/refs/heads/main.zip) 并解压，或运行 `git clone https://github.com/stubborn123456/ProbeFuzz.git`。进入包含 `README.md` 的目录，在 PowerShell 中运行以下命令。

```powershell
# 在本地项目根目录安装依赖
python -m pip install -r code/requirements.txt

# 若要测试 StudentManager，先构建该应用。Gradebook 实验可跳过此步
.\StudentManager\build.cmd
```

## 使用方法

### 图形界面启动

安装依赖后双击 [code/ProbeFuzz.cmd](code/ProbeFuzz.cmd)，或者在项目根目录执行以下命令。

```powershell
python code/main.py
```

启动脚本会设置 UTF-8 编码。本机优先使用 `D:\anaconda3\envs\pytorch\python.exe`，其他机器找不到该路径时使用 `python`。可通过环境变量 `PROBEFUZZ_PYTHON` 指定解释器的完整路径。

**双屏工作**　ProbeFuzz 和三个自带的图形应用优先在 Windows 枚举到的第一块副屏打开。StudentManager 的新增、编辑、归档和数据工具窗口跟随所属窗口。双屏测试时平台会请求以不激活窗口的方式启动目标。单屏沿用常规启动方式。手动打开平台时主窗口可能获得焦点，第三方程序、输入法和系统对话框也可能自行选择位置。独立双击 `StudentManager\Demo.cmd` 可以手动体验。

![ProbeFuzz 首页的修复对照、用例编辑器、示例和目录入口](docs/images/workspace-comparison.png)

1. 在左侧选择测试模式。点 **浏览** 选待测目录会自动扫描。也可以粘贴路径后按回车或点 **重新扫描**。
2. 在 **程序入口** 下拉框中明确选择文件。图形模式支持 `.exe` 和 `.py`。切换目录、入口或模式后，需要重新选择用例、种子和固定参数。
3. 选择执行方式。**执行用例** 支持新建、编辑、打开和预览用例，**仅观察** 会连续记录窗口状态，**指定控件** 仅操作按精确名称指定的按钮和文本框。切换执行方式会清除上一种方式的用例或允许名称。
4. 点 **开始测试**。图形模式需核对目标、操作范围与参数后确认。运行中配置锁定，可用 **停止测试** 提前结束。**检查控件** 可以单独执行一次检查，保留已选择的用例。
5. 右侧显示进度、运行结论、问题数与最近重放结果。可切换 **执行步骤**、**实时日志**、**问题列表** 和 **控件快照**。结束后点 **查看报告** 打开本次汇总，点 **运行目录** 查看本次记录。

**控制台模式**　选择“标准输入”或“命令行”。点击“选择文件…”可载入最多 32 个 UTF-8 文本文件，每个文件是一个种子，最多 4096 字节。点击“清除”恢复默认种子。`argv` 种子不能包含 NUL。固定参数和随机种子在“更多参数…”中设置。种子内容会写入运行记录，分享前请检查敏感信息。

### Notepad++ 文档验证

1. 准备含 `notepad++.exe` 的可信目录。推荐单独解压 [Notepad++ 8.9.9.1 x64 便携版](https://github.com/notepad-plus-plus/notepad-plus-plus/releases/tag/v8.9.9.1)，保留 `localization` 目录。
2. 点击 **载入示例 → Notepad++ · 编辑、转码与重开**，选择程序所在文件夹。切换编辑器界面语言，录屏时可勾选 **演示停顿**。需要副屏时先核对底部提示和确认框。
3. 点击 **开始验证**。平台创建三份文档副本，验证大小写、撤消与恢复、换行转换、UTF-8 与 UTF-16 LE 转码和保存。首个进程关闭后，另一个只读进程重新打开三份文件。期间请让平台自行切换标签。
4. 点选表格中的文档，对照原文和重开后的正文。点 **验证报告** 查阅两次磁盘比对及分步记录。返回首页，在 **报告中心** 搜索 `notepad++`，每次完整实验会出现编辑和只读两条记录。

![三份文档的格式、两次文件比对和原文与重开内容对照](docs/images/notepad-passed.png)

详见[复跑与结果解释](docs/notepad.md)、[实测报告](docs/reports/notepad-study.html)和[四条记录的编号简报](docs/reports/notepad-brief.html)。只想在有副屏时启动，可以用命令行的 `--require-secondary`。

### 7-Zip 压缩与浏览

1. 准备含 `7z.exe`、`7z.dll`、`7zFM.exe` 的可信程序目录。本轮使用 [7-Zip 官方发布的 26.06 x64](https://github.com/ip7z/7zip/releases/tag/26.06)，程序独立于仓库。
2. 点击 **载入示例 → 7-Zip · 压缩、浏览与还原**，选择目录。保留 **文件与界面**，确认底部提示“副屏”，点击 **开始验证** 并确认。若只想在后台执行文件比对，选择 **仅文件**。
3. 先观察平台用 `7z.exe` 压缩、列出、测试、解压，以及与 Python 双向读写 ZIP。再看 `7zFM.exe` 在副屏打开新建的 7z 包、切换选中项、进入“资料”目录并关闭。平台只用本次生成的六个样本。7-Zip 可能记住最近路径和窗口位置。
4. 点击 **验证报告** 查看四组文件比对、命令返回码和界面逐步报告。返回首页，进入 **报告中心** 搜索 `7zFM` 可单独查看正式界面记录。

![文件与界面验证完成，状态栏计数差异单独标注](docs/images/7zip-passed.png)

查看[图文实测报告](docs/reports/7zip-study.html)、[两次正式界面简报](docs/reports/7zip-brief.html)及[命令行与对照方法](docs/7zip.md)。首次中文路径验证曾停在第 8 步，增加目录核对后复测通过。本组实验未观察到目标崩溃。

### SumatraPDF 双页阅读

1. 从 [SumatraPDF 下载页](https://www.sumatrapdfreader.org/download-free-pdf-viewer)取得便携版，解压到项目外的独立目录。本次实测版本为 3.6.1 x64。仓库未附带阅读器。
2. 点 **载入示例 → SumatraPDF · 双页阅读与缩放**，选择解压目录。可先点 **检查控件**，再点 **开始测试**。确认后平台用独立配置打开[两页课程 PDF](output/pdf/ProbeFuzz-Desktop-Study.pdf)的副本。
3. 观察页码从 1 变为 2 再回到 1，缩放从 80% 变为 100% 再回到 80%。点 **查看报告** 核对实际读数。每次运行含一次等待、四次点击和七次断言。

查看[正式界面截图](docs/images/sumatra-passed.png)、[实测报告](docs/reports/sumatra-study.html)及[独立命令和对照方法](docs/sumatra.md)。本次用例没有发现阅读器崩溃。异常捕获与重放见[缺陷与修复对照](#缺陷与修复对照)。

### 报告中心与跨应用验证

1. 首页的 **正常流程** 会载入 Gradebook。构建 StudentManager 后，用 **载入示例 → 编辑器示例** 体验另一款程序。检查入口和步骤，再点 **开始测试**。
2. 在 **载入示例 → 失败分类演示** 中选择同一程序的“错误预期”或“缺失控件”。前者可比对期望和实测值，后者会停在未找到的控件处。两类结果都应显示零个崩溃问题。
3. 点 **报告中心**，选中一条记录后点 **查看报告**。按结论筛选或搜索程序名。用 Ctrl、Shift 多选，或点 **全选当前 → 导出简报 → 最近简报**。默认只列出新版正式图形用例，重放和控件检查要切换记录类型才会显示。

![同一报告中心查看两款桌面应用的八次测试](docs/images/report-center.png)

本机原始报告会包含路径、输入和控件文字。课堂展示可用 `code/data/exports/` 下的编号简报。Git 新检出不带本机历史，启动后先运行一条用例，或下载仓库里的[实测简报](docs/reports/desktop-brief.html)并用浏览器打开。详见[完整操作和结果解读](docs/reports.md)。

### 缺陷与修复对照

点击首页的 **修复对照 → 开始对照**。核对目标和操作范围后确认，平台依次运行内置成绩统计器的五个独立进程。每个进程从空名册开始。双屏时平台和两版成绩统计器优先使用副屏。

1. 缺陷版载入[22 步用例](code/scenarios/gradebook-comparison.json)。录入 48 分，筛选及格记录，点击计算平均分。第 10 步后发生 `ZeroDivisionError`。平台自动从新进程重放，并核对原异常指纹。
2. 修复版执行同一份用例。第 11 步应显示 `No grades to average`。继续录入 82 分，恢复全部成绩后，平均分应是 **65.0**。
3. 两版各执行一次[14 步正常用例](code/scenarios/gradebook.json)，核对原有的添加、选择和筛选功能。全部条件满足后，页面显示 **修复验证通过**。

![缺陷版在第十步后抛出除零异常，修复版通过全部步骤，两次正常流程均通过](docs/images/gradebook-comparison.png)

点 **对照报告** 查看五份运行记录和异常证据。下次启动后可从 **修复对照 → 最近报告** 打开上次记录。只想试跑一个版本时，用 **载入示例 → Gradebook · 单独测试版本**。也可以手动选择 `demo_target` 目录及两个入口，按[实验指南](docs/comparison.md)复核输入、控件结果和堆栈。该功能专用于自编教学样例。

### 可视化用例编辑器

**先试一遍**　点右上角 **载入示例 → 编辑器示例**，打开[新增学生与核对班级](code/scenarios/editor-student.json)。选中第 4 步，点 **试跑至第 4 步并采集**，核对 `StudentManager.exe`、`--demo` 后确认。左侧搜索“软件二班”，选主要操作为“选择”的列表项。中间可以查看它属于“新增学生”窗口，父 ID 为 `StudentGroup`。点“取消”退出这次选取。想运行原有 10 步时，点 **保存并使用 → 开始测试**。

![左侧控件库、中间的定位条件和操作、右侧的步骤与试跑入口](docs/images/editor-case.png)

**自己创建用例**　先选择图形程序目录和入口，或在首页点 **学生管理** 预填演示参数。点 **用例编辑器**。已经载入示例时先点 **新建**，输入用例名称。

1. 点 **采集首页** 并确认。也可以从测试页的 **控件快照** 双击一个控件进入编辑器。
2. 在左栏按名称、类型或 ID 搜索。选“可操作”可以隐藏只能检查的控件。中栏自动选择定位条件，显示是否唯一。相同名称的控件可勾选窗口、父 ID 等区分。
3. 从“操作或断言”选择点击、输入文本、展开、选择、收起、滚动、等待出现、断言文本、断言输入框值或断言选中状态。选项随控件能力变化。设置参数和超时后点 **添加步骤**。“断言文本”可用“用当前值”填入采集时的名称。“断言输入框值”需要自己填写预期。“断言选中状态”填“已选中”或“未选中”。
4. 需要弹窗或下拉选项时，在右栏选中打开窗口或展开列表的步骤，点击 **试跑至第 N 步并采集**。确认后会重新启动应用，从头执行至该步。通过后左上角切换到新快照。改动前面步骤后，需要重新采集依赖这些步骤的界面。
5. 双击步骤可以修改目标、操作与预期，点 **更新第 N 步** 提交。步骤支持上下移动、复制、删除、撤销和重做。**JSON 预览** 只供查看。可通过 **另存为** 指定位置。
6. 点 **保存并使用** 回到测试页，再点 **开始测试** 运行整条用例。新增和改动的用例默认保存在 `code/data/scenarios/`，同名文件自动加编号，原示例保留。以后选择相同入口和参数，点 **打开用例** 即可继续使用。

**试跑会实际执行操作**，请使用演示数据。页面里的“断言文本”精确比较控件公开的名称，输入框的名称可能是提示语。建议选择带固定 ID 的结果标签。完整的[十步配置表和排查方法](docs/editor.md)包含[下拉框实测](docs/images/editor-dropdown.png)和[运行结果](docs/images/editor-passed.png)。

### StudentManager 学生管理

![独立学生名册、班级筛选、分科成绩和详情](docs/images/student-roster.png)

**先单独体验**　双击 `StudentManager\Demo.cmd`。选择学生，双击打开编辑窗口，再从“成绩分析”按班级和科目统计，点击排名即可定位到个人详情。演示模式每次从 12 名虚构学生开始。关闭后放弃名册修改。需要持久保存时使用 `StudentManager\Start.cmd` 或直接打开 `StudentManager\bin\StudentManager.exe`。详见[独立应用说明](StudentManager/README.md)。

**从平台运行**　双击 [ProbeFuzz.cmd](code/ProbeFuzz.cmd)。首页点击 **学生管理** 可预览第一条用例，右上角 **载入示例 → StudentManager** 提供全部六条。点击 **开始测试**，核对目标路径与 `--demo` 参数并确认。每次运行创建独立报告。可对照[平台实测](docs/images/student-probe.png)。

**手动选择目录**　选择 `StudentManager\bin`，入口选 `StudentManager.exe`，模式选“图形界面”。在“更多参数…”把固定参数设为 `--demo`。点击“检查控件”查看名称和 ID，再用“执行用例”加载以下任一 JSON。每条用例先比对界面上的“演示模式”，如果启动了本地名册，第一步断言失败，后续操作不会执行。

| 用例 | 步骤数 | 可见结果举例 |
| --- | ---: | --- |
| [新增、编辑与撤销重做](code/scenarios/student-enroll.json) | 30 | 新增学生后人数变为 13，修改成绩、撤销和重做时均分依次显示 72.0、92.0、72.0 |
| [组合筛选与成绩分析](code/scenarios/student-analysis.json) | 30 | 软件一班数学均分 76.3，及格率 66.7%，选择排名第三的学生回查个人详情 |
| [表单校验与取消](code/scenarios/student-validation.json) | 26 | 空姓名、重复学号和越界成绩均出现提示，取消后人数不变，搜索无结果时平均分显示“—” |
| [分页、归档与恢复](code/scenarios/student-archive.json) | 30 | 翻页选人，取消和确认归档，恢复到名册，再按标星和均分检查结果 |
| [CSV 批量导入](code/scenarios/student-import.json) | 28 | 校验重复学号，预览两行示例，导入、撤销和重做后人数为 14、12、14 |
| [缺考、零分与及格线](code/scenarios/student-scores.json) | 25 | 对同一学生补录 0 分和 60 分，综合及格率依次为 63.6% 和 72.7% |

六条用例共 169 步，包括 86 个操作和 83 次文本断言。平台通过 Windows UI Automation 核对窗口上的结果，运行中不读取目标源码或名册文件。界面主动拦截错误输入且提示符合预期时，该项检查通过。第五轮未向 StudentManager 植入崩溃，重放演示仍使用下面的 Gradebook。

### 图形用例演示

1. 点击首页的 **正常流程**，或在右上角 **载入示例** 菜单中选择。平台填入 `demo_target`、`gradebook.py` 和 [gradebook.json](code/scenarios/gradebook.json)，右侧预览 14 步。此时尚未启动目标。
2. 可选操作为点击 **检查控件** 并确认。可在“控件快照”查看窗口、名称、类型、控件 ID、父 ID 和可用操作。“快照目录”始终指向该次检查生成 `gui_controls.json` 的目录。
3. 点击 **开始测试** 并确认。平台依次添加 82 分和 48 分，检查平均分，选中一条记录，展开筛选下拉框，选择 `Passing grades`，再核对筛选结果。
4. 正常运行应显示 **14 / 14、用例通过、0 个问题**，最后一条断言为 `Count: 1 | Average: 82.0`。可对照[实测界面](docs/images/passed.png)。

**仅观察和检查控件也会启动并关闭目标。** 请保持桌面已解锁。若筛选项 `Passing grades` 超时，参见[桌面测试排查](docs/testing.md#gradebook-筛选项超时)。

JSON 的 `name` 是用例名称，`steps` 最多包含 30 个步骤。每一步用 `op` 指定操作，用 `target` 精确匹配 `control_type` 和 `automation_id` 或 `name`，可加 `parent_id` 或 `window_name` 缩小范围。等待或检查状态窗格时还可以按 `class_name` 定位。`timeout` 设置该步等待时间，省略时为 3 秒。

`set_text`、`assert_text`、`assert_value` 和 `assert_selected` 都使用 `text`。三种断言分别核对控件名称、输入框实际值和条目选中状态。`scroll` 使用 `direction`。定位失败、值不可读取或操作无法完成时记录 `incomplete`，读取到的结果不符合预期时记录 `assertion_failed`。

### 捕获真实的 GUI 异常退出

在 **载入示例** 选择 **异常流程**，或点击当前用例文件名更换为 [gradebook-empty-average.json](code/scenarios/gradebook-empty-average.json)。点 **开始测试** 并确认。用例先验证单条成绩的平均分，筛选及格记录后列表为空。第 10 步点击“Calculate average”时，教学版成绩统计器会抛出未处理的 `ZeroDivisionError`，进程以退出码 `1` 结束。

![第 10 步后捕获的未处理异常和重放结果](docs/images/replay.png)

- “问题列表”显示异常类型、最后动作和堆栈。双击问题或点 **问题详情** 打开 HTML。`gui_evidence.json` 包含进程 ID、退出码、最后动作和最近可读的控件快照。若 Windows 提供对应的 `Application Error` 事件，平台会按进程、路径和时间匹配。
- 选中问题后点击 **重放选中问题**，确认后重新执行并比较类型和指纹。成功时会显示 **已重放复现**。原问题数量仍为 1。
- `summary.json` 的 `status=failed` 和 `scenario_status=crashed` 保留首次任务的结论，`replays` 单独记录每个问题最近一次手动重放。`summary.html`、问题的 `report.html` 和 `replay_result.json` 随重放更新。已打开的报告页面需要刷新。

### 模拟异常演示

另一个独立示例使用 `demo_target/gui_demo.py`。在“图形界面”中选择“指定控件”，填入精确名称 `ProbeFuzz Crash`，最大步骤设为 3，启动超时设为 15 秒。点击“开始测试”并确认。该按钮主动返回 `0xC0000005` 模拟异常退出，仅用于验证分类功能。

使用自有或授权的测试环境、测试账号和测试数据。建议先检查控件。精确名称用逗号分隔，敏感名称拦截只能覆盖部分情况，启动、操作或关闭软件本身也可能产生副作用。

### 快速演示

以下简化命令运行仓库自带的演示目标并生成报告：

```powershell
cd code
python demo_run.py
```

```powershell
# 对演示目标程序运行测试（命令行方式，无 GUI）
cd code
python -c "
import sys, tempfile, time, threading
from pathlib import Path
sys.path.insert(0, '.')
from app.models import TargetSpec, CampaignConfig
from app.storage import RunStorage
from app.campaign import Campaign

target = TargetSpec(
    target_dir=Path('../demo_target'),
    entry_path=Path('../demo_target/parser_demo.py'),
    entry_kind='python',
    input_mode='stdin',
)
config = CampaignConfig(max_cases=100, random_seed=42)
storage = RunStorage(Path('data/runs'))
done = threading.Event()
c = Campaign(target, config, storage, on_state=lambda s: done.set() if s in ('finished','failed') else None)
c.start()
done.wait(timeout=60)
print('Findings:', len(storage.all_findings()))
"
```

## 输入说明

| 参数 | 说明 |
|------|------|
| 目标目录 | 待测软件所在目录（平台会递归扫描） |
| 入口文件 | 选择一个可执行文件作为测试对象 |
| 测试模式 | 图形界面 `gui`、标准输入 `stdin`、命令行 `argv` |
| 固定参数 | 在“更多参数…”中设置，含空格的参数用双引号包住，例如 `-view "single page" "D:\资料\课程实验 Report.pdf"` |
| 步数或最大用例数 | JSON 用例步数只读。“仅观察”和“指定控件”可设 1–500 步。控制台填写正整数 |
| 超时 | 图形窗口启动等待为 1–120 秒。控制台单次执行超时为正数 |
| 允许控件的精确名称 | “指定控件”必填，多个名称用逗号分隔 |
| 输入框测试文本 | 仅写入获准的非密码文本框，最多 256 个单行字符 |
| 文本种子文件 | 控制台模式可使用自定义初始输入，每个 UTF-8 文件是一个完整输入 |
| 随机种子 | 在“更多参数…”中设置。行为指纹包含耗时，不同运行的完整序列可能有差异 |

## 输出与报告

Notepad++ 的综合报告在 `code/data/notepad/<实验编号>/index.html`，同级 `results.json` 保留文档读数、文件摘要和两次运行编号。请一并保留 `code/data/runs/` 中的对应记录。样本、配置文件和本机报告不进入 Git。

在[报告中心](#报告中心与跨应用验证)可查阅已保存的图形测试。新版 `summary.json` 和 `summary.html` 记录任务类型、进程、结束原因、逐步耗时、期望与实际读数。图形问题目录另有 `gui_evidence.json`。重放后，`replay_result.json` 和问题详情会记录最近一次重放结果。要完整移动一次测试，请一并复制原运行和独立重放两个同级目录。导出的编号简报可单文件打开。

单次测试会在 `code/data/runs/<run_id>/` 建立独立目录。**修复对照** 单独保存在 `code/data/comparisons/compare-<UTC 时间>/`，其中 `index.html` 和 `comparison.json` 汇总本组结果，各阶段的 `run-*/` 子目录保留独立报告。移动证据时请保留整个目录。

图形模式额外生成 `gui_events.jsonl`。下拉框的 `combo_expanded` 表示已确认展开，`option_ready` 表示已找到可操作的目标选项。检查控件还会生成 `gui_controls.json`。报告可能包含控件名称、输入文字和程序输出，分享前请检查隐私信息。以下文件根据模式和结果生成。

```
run-20241016-120000/
├── campaign.json       # 运行元信息
├── cases.jsonl         # 所有测试用例（逐行 JSON）
├── corpus.json         # 语料库状态
├── findings.json       # 所有发现的 Bug
├── summary.html        # 汇总 HTML 报告
├── summary.json        # 汇总 JSON
└── findings/
    └── finding-001/
        ├── original_input.txt
        ├── minimized_input.txt
        ├── reproduce_command.txt
        ├── first_stdout.txt / first_stderr.txt
        ├── confirmed_stdout.txt / confirmed_stderr.txt
        ├── metadata.json
        ├── minimization.json
        └── report.html
```

## 重放功能

```powershell
cd code
python -c "
from pathlib import Path
import sys; sys.path.insert(0, '.')
from app.replay import replay_finding
result = replay_finding(Path('data/runs/<run_id>/findings/finding-001'))
print(result['status'], result['message'])
"
```

## 运行单元测试

```powershell
cd code
# 跳过需要交互式桌面的用例
python -m pytest tests -q -m "not desktop" --strict-markers

# 运行包含集成测试的完整测试
python -m pytest tests -q --strict-markers

# 项目完整性检查
python scripts/check_project.py

# 只核对课程材料，不启动桌面程序
python scripts/check_submission.py
```

详见[测试说明](docs/testing.md)。日常自检不运行桌面用例，完整验收请使用上面的全部测试命令。

## 限制与说明

- 控制台模式仅支持 **UTF-8 文本输入**。7-Zip 示例另生成固定的课程文件，包含二进制样本和 PDF。
- 不做覆盖率插桩（使用轻量行为指纹引导）
- 图形模式只检查直接启动的进程窗口，不接管已有实例或子进程窗口；多进程、单实例、管理员权限或自绘界面可能无法识别。飞书、网易云音乐、Watt Toolkit 的兼容性尚未验证。
- 图形用例依赖目标暴露的 UI Automation 模式，可点击、填值、选择、展开/收起、滚动及检查控件文本、输入框值与选中状态。界面检查最多采集 200 个可见控件。业务结果需在用例中明确指定。暂不支持通用 GUI 卡死检测。
- GUI 模式依据异常退出码、stderr 特征和可用的 Windows 应用错误事件分类。普通非零退出本身不会生成 Bug。分析根因仍需核对证据和重放结果。
- 这不是沙箱：目标启动、获准操作、后台联网或关闭进程都可能产生副作用。结束测试时会尽力关闭启动的进程树，但无法保证所有子进程都被清理。
- 仅在 **Windows** 平台上支持完整的崩溃码识别和进程树终止
- 批处理路径和参数中的引号、`%`、`!`、换行和 NUL 不受支持；请勿将目标程序执行视为安全沙箱。
- `program_error`（普通非零退出）不计入 Bug 列表
- 启动目标失败会立即停止并标记为 `failed`，不将失败的启动计作成功执行的测试用例。
- 停止操作会请求终止当前目标进程及其子进程树，并保留已保存的结果。
- 最小化保留相同异常指纹；如果异常消息包含输入值，结果可能无法进一步缩短。

## 合法使用声明

**本平台仅应用于用户有权测试的软件。**

- `demo_target/parser_demo.py` 中的 `OverflowError` 为**课程演示故意设计**，
  不宣称为真实第三方软件漏洞。
- `demo_target/gui_demo.py` 的异常退出为人为模拟，不能作为真实软件漏洞宣称。
- `demo_target/gradebook.py` 是自编的独立教学程序，空列表求平均值时真实抛出除零异常。缺陷为教学验证而保留。
- 禁止将本平台用于未经授权的软件渗透测试。
- 测试结果仅供学术研究和课程学习目的。

## 许可与课程参考

项目源码使用 [MIT 许可证](LICENSE)。课程提供的参考项目为 [android-testing-platform](https://github.com/jinglingsun/android-testing-platform)。本仓库面向 Windows，使用 Python、Tkinter 和 Windows UI Automation。第三方应用由使用者另行准备，随附示例数据仅用于教学和复测。
