# 课程实录 · 从选择目录到复现崩溃

[直接下载 MP4](https://raw.githubusercontent.com/stubborn123456/ProbeFuzz/main/video/demo.mp4) · [仓库内视频](demo.mp4) · [离线章节播放器](index.html) · [中文字幕](demo.srt) · [本次测试简报](brief.html) · [实录数据](evidence.json)

[![ProbeFuzz 成绩统计器演示封面](poster.jpg)](demo.mp4)

2026 年 12 月 21 日在 Windows 11 副屏录制。时长 **03:07.92**，1920 × 1080，25 帧/秒，H.264 视频与 AAC 中文合成旁白，约 17.8 MiB。画面中已有字幕。需复制文本时可以使用 UTF-8 格式的 SRT。将整个项目下载并解压后，打开 `video/index.html` 可按章播放，也能点击每句旁白定位。

## 看片指南

| 起点 | 观察重点 | 复现材料 |
| --- | --- | --- |
| 00:00.00 | 筛选后没有成绩，再计算平均分会发生什么 | [教学程序](../demo_target/gradebook.py) |
| 00:05.88 | 输入待测目录，指定 `gradebook.py`，加载 22 步用例 | [实际用例](../code/scenarios/gradebook-comparison.json) |
| 00:23.68 | 添加 48 分，筛选及格成绩，查看退出码、异常栈和独立重放结果 | [缺陷与重放](../docs/comparison.md) |
| 01:06.92 | 同一用例在修复版通过。再加 82 分，切回全部记录，均分为 65.0 | [修复版](../demo_target/gradebook_fixed.py) |
| 01:36.56 | 试跑、采集控件，在弹窗中选择班级，检查总人数、姓名和学号班级 | [编辑器用例](../code/scenarios/editor-student.json) |
| 02:11.96 | Notepad++ 编辑、转码、保存，用独立进程只读重开 | [编辑](../code/scenarios/notepad-edit.json) · [重开](../code/scenarios/notepad-reopen.json) |
| 02:48.40 | 报告中心选中四条正式记录并导出简报 | [导出的 HTML](brief.html) |

## 简报如何对应录像

| 简报编号 | 实际入口 | 步骤 | 通过的断言 / 计划 | 结论 |
| --- | --- | --- | --- | --- |
| 程序 01 | Gradebook 缺陷版 | 10 / 22 | 3 / 8 | 目标崩溃，独立重放复现 |
| 程序 02 | StudentManager 演示模式 | 10 / 10 | 4 / 4 | 新增学生后共有 13 人 |
| 程序 03 | Notepad++ 编辑 | 30 / 30 | 17 / 17 | 三份样本成功保存 |
| 程序 03 | Notepad++ 只读重开 | 11 / 11 | 9 / 9 | 读回结果符合预期 |

**本次发现一个可复现的教学缺陷。** 第 9 步读到 `No grades match`。第 10 步按下 `Calculate average`，[成绩统计器第 116 行](../demo_target/gradebook.py#L116)用零作为分母。第 11 步平台观察到目标已退出，捕获 `ZeroDivisionError: division by zero` 和退出码 1。独立重放得出相同指纹。修复版显示 `No grades to average` 后可以继续操作。两版的 14 步正常流程都通过。

原始简报按程序入口匿名编号，保留导出时的内容。4 次正式运行之外，另有独立重放 1 次、StudentManager 试跑 1 次、修复对照 5 次。共启动 11 个测试进程。Notepad++ 另做 6 次文件字节比对，保存在实录数据中。此次在第三方编辑器上未观察到崩溃，结论仅覆盖这些用例。

## 复跑和制作说明

1. 按[安装说明](../README.md#安装)启动平台。选择项目内 `demo_target` 目录和 `gradebook.py`，点“打开用例”加载表中 22 步用例。开始测试后，在问题列表点“重放选中问题”。返回首页点“修复对照 → 开始对照”。
2. 先运行 [StudentManager 构建脚本](../StudentManager/build.cmd)。从“载入示例 → 编辑器示例”选中第 7 步试跑，再打开第 8 步查看 `ResultCount` 断言。保存并使用后执行完整用例。学生资料为演示数据，关闭后不保留改动。
3. 按 [Notepad++ 指南](../docs/notepad.md)选择 8.9.9.1 x64 便携版目录，选简体中文并勾选演示停顿。程序只操作三份生成的课程文档。若只复现教学缺陷，可直接完成第 1 项。
4. 在“报告中心”筛选正式用例，按运行时间选中本轮四条记录并导出简报。历史记录较多时按 Ctrl 多选，详见[报告说明](../docs/reports.md)。
5. 本片由脚本调用真实界面控件，预先回答文件选择和确认框。界面通过实际的 UI Automation 和专用适配器操作目标。五段分别录制，保留测试自己的运行结果。仅采集所属窗口，分屏排版、局部放大、停顿和变速用于讲解。平台计时包含演示等待，不能用成片时长推算测试性能。
6. 后台按窗口位置进行采样。记录显示五段所有采到的测试窗口均在副屏工作区，未发现切入主屏或占用前台的记录。没有录制全桌面、麦克风或系统声音。

中文语音通过本地 [sherpa-onnx](https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/vits.html) 和 [MeloTTS 中文模型](https://huggingface.co/myshell-ai/MeloTTS-Chinese)合成。用 FFmpeg 编码并回读。录制工具、语音模型和第三方可执行文件不随仓库分发。视频中的第三方界面用于展示操作过程。

[回到首页](../README.md) · [开发对话](../prompt/README.md) · [提交核对表](../docs/SUBMISSION.md)
