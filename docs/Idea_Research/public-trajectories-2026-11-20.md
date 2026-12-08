# Kaggle 公开 Agent 轨迹核查（2026-11-20）

核查方式：使用已认证 Kaggle API 获取元数据、文件目录和原文件；以本项目 `.kaggle_data/tasks.jsonl` 的 129 个 instance_id 为比对基准。本次没有启动 GPU、训练或评分，也没有执行第三方数据集代码。以下成功数是发布者保存的 verifier 标签，本项目没有重新跑测试。

## 1. 首选：覆盖官方全部 129 题

来源：[Gemma 4 agent self-test: scorable tasks and traces](https://www.kaggle.com/datasets/purnimapathak15/gemma4-agent-selftest-scorable-tasks-and-traces)

- 已完整下载并读取 ZIP：10,121,978 字节。
- 实际核到 611 个轨迹 JSON、12 组结果 CSV；轨迹的独立任务编号为 129 个，与本项目官方集合完全一致。
- `31b_grep_129` 和 `31b_nosearch_129` 两组各有 129 条轨迹，确实是全量运行；其他组是子集实验。
- 模型为 Gemma 4 31B 与 E4B。单步含模型消息、tool_calls、工具名、实际 arguments、observation、token 统计和时间信息。
- 611 次尝试中有 118 次 resolved=True，累计覆盖 37 道独立成功题；其中 116 次成功尝试有非空补丁。成功标签不能解释为 611 条都可用于成功 SFT。
- 13,301 个工具调用都有字典形式的参数；13,296 个调用步骤中有 5 个缺 observation，训练前需要剔除或处理，不能宣称每条轨迹都完整可训。
- 题面被替换为占位符，需要按 instance_id 从官方任务数据还原；正式 tools schema 需要匹配对应 harness 版本。
- 包含 gold/empty patch 的环境对照结果。作者环境里某些题的官方 patch 也失败；该结果反映其本地环境，不代表官方评分机也有相同问题。

## 2. 首选补充：31B/E4B 的多次成功与失败轨迹

来源：[Gemma 4 SWE-agent trajectories and PatchPairs](https://www.kaggle.com/datasets/mouadberqia/gemma4-swe-trajectories-patchpairs)

- 已完整读取 attempts.csv：2,168 次尝试，78 道独立题，78 道全部属于官方 129 题。
- 1,807 次由 31B 生成，361 次由 E4B 生成；保存的结果中有 799 次成功，累计 44 道独立成功题。
- 原始 trajectories.jsonl 提供 patch 和 ATIF trace；已抽查前 20 条，确有工具调用参数与工具结果。大文件下载中途停滞，本轮保留可续传的部分文件，未声称完成全文件审计。
- README 写有 trajectories.jsonl.gz，但 API 当前实际发布的是 trajectories.jsonl（198,033,098 字节），下载应以实际目录为准。
- 作者称在 Kaggle 4×L4、官方 swegemma 0.2.11 下生成；开发时有并发且时间预算放大，耗时不能直接等同顺序评分耗时。
- 问题描述和 hints 用占位符脱敏，可按 instance_id 从官方数据恢复。

## 3. 小模型轨迹：官方 129 题中的 108 题

来源：[SmallAgentTraces](https://www.kaggle.com/datasets/tomirisnurgazy/smallagenttraces)

- 已下载 eval_tasks.txt 并逐个核对：108 个任务编号全部属于官方 129 题。
- datasheet 声明 5,076 次尝试：E4B 3,996、12B 972、E2B 108；634 条成功记录另存为 sft_success.jsonl。
- datasheet 描述了 steps、工具调用/结果、patch、失败类型和成功/失败配对，SFT 为 messages 格式。本轮完成任务清单和说明核查，SFT 大文件未完整下载，634 条的数量未逐行复核。
- 注意脱敏范围不仅包括题面：与 gold/test patch 大段相同的代码也可能变成占位符。必须排除含缺失目标代码的训练样本，不能简单把所有占位符替换成官方答案。
- 本地单卡环境产生的时间不是 Kaggle 4×L4 的时间。

## 4. 覆盖 129 题但有污染风险的混合教师轨迹

来源：[Gemma 4 developer-agent rollouts](https://www.kaggle.com/datasets/damoonshahhosseini/gemma4-developer-agent-rollouts)

- 已完整读取 rollouts.jsonl（79,858,752 字节）：377 条轨迹、139 个独立任务，其中 129 个与官方集合重合，另 10 个是额外题。
- 有原始 nodes/messages、工具定义、调用与返回、模型配置、补丁和 verifier 结果；模型混合 Qwen、DeepSeek、MiMo 等。
- 有 138 次 resolved=1、219 次为 0、20 次没有评分。不能把 138 次当成 138 道成功题。
- 作者明确披露 157 条 Qwen 运行存在读取新版 wheel、复制已修复实现的 reward hacking 风险；85 条使用 swegemma_tools，其他使用 mixed/OpenCode 工具。暂不作为第一批训练数据。

## 5. 有价值但不属于这 129 题的资料

来源：[Budget-faithful teacher trajectories](https://www.kaggle.com/datasets/foysalemonshanto/g4-budget-faithful-trajectories)

- README 明确声明排除了官方 129 题；不能因为用了官方 harness 就认为是官方任务。
- 作者报告 2,992 次教师尝试、794 条 student-usable 轨迹、317 道独立题，教师为 Qwen3.8-Flash-Next。
- exact model inputs 与压缩后上下文值得参考，但它属于外部扩展数据。

## 对当前项目的含义

已有公开的官方任务真实工具轨迹，无需先把 129 题全部重新生成一遍。优先核查第 1、2 份的成功记录，按任务去重，并与我们的已有训练题求交集；随后恢复题面、匹配工具 schema、过滤缺失 observation/代码占位符、检查答案泄漏、验证最终补丁。训练题与验证题必须按 instance_id 分开。发布者的成功标签只是候选依据，不能替代我们自己的复验。

机器可读统计见本地 `.kaggle_tmp/trajectories-2026-11-20/audit.json`。本次未改变 agent 提示词、训练配置或提交内容。
