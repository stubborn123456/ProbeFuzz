# 04 — 阶段提示词：Campaign、最小化与报告

## 发送给大模型的提示词

```
实现 campaign.py、minimizer.py、storage.py 和 reporter.py。

campaign.py 要求：
- 使用后台线程运行，不能阻塞 Tkinter
- 依次执行"选种子、变异、执行、分类、入库、保存"
- 支持停止标志
- 首次异常后做两次额外确认
- 稳定结果生成 Finding；不稳定结果记录为 flaky

minimizer.py 要求：
- 使用文本 delta debugging
- 只接受可复现同一 kind 和 fingerprint 的候选输入
- 最小化预算默认 30 次

reporter.py 要求：
- 生成 summary.html 和每个 Finding 的 report.html
- HTML 必须转义 stdout/stderr
- 不引入 Web 框架或数据库
```

## 实现结果

### campaign.py
状态机：`idle → preparing → running → confirming → minimizing → finished`

主循环：
1. `corpus.sample(rng)` 选种子
2. `mutation.mutate()` 变异
3. `executor.run_target()` 执行
4. `classifier.classify()` 分类
5. 正常 → `corpus.try_add()`
6. Bug → 额外 2 次确认 → 最小化 → 保存

### minimizer.py
两阶段：
1. 数字 token 缩短（`2147483648 → 214748364`）
2. Delta debugging（二分删除 → 字符级删除）

### storage.py
- `cases.jsonl`：逐行追加，原子写保证不丢失
- `findings.json`：全量写入
- 所有 JSON 写入先写 `.tmp` 再 rename

### reporter.py
- 纯 CSS + HTML，无第三方依赖
- `html.escape()` 转义所有用户数据
