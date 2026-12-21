# 自带教学样例

## gradebook.py

Windows 原生成绩统计器，提供成绩输入、列表选择、及格筛选和平均分计算。使用临时内存数据，每次启动均从空列表开始。

- [正常用例](../code/scenarios/gradebook.json)检查添加、选择和筛选后的显示结果。
- [教学缺陷用例](../code/scenarios/gradebook-empty-average.json)在筛选结果为空时计算平均分。目标进程实际抛出未处理的除零异常，供平台验证异常记录与重放。

完整操作见[图形用例演示](../README.md#图形用例演示)。

## gradebook_fixed.py

[修复版](gradebook_fixed.py)沿用 [gradebook.py](gradebook.py) 的窗口、数据与事件处理，仅在可见列表为空时显示 `No grades to average` 并提前返回。两个文件需保存在同一目录。每次启动从空名册开始，不读写 StudentManager 的数据。

点 **修复对照 → 开始对照** 可以自动复现、重放，并用同一份[22 步用例](../code/scenarios/gradebook-comparison.json)验证修复后能恢复全部两条成绩、正确算出 65.0。详见[对照实验](../docs/comparison.md)。

## gui_demo.py

用于测试指定退出状态码的处理。获准的演示按钮会主动结束进程，所用状态码为模拟值。

## parser_demo.py

一个**故意引入缺陷**的演示程序，供 ProbeFuzz 课程演示使用。

### 用法

```
echo "parse --limit 10" | python parser_demo.py
```

### 正常输入示例

```
parse --limit 0
parse --limit 1
parse --limit 10
```

### 故意引入的缺陷

当 `limit > 2147483647`（INT32_MAX）时，程序抛出未处理的 `OverflowError`：

```
parse --limit 2147483648  →  OverflowError: limit 2147483648 exceeds INT32_MAX
```

> **⚠️ 声明**：该错误为软件安全课程演示故意设计，不宣称为真实第三方软件漏洞。
