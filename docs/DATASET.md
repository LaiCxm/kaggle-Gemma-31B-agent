# DATASET - 数据说明

> 信息来源：Kaggle 官方 Data 页面与本地 Kaggle API 文件清单，最近核对日期：2026-10-28。当前本地已下载 `tasks.jsonl` 和 `HARNESS_README.md`；129 条任务的仓库快照、图、嵌入和完整 wheelhouse 尚未完整下载。

## 数据规模与目录

- 公共训练/开发任务：本地 `.kaggle_data/tasks.jsonl` 中有 129 条公开 development tasks，涉及 4 个开源仓库，不是 129 个仓库：`fastapi/fastapi` 67 条、`Textualize/rich` 48 条、`psf/requests` 13 条、`encode/httpx` 1 条。
- 隐藏测试集：官方工作人员确认任务来自公开不可用的私有仓库（Discussion 744951），因此与 129 条公开任务不是同一批仓库。官方另称隐藏测试集约 120 条任务，公榜和私榜各约 60 条，并在同一次 12 小时评测中执行（Discussion 744258）。官方未公布隐藏集的精确总数或按仓库分布；社区根据分数步进观察到公榜可能正好是 58 条，但这不是官方精确口径。
- 官方数据页统计：524 个文件，约 22.42 GB。
- 数据目录：Kaggle 内核中的具体挂载路径待从 `HARNESS_README.md`/Kernel 环境确认；提交 harness 工作目录为 `/workspace`。
- 主要目录/文件：`tasks.jsonl`、`snapshots/<instance_id>.tgz`、`graphs/*.json`、`embeddings/*.npz`、`wheels/*.whl`、`docker/`、`sandbox/setup.py`、`sample_submission/`、`HARNESS_README.md`。

## 字段说明（`tasks.jsonl`）

- `instance_id`：任务唯一标识，例如 `fastapi_11194`、`rich_3454`。
- `repo`：GitHub `owner/repo` 格式的源仓库。
- `base_commit`：修复前仓库快照的 40 位 Git SHA。
- `problem_statement`：提供给 agent 的 bug report 或 feature issue 描述。
- `hints_text`：可选 issue 评论/维护者提示，可为空。
- `patch`：公开训练任务的参考 unified diff；隐藏测试集不提供。
- `test_patch`：公开训练任务的验证测试 unified diff；隐藏测试集保密。
- `created_at`：issue 或 pull request 的 ISO-8601 创建时间。

## 快照、图和嵌入

- `snapshots/<instance_id>.tgz`：对应 `base_commit` 的完整 Git 工作树，去除未来提交历史，供 agent 在 `/workspace` 中安全运行 `git status`、`git log`、`git diff`。
- `graphs/*.json`：NetworkX AST call/dependency 多重有向图，含 `directed`、`multigraph`、`nodes`、`edges` 等字段；节点含 fully qualified Python symbol、名称和源码文本，边含 `source`、`target`、`type`、`key`。
- `embeddings/*.npz`：按图节点保存的 256 维 `float32` 语义向量，用于 `search_similar_code`。
- `wheels/`：离线依赖 wheel，挂载为 `/wheels/`；sandbox setup 使用 `pip --no-index --find-links=/wheels` 安装。

## 标签与评测目标

- 没有传统监督学习标签列。
- 任务目标是 agent 生成相对 `base_commit` 的 unified diff patch；无改动时输出 `NO_PATCH`。
- 评测目标是应用 patch 后验证测试是否通过，单任务只有 PASS/FAIL。
- 公开 `patch` 和 `test_patch` 只用于本地开发和验证，不能依赖隐藏测试中的信息。

## 官方 metric 实现要点

对每个任务：

1. 在对应 `base_commit` 快照上运行 agent，收集其 patch 或 `NO_PATCH`。
2. 应用 patch 并运行该任务的验证测试。
3. 测试退出码为 0 记为 PASS，否则记为 FAIL。
4. 总分为 PASS 任务数除以评测任务总数，并按百分比展示。

提交时 scorer 会执行公榜、私榜两个隐藏分区；运行完成后先展示公榜分区得分，私榜分区得分用于最终排名。公榜分数的分母不是全部隐藏任务数，因此不能用公榜分数直接当作全量通过率。

边界情况：

- patch 无法应用、agent 超时、中断、输出 `NO_PATCH` 或验证测试非 0 退出，均不能计 PASS。
- 公开开发集可用 `test_patch` 做 fail-to-pass / pass-to-pass 本地验证；隐藏测试集不提供这些字段。
- 官方未公开额外加权、部分通过或按补丁大小加分规则；若后续页面更新，以官方说明为准。

## 数据风险与验证策略

- `patch`/`test_patch` 是公开任务的答案和测试，适合离线开发，但不能把它们或从测试集人工推断的信息带入隐藏评测。
- 训练任务与隐藏任务的仓库、依赖和问题分布可能不同；不能把公开集通过率直接当作排行榜得分。
- 代码图和 embedding 按仓库快照生成，必须使用与任务 `base_commit` 对应的文件，避免版本错配。
- 依赖安装离线进行；应把网络不可用、wheel 缺失、安装失败、测试超时和空 patch 纳入本地 smoke evaluation。
- 推荐先复现官方公开任务的两阶段验证：未应用参考 patch 时 `test_patch` 应失败，应用参考 patch 后测试应通过；随后再评估 agent 生成 patch 的 PASS/FAIL。
- 在实现任何评测函数前，必须写测试覆盖全 PASS、全 FAIL、混合任务、零任务/空结果、patch 应用失败和测试非零退出等边界。
