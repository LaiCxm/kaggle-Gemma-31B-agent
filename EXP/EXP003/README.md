# EXP003 - Strict Task Triage

EXP003 在 EXP002 的只读代码分析 AgentTool 基础上加入严格的任务筛选。

- 基础模型：`gemma-4-31b-it-qat-w4a16-ct`
- 版本状态：v2 已评分 0.17，同包复提为 0.15；v3 十二分钟提交 `57547261` 和十分钟重试 `57579639` 均超时无分；V4 提交 `57694586` 已完成评分，公榜 0.10，低于 v2。详见 `v4/README.md`
- V4 根 Agent：第一个工具动作调用一次 `code_analyzer_agent`，传递完整题目及提示；收到精确 `跳过` 回复就立即 `submit_patch` 退出，收到分析报告才读取必要片段并修复，不再重复难易筛选或仓库定位
- V4 子 Agent：先仅根据任务文本做无工具快筛，失败只回 `跳过`；通过后才查代码。分析仍须满足单个现有实现文件、一至两个相关函数、唯一根因、具体改动和现成验证的严格标准；否则尽早仅回 `跳过`
- Skills：无
- LoRA：无
- 当前 V4 本地候选每任务预算：主子代理共用 10 分钟（`max_time_minutes: 10`）；单次命令超时 `timeout_seconds: 600`；已评分 v2 也为每题 10 分钟
- 工具调用上限：40；turn 上限：100

V4 独立位于 `v4/`；上层 `submission/` 与 `kernel/` 保留 v3 十分钟版。两份 V4 提示词为英文，用户指定的返回标记保留为中文 `跳过`。本地 ZIP 与 32 项静态/打包检查记录见 `v4/outputs/`，未运行模型或官方编译器；模型遵从性与节时效果待验证。方案 V4 不等于已提交的 Kaggle Kernel v4（后者对应 v3 十分钟重试）。

这次实验依赖严格筛选减少实际处理的任务数，使总评测时间有机会保持在官方 12 小时限制内。评测任务仍按官方 harness 的顺序运行；当前配置没有额外的全局剩余时间调度器。V4 得分 0.10，而主代理先粗筛的 v2 得分 0.17；目前更支持主代理先粗筛，但同一归档曾出现不同分数，不能把一次对照当成严格因果证明。

EXP003 于 2026-10-09 完成本地配置准备，当天按用户要求未提交。2026-10-10 已推送并运行完成 Kernel v1，实际 Kernel slug 为：

```text
laicxm/gemma-4-31b-strict-task-triage-agent
```

## 本地检查

Kernel `kernel/code_analyzer_submission.py` 会在 Kaggle CPU Kernel 中生成根目录含 `agent.yaml` 的 `submission.zip`，不在本地运行 31B 模型。提交前应先推送 Kernel、等待 Kernel 完成并核对生成的 zip，再提交对应 Kernel 版本。

```powershell
python -m py_compile EXP\EXP003\kernel\code_analyzer_submission.py
kaggle kernels push -p EXP\EXP003\kernel
```

## 2026-10-10 提交记录

- Kernel v1：`COMPLETE`，已下载输出至 `outputs/v1/`。
- 远端 `submission.zip`：3092 字节、7 个文件，CRC、归档路径和逐文件内容一致性检查通过；预算为 600 秒 / 10 分钟。
- SHA256：`ea62e0fa5feea3127c846b2074cdd9c509859028bd3a839944f50a7dc06c1ce5`。
- 竞赛提交：被 Kaggle HTTP 400 拒绝，未产生新的提交编号。服务端原文：`Submission not allowed:  Your team already has 1 pending submissions; please wait for one to finish scoring.`
- 当时占用提交位置的是 EXP002 修复版 `56985311`，2026-10-10 API 核对为 `PENDING`；此阻塞于 2026-10-12 核对时已解除。

Kaggle CLI 2.2.4 使用位置参数指定比赛，Kernel v1 的提交命令为（2026-10-12 已提交，不应重复执行）：

```powershell
kaggle competitions submit gemma-4-developer-agent `
  -k laicxm/gemma-4-31b-strict-task-triage-agent `
  -f submission.zip -v 1 `
  -m "EXP003 strict task triage with 10-minute task budget"
```

提交前先查询竞赛提交列表，确认队伍没有仍在评分的提交；这里的 `submission.zip` 指 Kernel v1 输出文件。

## 2026-10-12 正式提交与结果核对

- EXP002 修复版 `56985311` 已为 `COMPLETE`、公榜 0.13；其每任务预算仍是 5 分钟，没有本实验的 EASY/HARD 筛选。
- 沿用此前授权，在 pending 阻塞解除后提交现有 Kernel v1。提交编号：`57092154`；提交时间：2026-10-12 10:09（Asia/Shanghai）；API 状态：`PENDING`；EXP003 尚无公榜得分。
- 提交前复核下载的 3092 字节 zip，CRC、SHA256 和全部 7 个文件的内容一致性通过；严格筛选及 600 秒 / 10 分钟预算已确认。
- API 提交响应和完整提交列表保存在 `outputs/submission-response-2026-10-12.json` 和 `outputs/submissions-2026-10-12.json`。
- EXP003 同时更改了筛选与预算，因此正式得分比较反映组合方案效果；API 未给出 agent 评测耗时或逐题结果，不能仅凭评分完成断言全量任务完成或没有触及 12 小时上限。

## 2026-10-21：v1 超时与 v2 收紧筛选

- 实时 API 确认 v1 提交 `57092154` 的 `status` 为 `COMPLETE`，但 `publicScore` 为空，错误为 `Your submission notebook exceeded the allowed runtime. Review the competition's Code Requirements page for the time limits. Note that the hidden dataset can be larger/smaller/different than the public dataset.`；这是无分数的失败，不能仅凭 `COMPLETE` 判断成功。
- 用户要求保留十分钟预算并进一步收紧筛选。v2 在原有 7 个提交文件中只修改 `prompts/system.md`，同步更新 Kernel 打包脚本内嵌的同一文本；分析 agent、模型、采样和所有预算参数不变。
- v2 提前拒绝跨文件修改、新公共 API、模块、广泛重构、依赖修改、并发或性能调查。其余任务只有在单文件局部修复、唯一明确根因、具体改法和现成验证全部成立时才接受；不确定就跳过，避免为通过筛选继续扩展调查。
- 本地已实际运行打包脚本的隔离副本，按 Kaggle/Linux 换行行为生成 zip；27 项配置、include、CRC、逐文件内容、路径和与 v1 的差异检查通过。结果见 `outputs/v2/preflight-2026-10-21.json`。本地未安装官方编译器，未运行模型验证筛选效果；远端 CPU 打包完成后还需核对真实归档。
- [本周抓取](../../docs/Idea_Research/weekly-2026-10-21.md)已完成。更严格提示词会减少潜在覆盖面，但不能保证整次低于 12 小时，因为跳过任务的筛选和环境准备也耗时。

### v2 正式提交

- Kernel v2 已推送并完成 CPU 打包；远端归档位于 `outputs/v2/submission.zip`，3722 字节、7 个文件。
- SHA256：`5872220caee51d7c4de969f83453b9173221c247858f3e7f2516e6809350087c`。CRC、逐文件内容、远端日志 hash 和与 v1 的差异检查通过，只有主提示词发生变化。
- 已通过 Kaggle API 从该 Kernel v2 输出提交评分；提交编号 `57472660`，2026-10-21 16:00（Asia/Shanghai）。初始为 `PENDING`；之后为 `COMPLETE`，但返回未处理异常且没有公榜分数。
- 验证记录：`outputs/v2/preflight-2026-10-21.json`、`remote-package-audit-2026-10-21.json`；提交响应与列表：`submission-response-2026-10-21.json`、`submissions-after-2026-10-21.json`，均在同一 v2 输出目录。
- 未在本地运行模型或官方编译器；打包检查只证明归档内容一致，不能证明运行时正确或满足 12 小时总预算。此次没有可用评分，筛选效果仍未知。

### v2 失败诊断（2026-10-21）

- `57472660` 的提交列表和详情 API 均返回 `COMPLETE`，但错误为 `Your notebook hit an unhandled error while rerunning your code. Note that the hidden dataset can be larger/smaller/different than the public dataset`；公榜分数缺失。这不能记作 0 分或成功评分。
- v1 的错误明确为 `exceeded the allowed runtime`；v2 没有返回该错误，因此不能沿用 v1 的超时归因。
- 重新检查真实远端 ZIP：CRC、7 个文件逐字节一致性、SHA256 和与 v1 的差异全部通过；只有 `prompts/system.md` 改动。该检查没有运行官方编译器或模型，不能排除编译、推理或评测运行时错误。
- 提交 episode 接口返回空对象；成功的 EXP002 和失败的 EXP003 v1 对照查询也返回空对象，因此不能将它解释为“一个任务都没开始”。提交详情没有提供隐藏评分 session id、完成时间或堆栈。
- 公开 Kernel 日志只记录 CPU 打包，不是隐藏评测日志；其中的第三方包 SyntaxWarning 不足以解释本次评分失败。
- 通过 CLI 实时读取 Discussion 744807：2026-10-01 Ryan Holbrook 官方回复曾确认 GPU outage，同帖选手报告了相同 unhandled error。但该历史故障不能直接解释 2026-10-21 的这次提交。
- 证据：`outputs/v2/failure-diagnosis-2026-10-21.json`、`submission-detail-2026-10-21-180810.json`、`submission-episodes-2026-10-21-180810.json`、`package-recheck-diagnosis-2026-10-21.json` 和 `discussion-744807-2026-10-21.json`。
- 2026-10-21 的诊断轮未修改 agent 提交内容、启动 GPU 任务或新增竞赛提交。下一步定位需要隐藏评测堆栈，或用官方 harness 在公开任务上复现；仅凭通用错误文案不应继续收紧筛选。

### v2 重试提交（2026-10-22）

- 用户授权后，使用同一个 `outputs/v2/submission.zip` 和 Kernel v2 原样重提，没有修改 Agent 配置。
- 新提交编号：`57504935`；提交时间：2026-10-22 09:41（Asia/Shanghai）；初始状态为 `PENDING`，2026-10-23 API 核对为 `COMPLETE`、公榜 0.17、无错误。
- Kaggle API 返回的额度为 `numToday: 1`、`numTotal: 6`；本次重试已消耗当天唯一提交额度。由于包内容与 `57472660` 相同，若这次正常出分，可支持“上次是临时评分异常”的判断；若再次失败，仍需获得后台堆栈后再改配置。
- 证据文件：`outputs/v2/submission-retry-response-2026-10-22.json`、`submissions-retry-after-2026-10-22.json`、`submission-retry-detail-2026-10-22.json`、`submission-retry-limits-2026-10-22.json`。

### v2 重试成功与耗时查询（2026-10-23）

- 实时 API 确认提交 `57504935` 已正常出分 0.17，是当前最佳结果。下载的提交包仍为 3722 字节、7 个文件，CRC 通过，SHA256 与原 v2 相同。相同归档能够正常评分，但上次未处理异常的具体原因仍未确定。
- 提交详情只有提交时间，没有隐藏评测的开始、完成时间或运行时长；episode 接口返回 `{}`；提交下载仅返回 Agent 配置包，没有额外评测日志。
- CPU 打包日志最后事件为 `7.16625424` 秒，只包含生成 ZIP 和 Notebook 转换。它不是模型推理或隐藏任务评测耗时，不能用来估计距离 12 小时上限的余量；提交到观察到出分的间隔也不能代替实际运行时间。
- 证据：`outputs/v2/scoring-result-runtime-check-2026-10-23.json`。本轮仅查询与回填记录，没有更改 Agent 配置或新增提交。

### v2 相同归档复提（2026-10-27 核对）

- Kaggle API 提交列表显示 `57634655` 于 2026-10-25 23:25（Asia/Shanghai）完成，公榜 0.15，无错误。
- 已从 Kaggle 下载原始提交 ZIP 至 `outputs/submission-57634655/submission.zip`。文件为 3722 字节，CRC 通过，SHA256 `5872220caee51d7c4de969f83453b9173221c247858f3e7f2516e6809350087c`，与 v2 的 0.17 提交 `57504935` 完全相同；与 v3 两个超时包均不同。
- 所以这次使用的是 v2：主代理先粗筛明显难题，对其余题目再定位并调用分析子代理，之后主代理复核和最终筛选。v3 则是子代理先分析每一道题，主代理根据报告筛选。
- 同一 ZIP 两次评分为 0.17 和 0.15。提交 API 没有逐题记录，不能据此断定分差来自具体任务或某个运行时变化。
- API 与哈希核对证据：`outputs/submission-57634655/submission-recheck-2026-10-27.json`。

### v3 本地分工修正（2026-10-23，初始准备）

- 用户指出主 Agent 预先定位和再次调查重复了分析子 Agent 的职责。v3 改为：完整题目交给子 Agent 调查 → 主 Agent 从报告决定 EASY/HARD → HARD 直接提交空补丁退出；EASY 只读报告引用的必要片段，然后修改、测试、检查 diff 并提交。若这些片段与报告矛盾或暴露缺失证据，继续沿用 HARD 退出规则。
- 子 Agent 不再依赖主 Agent 预先提供路径；它负责查目录、文本、相关源码和测试，报告证据、具体修复、影响范围、现成验证方式及不确定性，由主 Agent 决定难易。
- 原子 Agent 只有文件读取和依赖符号的图工具，没有通用目录或文本搜索工具。v3 为其加入现有官方 `run_command`，提示词限定只用于只读定位；禁止执行仓库代码、测试、安装依赖、写文件或改变 Git 状态。`run_command` 本身具有执行能力，以上是提示词约束，并非技术上的只读权限隔离。
- 相比已评分 v2，提交内容仅变更 `prompts/system.md`、`prompts/code_analyzer.md` 和 `code_analyzer.yaml`，并同步到 Kernel 内嵌内容。模型、采样、每题 10 分钟 / 40 次调用 / 100 turns、无 skills / LoRA 均保留；严格筛选条件只移至报告后的单次决策。
- 已实际执行隔离路径下的打包脚本，并检查文件同步、ZIP 内容与 CRC、include 路径和非法路径拒绝等；检查记录见 `outputs/v3/preflight-2026-10-23.json`。未运行官方编译器或模型，未推送 Kaggle；不能据此认定模型遵循分工、节省耗时或提升得分。每题都调用子 Agent 也可能增加难题的筛选开销，整次 12 小时风险仍待评测。

### v3 十二分钟预算提交准备（2026-10-23）

- 用户授权直接提交评分，并将每题主、子 Agent 合计预算从 10 分钟提高到 12 分钟。单次命令仍为 600 秒，40 次工具调用和 100 turns 不变；主提示词中的预算描述同步为十二分钟。
- 本次会同时评估 v3 的职责调整与预算增加，得分差异不能单独归因于其中一项。每题时间增加不保证整场低于 12 小时。
- 最近资料抓取为 2026-10-21，未超过 7 天；提交前核对旧提交均已处理结束。本地模型评测未运行，继续使用私有 CPU Kernel 打包后提交官方评分。

### v3 正式提交（2026-10-23）

- 十二分钟配置通过 15 项本地检查，包括配置与内嵌文本同步、预算值、include 安全路径、非法/缺失路径拒绝及隔离打包。证据：`outputs/v3/preflight-12m-2026-10-23.json`。最初十分钟配置的检查记录保留，不能代替本次检查。
- 已推送并完成同一 Kernel 的 v3 CPU 打包；真实远端归档为 `outputs/v3/submission.zip`，4210 字节、7 个文件。CRC、全部文件逐字节对照、安全路径和日志 hash 核对通过。SHA256：`3d5ca871c406d9b01301b0a13f1d97a1c7014c0995aa81d603329f68d5506687`；证据：`outputs/v3/remote-package-audit-2026-10-23.json`。
- 已从 Kernel v3 输出提交官方评分，提交编号 `57547261`，`scriptVersionId=361316972`；提交时间为 API 原始 UTC `2026-10-23T03:17:59.390Z`，即北京时间 2026-10-23 11:17:59。提交详情及列表均确认 `PENDING`，暂未返回分数或错误。
- 提交后的额度为 `numToday: 1`、`numTotal: 7`；本次已使用当天提交额度。未在本地运行模型或官方编译器，CPU 打包完成不代表隐藏评分已通过。
- API 响应及快照位于 `outputs/v3/submission-response-2026-10-23.json`、`submission-detail-2026-10-23.json`、`submissions-after-2026-10-23.json`、`submission-limits-after-2026-10-23.json`。

### v3 十二分钟提交超时与十分钟重试（2026-10-24）

- Kaggle API 确认 `57547261` 状态为 `COMPLETE`，错误为 `Your submission notebook exceeded the allowed runtime...`，无公榜分数。证据：`outputs/v3/submission-detail-2026-10-24.json`。
- 按用户要求恢复每题 10 分钟，保留 analyzer-first 分工。`eval_config.yaml` 与打包脚本内嵌配置、主提示词预算文字已同步为 10；单命令仍 600 秒，40 次工具调用和 100 turns 不变。
- 十分钟配置通过 12 项本地检查，包括预算值、提示词同步、include 路径、非法路径和隔离打包。证据：`outputs/v3-retry10m/preflight-2026-10-24.json`。
- Kernel v4 的 CPU 打包已完成；远端包 4205 字节、7 个文件，CRC、逐文件内容、安全路径和日志 hash 检查通过。远端 SHA256：`01b3c2e879a9c91784af1c3ba5527dbca3d1cb563f0c99d70cb1886db63389a2`；证据：`outputs/v3-retry10m/remote-package-audit-2026-10-24.json`。
- 已提交 Kernel v4 评分，编号 `57579639`，提交时核对状态为 `PENDING`，当时无错误；2026-10-25 已确认超时，见下文。
- API 文件：`outputs/v3-retry10m/submission-response-2026-10-24.json`、`submission-detail-2026-10-24.json`、`submissions-immediately-before-2026-10-24.json`、`submissions-after-2026-10-24.json`，额度快照位于同目录 `submission-limits-*.json`。

### v3 十分钟重试超时（2026-10-25）

- 实时 API 确认 `57579639` 为 `COMPLETE`、无公榜分数，错误为 `Your submission notebook exceeded the allowed runtime. Review the competition's Code Requirements page for the time limits. Note that the hidden dataset can be larger/smaller/different than the public dataset.`。本次为超时失败，打包检查通过不能证明满足隐藏评测总时限。
- 对照确认十二分钟提交 `57547261` 同样超时，v2 重试 `57504935` 仍为 0.17、无错误。当前最佳仍为 v2，没有覆盖其成功归档。
- v3 每题都先调用子代理调查，连最终跳过的题也会产生调查成本；v2 可以先跳过明显难题。没有逐题日志，无法确认此次是否接受更多任务、哪部分耗时增加，或 v2 是否已接近总时限。先前移除主代理前置步骤能够节省总耗时的判断尚未得到验证。
- 结果证据：`outputs/v3-retry10m/submission-detail-2026-10-25.json`；两个对照查询和空 episode 响应也已保存至同目录。空 episode 响应不能解释为未执行任务。
- 本轮只更新结果记录，未修改 Agent 配置、运行模型评测或新增提交。
