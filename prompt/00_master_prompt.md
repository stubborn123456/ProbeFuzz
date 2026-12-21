# 00 — 主规格文档（Master Prompt）

## 项目背景

软件安全课程结课大作业：利用大模型实现一个软件测试平台并开源到 GitHub。

## 平台名称

**ProbeFuzz：Windows 控制台程序动态鲁棒性测试平台**

## 完整规格

### 1. 范围与边界

被测对象限定为用户有权测试的 Windows 控制台程序：
- `.exe`
- `.py`，由当前 Python 解释器启动
- `.bat` / `.cmd`

用户输入"待测软件所在目录"，平台扫描后让用户选择其中一个可执行入口。

输入模式支持：
- **stdin**：把测试文本写入标准输入
- **argv**：把测试文本作为一个命令行参数传入

第一版只处理 UTF-8 文本输入，不做二进制文件变异、GUI 自动化、覆盖率插桩或内存调试。

平台将异常分为：
- `crash`：Windows 异常退出码
- `unhandled_exception`：stderr 中出现异常特征
- `timeout`：程序超过限制时间未退出
- `program_error`：普通非零退出，不自动算作 Bug
- `normal`：正常退出

### 2. 核心数据结构

- `TargetSpec`：描述待测目标
- `CampaignConfig`：控制测试参数
- `ExecutionResult`：单次执行结果
- `Finding`：发现的 Bug

### 3. 关键设计决策

- 使用 `subprocess.Popen`，**禁止** `shell=True`
- 超时通过 `taskkill /PID <pid> /T /F` 终止进程树
- 语料库最大 100 条，轻量行为指纹引导
- Delta debugging 文本最小化，budget 默认 30 次
- Tkinter GUI，无需第三方 Web 框架

### 4. 验收标准

- pytest 全绿
- `check_project.py` 成功
- demo_target 能触发并发现 OverflowError
- HTML 报告可正常打开
