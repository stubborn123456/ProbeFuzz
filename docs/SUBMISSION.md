# 课程交付与 GitHub 发布前核对

**本地交付状态**　程序、演示录像和对话公开版已整理。本轮停在发布前，尚无对外仓库地址。

| 课程要求 | 查看位置 | 可验证的内容 |
| --- | --- | --- |
| 说明平台如何使用 | [README](../README.md) | 环境、安装、启动、操作、局限 |
| 输入待测目录，动态运行 | [code](../code/) · [图形入口](../code/main.py) | 目录扫描、明确选择入口、独立进程和控件交互 |
| 捕获错误并输出 Bug | [成绩统计器](../demo_target/gradebook.py) · [实录简报](../video/brief.html) | 第 10 步后未处理除零异常、退出码 1、重放复现 |
| 成功运行平台的录像 | [MP4](../video/demo.mp4) · [分段讲解](../video/README.md) | 3 分 08 秒。含已知缺陷、修复版、学生管理和第三方软件 |
| 开发和调试的模型交互 | [会话索引](../prompt/README.md) · [本地搜索](../prompt/index.html) | 逐条消息、对话分支、中断、3 份附件及导出截点 |
| GitHub 开源 | [许可文件](../LICENSE) | 公开发布后还需核验仓库首页、新检出和视频可访问性 |

## 先用两分钟核对材料

1. 下载并解压完整项目。顶层应直接看到 `README.md`、`code/`、`video/`、`prompt/`、`demo_target/`、`StudentManager/`、`docs/`、`output/` 与 `LICENSE`。保留 `.gitignore` 和 `.gitattributes`。
2. 打开 `video/index.html`。跳到“捕获并重放崩溃”和“缺陷版与修复版对照”。对比最后操作和观察退出两个位置。打开简报，应为三个程序入口、四次正式运行、三次通过、一次目标崩溃。
3. 打开 `prompt/index.html`，搜索“下拉框”或“Notepad++”。点击“查看本轮上下文”，再切换至第十章。GitHub 上可以直接阅读逐章 Markdown。早期转贴对话和本轮导出边界见索引。
4. 在**刚解压、尚未运行或构建的副本**根目录用 Python 3.9 以上执行以下命令。检查只读文件，无需安装额外依赖。

```powershell
python -B code/scripts/check_submission.py --release
```

发布模式会拒绝原始运行目录、构建产物、凭证文件及嵌套压缩包等常见误收内容。开始开发后，可去掉 `--release` 只检查交付材料。文件校验用于发现损坏或遗漏。对话是否覆盖源记录、屏幕是否包含隐私等仍需单独核对。

## 验证可运行性

在有交互式桌面的 Windows 10/11 上按[安装说明](../README.md#安装)安装依赖。日常自检和完整测试分开执行。

```powershell
python -m pip install -r code/requirements.txt
python -B code/scripts/check_project.py
python -m pytest code/tests -q --strict-markers
python code/main.py
```

完整测试会打开演示窗口，并在临时目录构建 StudentManager。首次手工演示从“修复对照 → 开始对照”进入，无需下载第三方程序。演示 StudentManager 前先运行 `StudentManager\build.cmd`。需要复跑 Notepad++ 时另行准备[便携版](notepad.md)。测试启动的程序必须来自可信目录。

## 公开材料边界

- 项目源码按 [MIT](../LICENSE) 分发。第三方应用及其界面、图标、名称归各自权利人。仓库展示课程操作过程，不分发这些应用的二进制文件、录音工具或语音模型。
- [录像](../video/README.md)来自实际测试。文件选择与确认项由脚本处理，后期加入局部放大、变速、合成旁白和字幕。学生资料为虚构样本。画面保留课程目录、测试文件名和部分测试进程编号。
- [对话](../prompt/README.md)只含相关用户和助手可见文本及用户附件。公开版移除自动生成的个人附件路径，保留当时的问题、失败记录与原文中的课程路径。正文与阶段总结分开。历史消息中的示例命令不属于当前安装说明。
- 只提交准备好的源码树。开发机的 `code/data/`、`StudentManager/bin/`、原始会话导出、桌面采集素材、外部程序、本机 Git 配置及恢复包不属于公开材料。

## 发布时再完成

1. 确认使用的 GitHub 账号和仓库名。推荐仓库名 `ProbeFuzz`，简介可写“Windows 桌面应用测试平台，支持可视化用例、异常捕获、独立重放和修复对照”。
2. 从干净的发布副本推送到空仓库。应能直接看到源码与各级目录。若选择网页上传，解压后提交目录中的文件，并检查隐藏文件是否包含在内。录像单文件大小可按 [GitHub 文件大小说明](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github)核对。
3. 从未登录的浏览器访问首页，核对许可证、可读的 Markdown 对话和可下载的 `video/demo.mp4`。离线 HTML 请下载整个项目后使用。
4. 再从远程仓库重新下载到新目录，先运行材料检查，再按上文启动。最终向老师提交可公开访问的仓库地址，记录当时的提交版本和验证日期。
