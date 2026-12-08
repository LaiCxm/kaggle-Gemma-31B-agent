# OVERVIEW - 比赛概览

> 信息来源：Kaggle 官方比赛 Overview、Data、Rules 页面（2026-09-30）；官方 Discussion 的模型、评分和 thinking 更新（2026-10-12）。
> 未在官方页面确认的内容标为“待确认”，不以旧项目模板推断。

## 基本信息

- 比赛名称：Google - The Gemma 4 Developer Agent Competition
- 比赛 slug：`gemma-4-developer-agent`
- 官方比赛链接：https://www.kaggle.com/competitions/gemma-4-developer-agent
- 主办方：Google DeepMind；规则页列出的 Competition Sponsor 为 Google LLC
- 比赛类型：软件工程智能代理评测（Custom Metric），不是传统分类/回归任务
- 任务目标：对 Gemma 4 进行 post-train，构建能在真实 Python 代码仓库中自主定位问题并提交修复补丁的 agent
- 当前状态：官方页面显示比赛进行中；当前页面显示约 2 个月剩余，具体以 Kaggle 页面为准

## 时间线（官方页面）

- 开始日期：2026-09-23
- 参赛/规则接受截止：2026-11-25 23:59 UTC
- 团队合并截止：2026-11-25 23:59 UTC
- 最终提交截止：2026-12-02 23:59 UTC
- 研究论文（可选）截止：2026-11-12 23:59 UTC（属于另一个 paper track 的可选奖项）
- 评奖或结果公布时间：待确认
- 截至本文件日期的剩余天数：待以 Kaggle 实时页面重新核对

## 任务与评测

- 输入：评测 harness 提供的代码仓库快照、问题描述、可选提示，以及可选的代码图/嵌入工具。
- 输出：`submission.zip`，根目录必须包含 `agent.yaml`；其中声明系统 prompt、自定义工具、skills、子 agent 配置和可选 LoRA adapter。
- 官方评测指标：Issue Scoring，按任务 PASS/FAIL 计分。
- 指标公式：`score = 通过验证测试的任务数 / 被评测任务总数`，以百分比展示。每个任务中，agent 生成的 patch 被应用到任务仓库后运行验证测试；测试通过记 PASS，否则记 FAIL。
- 评测边界：提交 agent 有 12 小时完成所有任务的 patch（包含 sandbox 初始化时间，不包含 patch 验证时间）；可在 `eval_config.yaml` 中设置每任务时间限制，但不是必须项。
- 官方于 Discussion 747519 确认：排队不计入 12 小时；一次评分运行完整隐藏任务集，包括 public 和 private。官方表示“到点后未完成题记 0”的改造可能不会实施，不能依赖超时后保留部分成绩。
- 预算含义：`max_time_minutes` 是整个任务 session 的时间上限，`timeout_seconds` 是单次命令超时，不能互相替代。
- 提交格式：`submission.zip`，`agent.yaml` 必须位于 zip 根目录。`configs/`、`prompts/`、`sub_agents/`、`adapters/`、`skills/` 均为可选目录。
- 提交限制：每天最多 1 次提交；最多选择 2 个最终提交。另有独立的队伍 pending 限制：已有 1 个待评分提交时，须等待其完成后再提交，即使每日次数已重置。
- 团队规则：每队最多 5 人；团队合并截止为 2026-11-25。

## 模型、工具与环境约束

- 允许的基础模型（官方 Discussion 748287，2026-10-11 更新）：`gemma-4-31b-it-qat-w4a16-ct`、`gemma-4-12b-it-qat-w4a16-ct`、`gemma-4-e4b-it-qat-w4a16-ct`、`gemma-4-e2b-it-qat-w4a16-ct`。同一 submission 的根 agent 和所有 sub-agent 必须使用同一种 variant，不能混用不同规模。
- 小模型使用相同评分条件。官方说明 scorer 已加入 12B 的 vLLM 架构 override，但公开 Getting Started/README 当时仍待更新；本地 serving 不能只改模型字符串就假定可运行。
- LoRA：可选；每个 agent 可引用不同的 PEFT LoRA 目录，目录需包含 `adapter_config.json` 和 `adapter_model.safetensors`。
- Thinking（Discussion 747914 官方回复确认）：新版本中 `include_thoughts` 控制跨调用携带的思考内容，`include_thoughts: false` 不再保证关闭思考；明确设 `thinking_budget: 0` 才关闭。解释旧实验时需记录 harness 版本。
- 预定义 harness 工具：`run_command`、`submit_patch`、`get_status`、`read_file`、`edit_file`、`get_code_neighbors`、`search_similar_code`、`get_code_subgraph`。
- 配置规则：使用 Google ADK Agent Config；`!include` 路径相对包含它的文件解析；禁止通过路径遍历或符号链接访问提交根目录外内容。
- Skills：每个 skill 必须是含 YAML frontmatter（`name`）的 `SKILL.md` 目录；脚本在持久 Docker sandbox 内执行并计入时间预算。
- 数据集许可证：官方 Data 页面显示 Apache 2.0。

## 比赛规则摘要

- 外部数据和外部工具原则上允许，但必须对所有参赛者免费或以合理、低成本方式可获得，并遵守许可证和其他规则。
- 不得使用验证集或测试记录的人工标注/人工预测信息。
- 不得在队伍之外私下共享竞赛代码或数据；公开分享代码须在本比赛 Kaggle 论坛或 Notebook 中，并使用不限制商业用途的 OSI 批准许可证。
- 获奖方案需按规则提供可复现的软件代码、训练/推理代码和环境说明；获奖 Submission 和生成它的源代码需按规则授予 OSI 批准许可证（Apache 2.0 winner license 条款）。
- 参赛需要接受官方规则；未登录状态下 Data 页面提示无法查看数据文件，需登录并接受规则。

## 公开信息与参考

- 官方 Overview：https://www.kaggle.com/competitions/gemma-4-developer-agent/overview
- 官方 Data：https://www.kaggle.com/competitions/gemma-4-developer-agent/data
- 官方 Rules：https://www.kaggle.com/competitions/gemma-4-developer-agent/rules
- 官方 Code：https://www.kaggle.com/competitions/gemma-4-developer-agent/code
- 官方 Models：https://www.kaggle.com/competitions/gemma-4-developer-agent/models
- 官方 Discussion：https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion
- 官方 Getting Started Notebook：https://www.kaggle.com/code/ryanholbrook/getting-started-gemma-4-developer-agent
- 相关研究记录：`docs/Idea_Research/weekly-2026-10-02.md`、[2026-10-12 周报](Idea_Research/weekly-2026-10-12.md)。
- 官方排队与评分更新：https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/747519
- 官方小模型更新：https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/748287
- Thinking 参数更新及官方回复：https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/747914

## 本地/云端公开任务评测（Discussion 与官方 Notebook 已确认）

- 官方工作人员在 Discussion 742882 回复并发布 Getting Started Notebook；该 Notebook 不是隐藏排行榜提交，而是在 Kaggle Notebook 中对公开任务运行 harness 的开发流程。
- Notebook 使用比赛数据目录 `/kaggle/input/competitions/gemma-4-developer-agent`、官方 wheelhouse 和模型目录 `/kaggle/input/models/google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct/2`。
- Notebook 自动根据可见 GPU 数量设置 vLLM tensor parallel（4 张卡时为 4，2 张卡时为 2，单卡时为 1），使用 `subprocess` sandbox，默认只取 `tasks[:2]` 演示 Phase 1 Agent 执行和 Phase 2 patch 验证。
- 这确认了可通过 Kaggle Notebook 在提交前运行公开任务；它使用 Notebook 分配的资源，不等于正式评分时的隐藏任务提交。
- Discussion 中参赛者报告公开 wheelhouse/`subprocess` 路径存在缺失测试依赖和已安装发行版遮蔽 `/workspace` 源码的问题；官方回复认为这些问题可能与 subprocess sandbox 有关，私有 Docker sandbox 的依赖集合可能不同。公开本地通过率在这些问题修复前不能直接当作可靠金标准。

## 当前待确认事项

- 登录并接受规则后，需下载/查看 `HARNESS_README.md` 和 `sample_submission/`，确认本地评测命令、完整 YAML schema、sandbox 生命周期及打包细节。
- 需在本地取得公开 `tasks.jsonl`、snapshots、graphs、embeddings 后，建立与官方 PASS/FAIL 一致的 smoke evaluation。
- 需确认官方页面之外是否有额外 hurdle deadline 或对当前模型/工具的更新。

## 维护记录

| 日期 | agent/来源 | 更新内容 |
|---|---|---|
| 2026-09-30 | Kaggle 官方 Overview/Data/Rules | 初始化比赛身份、任务、评测、数据、规则和时间线；标记需登录后确认的 harness 细节 |
| 2026-10-12 | 官方 Discussion 747519/748287/747914、HARNESS_README | 更新合法模型、同 variant 要求、排队与全隐藏集评分、pending 限制、任务与命令预算、thinking 语义；详见本周研究记录 |
