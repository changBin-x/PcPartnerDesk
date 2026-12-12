---
name: potato-delusional
description: 妄想放大。用户输入 /potato-delusional，或觉得方案太保守、只改了皮毛、想要数量级提升时使用。把目标放大 10–100 倍，同时配上硬约束和验收标准。
---

# /potato-delusional 目标写大一点，但别写飘

土豆姐原话：your prompts should feel a little delusional。小目标只换来小改动；把目标放大一个数量级，才会逼着换算法、删代码、重想结构。

## 做法

1. 先指出当前请求默认满足的小改动是什么，它会把方案引向哪个局部最优。
2. 选一种放大方式，写出具体的新目标：
   - 指标跃迁：延迟、体积、成本、耗时提升 10–100 倍
   - 激进删减：删掉约一半的代码或步骤，行为保持不变
   - 全面系统化：把历史上踩过的每个坑都变成自动检查或属性测试
   - 穷尽证明：找出隐式不变量，给出证明或反例
3. 每个放大目标必须配两样东西：
   - 硬约束：什么绝对不能破（现有功能、测试零回归、调用方不变）
   - 验收标准：用哪个数字或哪次测试证明做到了
4. 说明诚实地板：如果撞到真实天花板，用什么证据证明真实上限，就停在那里，不许编数字。
5. 把改写后的提示词整段给用户，复制即用。写完停下，问一句要不要执行，不要直接动手。

## 原始提示词

> your prompts should feel a little delusional
>
> - make this 100x faster
> - delete half the codebase without breaking anything
> - turn every bug we've ever fixed into a property test
> - find all implicit invariants, formally prove them or find counterexamples

中文版：

> 把目标放大 100 倍，但加上硬约束：不破坏现有功能、测试零回归。先指出现在默认的小改动是什么，再选一种放大方式（指标跃迁、删掉一半、全面系统化、穷尽证明），给出验收标准和诚实地板。先给改写后的提示词，不要直接动手。
