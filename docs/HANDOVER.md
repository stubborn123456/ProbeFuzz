# 中断后怎样接着做

公开版本见 [stubborn123456/ProbeFuzz](https://github.com/stubborn123456/ProbeFuzz)，默认分支为 `main`。直接克隆后可按[课程核对表](SUBMISSION.md)验证。下文中的本机路径和本地标签仅供原开发环境恢复。

本机项目位于 `D:\probe-fuzz`。**第十轮的恢复点为本地 Git 标签 `round-10-verified`**。`round-09c-verified` 保留 Notepad++ 验证。`round-09b-verified` 保留 7-Zip 验证。`round-09a-verified` 保留 SumatraPDF 验证。`round-08-verified` 保留通用性实测和报告中心。`round-07-verified` 保留修复对照，`round-06-verified` 保留编辑器。先核对工作区现状，保留用户新增工作。[交付说明](SUBMISSION.md)列出了录像、开发对话、公开地址和验证方法。

## 新会话从这里开始

在 PowerShell 中执行以下只读检查。标签标的是第十轮结束状态，后续开发可能已经前进。

```powershell
Set-Location -LiteralPath 'D:\probe-fuzz'
git status --short --branch
git log -3 --oneline --decorate
git diff --stat
git diff --cached --stat
git show --no-patch --oneline round-10-verified
```

1. 阅读[项目进度](PROGRESS.md)、[变更记录](CHANGELOG.md)、[测试结果](TEST_RESULTS.md)。若工作区有变化，先对照实际代码和记录确定哪些步骤已经完成。不要用重置或清理覆盖未提交工作。
2. 启用本机 `pytorch` 环境中的解释器。自检只运行非桌面测试，验收时再按[测试说明](testing.md)运行带窗口的用例。

```powershell
$env:PYTHONIOENCODING = 'utf-8'
$python = 'D:\anaconda3\envs\pytorch\python.exe'
Set-Location -LiteralPath 'D:\probe-fuzz\code'
& $python scripts/check_project.py
```

3. 若从 Git 新检出，先双击 [StudentManager/build.cmd](../StudentManager/build.cmd) 构建程序。双击 [ProbeFuzz.cmd](../code/ProbeFuzz.cmd)，从首页选择“学生管理”，检查 `--demo` 后运行 30 步用例。另可在“载入示例”菜单选择其余五条。演示模式无需读取日常名册。用“异常流程”重新验证 Gradebook 的 `ZeroDivisionError` 和重放。详见[实测结果](TEST_RESULTS.md)。
4. [界面控制器](../code/app/ui.py)管理配置、任务与消息队列，[界面布局](../code/app/ui_layout.py)及[主题](../code/app/ui_theme.py)负责呈现。[图形执行器](../code/app/gui_campaign.py)调用[下拉框操作](../code/app/gui_combo.py)。若选择超时，按[排查方法](testing.md#gradebook-筛选项超时)核对两个事件。
5. 点击“载入示例 → 编辑器示例”或按照[编辑器指南](editor.md)新建用例。编辑器由[数据层](../code/app/scenario_editor.py)、[界面控制器](../code/app/ui_editor.py)和[布局](../code/app/ui_editor_layout.py)组成，复用 [gui_scenarios.py](../code/app/gui_scenarios.py) 校验步骤。保留个人用例目录 `code/data/scenarios/` 和历史运行目录。
6. 双击 [ProbeFuzz.cmd](../code/ProbeFuzz.cmd)，从 **修复对照** 选择 **最近报告** 或 **开始对照**。[对照控制器](../code/app/gradebook_comparison.py)、[页面](../code/app/ui_comparison.py)和[报告](../code/app/compare_report.py)保留实测结果。第七轮最后一组在 `code/data/comparisons/compare-20261220-131712-066545/index.html`。从纯 Git 新检出时需要重新运行。详见[实验指南](comparison.md)。课程实录和对话归档见下文第 11 项。
7. 在平台中打开 **报告中心**。本机保留第八轮八条正式记录和[公开简报](reports/desktop-brief.html)。[操作指南](reports.md)给出两款应用的复现步骤。结果由[事件整理模块](../code/app/gui_results.py)生成，[明细页](../code/app/gui_html.py)和[报告中心](../code/app/ui_reports.py)展示。[历史与核对模块](../code/app/report_library.py)在[简报导出](../code/app/report_brief.py)前核对证据。遇到旧记录缺少摘要时保留其目录。`code/data/exports/` 仅用于本机导出。
8. 打开[第三方应用实测报告](reports/sumatra-study.html)。从 **载入示例 → SumatraPDF · 双页阅读与缩放** 选择 `D:\probe-fuzz-lab\SumatraPDF-3.6.1-x64`。本地解压目录独立于仓库，换机器请参照[复跑指南](sumatra.md)。CLI 的 `--require-secondary` 要求副屏存在。若目录不存在，不必修改原有 Gradebook 或 StudentManager 示例。独立的测试设置和文档副本位于 `code/data/reader/`。

9. 打开 [7-Zip 实测报告](reports/7zip-study.html)。点击 **载入示例 → 7-Zip · 压缩、浏览与还原**，选择 `D:\probe-fuzz-lab\7-Zip-26.06-x64`。综合结果在 `code/data/archives/`，最近一次正式验证为 `archive-20261221-012501-ba06094c/index.html`。选中断言的逐步事件在 `code/data/runs/run-20261221-012502-327520/`。先读[操作指南](7zip.md)，注意界面与仅文件模式的区别。独立程序目录不在仓库或项目备份内。

10. 先看 [Notepad++ 实测报告](reports/notepad-study.html)。选择 **载入示例 → Notepad++ · 编辑、转码与重开**，本机独立解压目录为 `D:\probe-fuzz-lab\NotepadPlusPlus-8.9.9.1-x64`。中英文正式结果在 `code/data/notepad/` 的 `notepad-20261221-021453-9ed4a6d1` 与 `notepad-20261221-021539-53dc32cb`。每份 `index.html` 关联两条正式图形用例。副屏命令与样本见[复跑指南](notepad.md)。

11. 第十轮实录、离线播放器和简报在 [video](../video/README.md)，交互记录和附件见 [prompt](../prompt/README.md)。根目录运行 `python code/scripts/check_submission.py`。本次录制数据独立存放在第十轮备份目录的 `verification/capture/master01`，没有混入历史报告中心。

## 发布与本地副本

- 第十一轮的发布副本位于 `D:\probe-fuzz-release\round-11\ProbeFuzz`，跟踪远程 `main` 分支。开发仓库与公开仓库的提交历史相互独立。后续发布仍应核对公开副本。开发日志与私有备份保留在本机。

- `D:\probe-fuzz-release\round-10\ProbeFuzz` 是第十轮末冻结的干净副本，使用单独的本地 Git 历史。相邻 ZIP 可解压复查。后续修改请回到开发项目，重新核对后再更新发布副本。
- `D:\probe-fuzz-backups\round10-20261221-1057` 仅供本机恢复。`before.zip` 对应第九轮 C 结束时的工作区，`handover.zip` 对应本轮交接，`handover.bundle` 保存开发历史。`private` 和 `verification` 存放私有核对底稿、测试记录和录制素材。这些目录不属于提交材料。
- 公开检出后先执行 `python -B code/scripts/check_submission.py --release`，再开始构建或测试。详见[验证记录](TEST_RESULTS.md)。

## 需要恢复时

正常开发直接使用原项目。第九轮 C 备份位于项目外的 `D:\probe-fuzz-backups\round09C-20261221-0948\`。第九轮 B 备份在 `D:\probe-fuzz-backups\round09B-20261221-0003\`。第九轮 A 备份在 `D:\probe-fuzz-backups\round09A-20261220-2329\`。第八轮备份位于 `D:\probe-fuzz-backups\round08-20261220-2136\`。第七轮独立对照包在同一父目录的 `round07-20261220-2057`。第三至六轮备份分别保留在同一父目录下的 `round03-20261220-1613`、`round04-20261220-1635`、`round05-20261220-1715` 和 `round06-20261220-2010`。这些备份和项目在同一个磁盘，不能防止整盘故障。项目还原包可能含私有运行记录、本地 Git 配置及个人路径，请勿推送到公开仓库。

| 材料 | 用途 |
| --- | --- |
| 第九轮 C 的 `before.zip` | 第九轮 C 开始时的工作区，包含第九轮 B 结束时的 Git 状态和历史运行记录 |
| 第九轮 C 的 `handover.zip` | 项目恢复包，含第九轮 C 程序、文档、Git 历史和本地运行资料 |
| `NotepadPlusPlus-09C.html` | 单文件课堂版。四张实测窗口图、41 步读数与四条编号简报可离线查看。截图中显示课程程序与文档路径 |
| `NotepadPlusPlus-reports.zip` | 第九轮 C 的本机证据。解压后打开 `NotepadPlusPlus-reports/index.html`，查看中英文正式记录、中文路径、错误预期、主动停止、缩放误判与复测、回归和窗口位置记录 |
| `npp.8.9.9.1.portable.x64.zip` | Notepad++ 官方便携包，未放入项目或证据包。版本、签名与校验记录见 `verification/distribution.json` |
| 第九轮 B 的 `7-Zip-reports.zip` | 7-Zip 证据包。解压后打开 `7-Zip-reports/index.html`，查看两次正式运行、中文路径首次超时与复测、仅文件验证和单字节对照。包括实际路径和进程号，仅限本机复核 |
| 第九轮 B 的 `7z2606-x64-0.exe` | 本机保存的官方下载文件。未运行安装程序。校验值及版本见 `verification/distribution.json`。不随仓库和证据包分发 |
| 第九轮 A 的 `SumatraPDF-reports.zip` | 阅读器的历史记录和 `SumatraPDF-reports/index.html` 保留在第九轮 A 备份目录 |
| 第九轮 A 的 `SumatraPDF-3.6.1-64.zip` | 单独下载的官方便携版原始压缩包，未放入项目或证据包。版本、签名与可执行文件校验记录见 `verification/distribution.json` |
| 第八轮的 `Desktop-reports.zip` 与 `StudentManager-portable.zip` | 两个历史包仍保存在第八轮备份目录 |
| `handover.bundle` | 首选纯 Git 备份，支持另行克隆，含本地标签和版本历史，Git 忽略的本机运行资料仅随 ZIP 保存 |
| `*.sha256`、`*.manifest.json` | 对应文件的整体校验值、各 ZIP 的逐文件校验值。工作区完整备份另附当时的 HEAD |
| 第九轮 C 的 `verification\` | 双击 `index.html` 浏览第九轮 C 测试报告。包含测试日志、界面原图、副屏窗口记录和还原验证记录 |

如需查看备份，用以下命令在新目录还原，保留原目录不动。使用前核对备份来源和校验值。

```powershell
$backup = 'D:\probe-fuzz-backups\round10-20261221-1057'
$archive = Join-Path $backup 'handover.zip'
$expected = ((Get-Content -LiteralPath (Join-Path $backup 'handover.sha256') -Raw).Trim() -split '\s+')[0]
if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $expected) { throw '备份校验失败' }
$dest = Join-Path $backup ('restore-' + [guid]::NewGuid().ToString('N'))
Expand-Archive -LiteralPath $archive -DestinationPath $dest -ErrorAction Stop
$copy = Join-Path $dest 'probe-fuzz'
git -C $copy fsck --full
if ($LASTEXITCODE -ne 0) { throw '恢复后的 Git 检查失败' }
git -C $copy status --short --branch
```

恢复到不同目录时，旧报告仍可能引用原绝对路径。需要重新测试时，在新目录中重新选择自带样例和用例。备份不包含 Anaconda 解释器，换机器须按 [README](../README.md) 配置环境。

## 每轮收尾

- 记录完成项、尚未完成的原因、验证命令和结果。实录、真实对话与阶段摘要分别标明。
- 保存新运行证据，检查本地日志及个人信息未被纳入 Git。核对暂存清单后创建本地提交，记录对应版本。使用新备份目录，保留旧恢复点。
- 更新接续入口与下一轮验收条件。未获发布授权前保留在本地。
