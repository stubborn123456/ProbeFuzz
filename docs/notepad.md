# Notepad++ 功能测试与兼容性验证

[图文实测](reports/notepad-study.html) · [41 步实际读数](reports/notepad-study.html#steps) · [报告中心导出的编号简报](reports/notepad-brief.html) · [运行编号与回归](TEST_RESULTS.md) · [平台首页](../README.md)

在简体中文和英文界面分别做一次编辑、保存和只读重开。每次由 Notepad++ 自己编辑平台新建的三份副本，平台读取界面、比较文件字节并记录进程退出。两次正式运行都通过，未观察到编辑器崩溃。

## 在副屏复跑

1. 本机程序目录为 `D:\probe-fuzz-lab\NotepadPlusPlus-8.9.9.1-x64`。换机器可从 [Notepad++ 官方发布页](https://github.com/notepad-plus-plus/notepad-plus-plus/releases/tag/v8.9.9.1) 获取同版本的 `npp.8.9.9.1.portable.x64.zip`，完整解压到单独目录。程序本身不随本项目分发。
2. 在 Windows 的扩展桌面中连接副屏。用 [ProbeFuzz.cmd](../code/ProbeFuzz.cmd) 启动，选择 **载入示例 → Notepad++ · 编辑、转码与重开**。选中直接含 `notepad++.exe` 的目录，无需选择自己的文本文件。
3. 保持“简体中文”或选择“English”。此处切换的是测试实例的菜单语言。中文版要保留 `localization\chineseSimplified.xml`。勾选 **演示停顿** 后，每个成功步骤停留约 0.45 秒。
4. 检查底部提示与确认框是否显示“副屏”。点击 **开始验证**，核对程序路径再确认。运行期间不要手动编辑副本、切换标签或移动窗口。若仅有一块屏幕，界面会提示“当前屏幕”，需要强制副屏时请使用下方命令。
5. 完成后点三行文件名，核对格式、正文和摘要。右栏显示四阶段结果。点 **验证报告** 打开本组 HTML，点 **证据目录** 检查实际文件。返回首页在 **报告中心** 搜索 `notepad++`，每组完整测试包含两条正式图形记录。

![完成一次中文验证后的应用界面](images/notepad-passed.png)

### 命令行复跑

在项目根目录打开 PowerShell，执行其中一条。下面两条命令均在缺少副屏时取消启动。操作需要普通的交互式 Windows 桌面。

```powershell
$env:PYTHONIOENCODING = 'utf-8'
$python = 'D:\anaconda3\envs\pytorch\python.exe'
$folder = 'D:\probe-fuzz-lab\NotepadPlusPlus-8.9.9.1-x64'
& $python .\code\scripts\check_notepad.py --require-secondary --demo $folder
& $python .\code\scripts\check_notepad.py --require-secondary --language en $folder
```

脚本在控制台输出每个阶段与本机报告的位置。返回码 `0` 表示全部通过，`1` 表示实验没有通过，`2` 表示参数、程序目录或启动前的环境检查失败。先完成[安装说明](../README.md#安装)。在其他机器上可改用已安装依赖的 Python 解释器。

## 验证设计

| 阶段 | 平台操作 | 通过条件 |
| --- | --- | --- |
| [编辑与保存](../code/scenarios/notepad-edit.json) | 核对三个标签，执行全选、转大写、撤消、恢复、换行与编码转换、保存和标签切换 | 13 次操作、17 条断言。每次保存确认活动文档正确且标题的修改标记已消失，进程正常关闭 |
| 磁盘核对 | 用二进制方式读取三份文件，逐字节比较独立预期，核对原件 | 三份副本与预期完全一致，原件未改写 |
| [只读重开](../code/scenarios/notepad-reopen.json) | 使用独立配置和新进程打开三份副本，切换两次标签 | 2 次操作、9 条断言。每页核对选中项、正文、状态栏，另查编辑区确实处于只读状态，进程正常关闭 |
| 最后复核 | 再次读取三份副本，核对保存后结果和原件 | 三份副本仍等于预期，原件未变化 |

**计数方式**　每次 41 步已包含 26 条断言，其中 6 条核对当前标签、11 条核对正文、9 条核对换行与编码。3 份文件各核对两次，合计 6 次。核对原件、进程、只读标志等前置或收尾检查没有重复计数。报告中心把两次进程启动列成两条记录，将 `invoke` 统一显示为“点击”。本例实际调用的是经过校验的菜单命令，没有移动系统鼠标或发送全局按键。

| 样本 | 原件 | 期望结果 | 本机保存后 SHA-256 前缀 |
| --- | --- | --- | --- |
| 01 课程笔记.txt | UTF-8，CRLF，65 字节 | 英文字母转为大写，中文与勾号保留，LF，63 字节 | `46e6321b5a46` |
| 02 编码验证.txt | UTF-8 BOM，LF，39 字节 | 正文含中文和 😃，UTF-16 LE BOM，CRLF，46 字节 | `0cf8fc6a48a8` |
| 03 复习记录.txt | UTF-16 LE BOM，CRLF，34 字节 | 正文不变，UTF-8 BOM，CRLF，25 字节 | `43e1d7cb5789` |

[样本和预期](../code/app/notepad_files.py)分别定义。比较包含 BOM、全部正文、换行符，以及文件末尾有无额外换行。界面预览统一显示换行以便左右对齐。原始断言和字节检查保留 CRLF 与 LF 的差异。第二份文档重开后状态栏显示长度 38，正好等于正文以无 BOM 的 UTF-8 表示时的字节数。磁盘使用 UTF-16 LE，正文 44 字节加 2 字节 BOM，内容一致。

## 如何读失败报告

- **结果不符**　读到了与预期不一致的值，或发现文件清单、字节内容不符。先看报告里的失败阶段、步号和实际读数，再核对预期。
- **未完成**　例如菜单语言不一致、无法读取控件、副屏工作区变化，或没有取得正常关闭记录。未取得的文件读数显示为“—”。
- **已停止**　用户停止后保留已有记录。停止时若有未保存改动，平台清理本次启动的进程，生成的副本可能保留上一次保存的内容。
- **目标崩溃**　由通用桌面运行器依据进程异常退出证据判定。只有这类证据会进入对应的问题记录。提交通用崩溃捕获能力的演示可另用 [Gradebook 缺陷与修复对照](comparison.md)。

[错误预期对照截图](images/notepad-control.png)来自单独运行。仅在该次测试内，把只读用例第 7 步的期望改为 `Windows (CR LF) · UTF-8-BOM`。实际读到 `Windows (CR LF) · UTF-16 LE BOM`，平台在该步记录断言失败并保留已完成的 36 步。项目里的正式用例未更改。

## 隔离、资料和适用范围

- 正式记录保存在 `code/data/notepad/<实验编号>/`。`原件`、`课程 文档`、`profile-edit` 和 `profile-reopen` 分别存放原始样本、工作副本和两份独立配置。`index.html` 汇总本组结果，`results.json` 记录启动信息、菜单读数、文件摘要和进程号。完整移动时要同时保留 `code/data/runs/<运行编号>/` 下对应的两份记录。
- 本次使用官方便携包，归档 SHA-256 为 `cbcefa34677e10fe6dd19802f7d6b3b9860cd6de62afeaae7680e09c51b47779`，本机检查主程序签名有效。运行前后独立程序目录中的 221 份文件内容不变。分享时只需图文报告及其相对路径的截图，或单独分享编号简报。完整运行记录含本机路径和窗口标题。
- 参考官方[启动参数](https://github.com/notepad-plus-plus/npp-usermanual/blob/master/content/docs/command-prompt.md)与[配置说明](https://github.com/notepad-plus-plus/npp-usermanual/blob/master/content/docs/config-files.md)。测试使用 `-multiInst`、`-nosession`、`-noPlugin`、`-settingsDir` 和语言参数。第二次加 `-ro`。每次新建配置，不恢复个人会话。配置隔离不能替代操作系统沙箱。
- [驱动](../code/app/notepad_driver.py)用已启动进程的唯一窗口、三个已知文件名和标签顺序定位。它对照[此版本菜单定义](https://github.com/notepad-plus-plus/notepad-plus-plus/blob/v8.9.9.1/PowerEditor/src/menuCmdID.h)核对命令号、当前菜单文字和可用状态，读取 UI Automation 选择状态、编辑区名称与状态栏，并用 [Scintilla 的只读查询](https://www.scintilla.org/ScintillaDoc.html#SCI_GETREADONLY)交叉确认。必须从专用入口运行，单独打开两份 JSON 不会准备样本和配置。
- 只验证了上述 x64 便携版、两种菜单语言、标准单编辑区和三份短文档。其他版本、插件、自定义菜单、双编辑区、大型文档和已有会话未覆盖。首次试验曾遇到自动化选中调用长时间未返回，以及平台对缩放坐标的误判。现用菜单切换后读取标签状态，且两次启动前统一坐标。没有据此认定编辑器缺陷。
