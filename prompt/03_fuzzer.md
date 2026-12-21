# 03 — 阶段提示词：分类器、变异器与语料库

## 发送给大模型的提示词

```
实现 classifier.py、mutation.py 与 corpus.py。

classifier.py 要求：
- 严格按既定 crash、timeout、unhandled_exception、program_error、normal 规则分类
- 对 Windows 退出码使用无符号 32 位十六进制
- 实现指纹规范化和同指纹去重
- 添加分类器单元测试

mutation.py 要求：
- 实现九种指定文本变异算子
- 输入必须是 UTF-8，不能超过 max_input_bytes
- 固定随机种子时输出可重复
- 添加完整单元测试

corpus.py 要求：
- 使用轻量行为指纹决定是否将正常输入加入语料库
- 语料库最多 100 条，按既定规则淘汰
```

## 实现结果

### classifier.py
- 崩溃码集合：`{0xC0000005, 0xC000001D, 0xC0000094, 0xC00000FD, 0xC0000409}`
- stderr 关键词：Traceback、OverflowError、AssertionError 等 9 个模式
- 指纹 = `kind|hex_code|exc_type|first_meaningful_stderr_line`

### mutation.py
9 种算子：
1. insert_char
2. delete_range
3. replace_char
4. duplicate_range
5. repeat_input（重复 2-4 次）
6. integer_boundary（边界值池含 2147483648）
7. append_token
8. unicode_mutation
9. whitespace_mutation

### corpus.py
- 行为指纹格式：`exit=<rc>|stderr=<0/1>|stdout=<bucket>|stderr_len=<bucket>|time=<bucket>`
- 淘汰策略：generation 大的优先淘汰，其次是输入长的
