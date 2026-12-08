# 公开 Notebook 方案核查：约 0.22 分方案与原始 V2 对照

最近抓取日期：2026-11-23（Asia/Shanghai）。

## 1. 核查范围与证据边界

- 通过已认证 Kaggle API 查询分数排序、高票和 0.22 相关 Notebook；筛除不相关结果和没有 ref 的私有占位项。
- 实际保存 13 份 Notebook 源码，其中 12 份为 Agent/研究 Notebook，1 份是 Ayush 的配套 LoRA 训练源码。
- 从 9 个 Notebook 下载了 11 个输出 ZIP，逐包检查 CRC、成员及配置；原始方案、复刻、历史 best、当前候选分别记录。
- Bliv 当前未返回输出文件，使用 AST 读取其字面量 FILES，没有执行 Notebook；四个文件与 Victor 输出 ZIP 的有效载荷逐字节一致。
- Ayush 的 ZIP 约 42.5 MB。完整下载中断后，通过 HTTP Range 读取 ZIP 中央目录和全部文本配置；确认存在适配器权重条目，但没有完整下载张量、验证整个 ZIP CRC 或加载模型。
- 本轮只做下载、静态分析与归档，没有运行第三方代码、训练、启动 GPU 或提交评分。
- 本轮 List/GetKernel API 没有返回可将任意作者当前源码与官方提交成绩绑定的分数字段。下文 0.22 按作者说明、历史 manifest 或标题标注处理；未重新跑分，也没有确认所有当前候选都曾得到 0.22。
- 只有本项目 V2 的 0.17/0.15 有既有提交记录及相同归档 hash 支持。当前评分规则修订后的实时成绩未在本轮查询。

原始抓取目录：`D:/kaggle/Gemma/.kaggle_tmp/notebook-strategies-2026-11-23/`。机器可读配置比较：`profiles.json`；Notebook 原文、输出 ZIP 和解出的文本配置位于 `notebooks/`。

## 2. 对照基准：真实得分版本 V2

使用 `EXP/EXP003/outputs/v2/submission.zip`，不是当前可变的 `EXP/EXP003/submission/`。

- SHA256：`5872220caee51d7c4de969f83453b9173221c247858f3e7f2516e6809350087c`。
- 原始归档为主代理 + 一次只读代码分析子代理，无 LoRA、无 skills。
- 主代理先根据题面跳过明显 HARD，其余定位后调用分析代理，再独立复核并按全部正向条件决定 EASY/HARD。
- EASY 仅允许一个现有实现文件内、一个或两个紧密相关函数、已确认唯一根因、明确修改与可运行检查；不满足或不确定即退出。
- 主代理：temperature 0.2、top_p 0.95、输出上限 16384、thinking 4096。分析代理：输出上限 4096、thinking 1024。
- 每题 10 分钟、40 次工具调用、100 轮；timeout_seconds 为 600。
- 分析子代理不能运行命令、编辑或提交；不能用后来工作目录中已增加 run_command 的子代理配置冒充这份归档。

## 3. 配置总览（按实际包或可证明的有效载荷）

以下均使用官方 Gemma 4 31B QAT 别名。输出上限是每次响应配置，不代表上下文长度扩大，也不是实际输出量。

| 方案 | LoRA | Agent 结构 | 每题分钟 | 工具调用上限 | timeout_seconds | 最大轮数 | 输出上限 / thinking |
|---|---|---|---:|---:|---:|---:|---|
| 原始 V2 | 无 | 主代理 + 只读分析子代理 | 10 | 40 | 600 | 100 | 16384 / 4096（主代理） |
| Flexonafft Budget-Aware | 无 | 单代理，YAML 挂 9 工具，提示词禁用 3 个图工具 | 8 | 28 | 240 | 80 | 8192 / 4096 |
| Bliv 0.22 / Victor 复刻 | 无 | 单代理，9 工具，提示词禁用图工具 | 8 | 40 | 240 | 80 | 8192 / 4096 |
| Davis V19 | 无 | 单代理，只挂 6 个基本工具 | 8 | 28 | 300 | 80 | 8192 / 4096 |
| Patchsmith exp021 历史 0.22 包 | 无 | 单代理，6 个基本工具 | 8 | 28 | 60 | 80 | 8192 / 4096 |
| Patchsmith exp025 当前候选 | 无 | 单代理，6 个基本工具 | 8 | 40 | 60 | 80 | 8192 / 4096 |
| Ayush adapter 提交 | 有，main_lora | 单代理，9 工具 | 8 | 28 | 240 | 80 | 6144 / 4096 |
| Hanh 当前 baseline | 无 | 单代理，9 工具，提示词禁用图工具 | 8 | 28 | 240 | 80 | 8192 / 4096 |

全部这些已检查的公开包均没有分析子代理或 skills。原始 V2 则包含分析子代理。它们都包含官方现成工具的声明，没有因此新增一套自定义执行工具。

## 4. Bliv：标题 0.22，三个直接改动

来源：[LB 0.22 | 3 tweaks, 40 tool calls, no training](https://www.kaggle.com/code/bliverrigpdoge/lb-0-22-3-tweaks-40-tool-calls-no-training)。

复刻来源：[Victor 的 Gemma4 Pack LB 0.22](https://www.kaggle.com/code/victorzhong0110/gemma4-pack-lb-0-22-40-tool-calls)。

- 无 LoRA。作者 FILES 只有 agent.yaml、sampling、eval_config 和 system prompt 四份文本文件。
- 在其所引用的父方案上，将 28 次工具调用放宽到 40，时间仍为 8 分钟。
- submit_patch 后只回复 Done；收到调用预算耗尽提示时立即提交，不再写长总结。
- 在系统提示词尾部嵌入 `{problem_description}` 和 `{hints?}`，让任务文本保留在系统指令里。它是题面固定，不是扩大模型上下文。
- 题面给出路径就直接读取；否则 git grep 精确标识符，结果限前 20 行。提示词禁用三个图工具，尽管 YAML 仍列着它们。
- 最多约 10 次调用定位阅读，第 12 次调用前必须编辑，第 20 次后不开新探索；修改后一个检查、必要修正、提交。
- 没有 V2 的严格 EASY/HARD 判定，甚至要求不确定时做 best-guess edit。这是作者的激进取舍，不是已证明对任意任务最优。

核验：字面量 FILES 的声明摘要为 `a6c6460094d8`，本轮重算一致；四份文件与 Victor 输出 ZIP 逐字节一致。因此 Victor 是同一配置复刻，不能统计为独立策略或独立效果证据。Victor 自己也明确没有声称其复刻获得 0.22。

## 5. Flexonafft：按工具调用阶段推进

来源：[Gemma 4 | Budget-Aware Coding Agent v2](https://www.kaggle.com/code/flexonafft/gemma-4-budget-aware-coding-agent-v2)。这里是另一位作者的 v2，和本项目 V2 无关。

- 无 LoRA、无子代理，输出 ZIP 为四份配置/提示词。
- 从题面提取精确函数、签名、消息、返回值和边界条件；合并已知且独立的搜索，一次读取实现与附近调用者/测试，避免重复微小阅读。
- 1–8 次定位，9–12 次编辑，13–20 次验证修正，20 次后只收尾；不做严格二分类预筛。
- edit_file 失败后重读精确片段；两次匹配失败才使用小型 inline Python 精确替换，禁止一直重复错误调用。
- 验证限少量针对性检查，不跑全库；对环境问题不反复安装依赖或修理测试。
- 8 分钟 / 28 调用 / 输出 8192。其后续复用者说明中将它称为公开 0.22 基线，本轮没有获取其对应官方提交明细。

抓到的 `prvsiyan/gemma-and-the-shape-of-doubt` 输出 ZIP 与 Flexonafft 本轮输出 SHA256 完全相同：`6ff73d104725cc31deadd18787f3f55e5ce534889cec82387e3b280637d34887`。可视为同一包，不当作第二套算法。

## 6. Davis V19：六工具、一次检查、及时退出

来源：[Gemma 4 Agent Baseline](https://www.kaggle.com/code/davis0178/gemma-4-agent-baseline)。

- 无 LoRA、无子代理，真正从工具声明中删除三个图工具，只保留 shell、读、改、写、状态和提交。
- 读取命中区域最多约 120 行，最多一个补充定位；第 12 次前编辑。
- 修改后最多一次针对性检查；若断言直接涉及修改，修正一次，然后提交；不因无关环境错误无限重试。
- 状态剩余少于 90 秒时立即提交；提交后只输出 Done，不再调用工具。
- 当前输出的 v19_manifest.json 声明 historical_public_score=0.22、historical_submission_date=2026-10-13、payload_matches_original_v19=true、score_rerun_in_this_notebook=false。这里是保存的历史成绩声明，不是本轮重新评分。

与 V2 的关键差异：放宽接受标准，压缩单题验证/探索成本，而不是让分析子代理先给出足够完整的确定性证据。

## 7. Patchsmith：给验证留预算，并动态止损

来源：[Gemma 4 Repair Lab: Compare Before You Submit](https://www.kaggle.com/code/denpugovkin/gemma-4-repair-lab-compare-before-you-submit)。

- 无 LoRA、无子代理、无 skills。历史 0.22 对应 `outputs/best/score_022_submission.zip`，为 exp021/V5。
- 先确定行为契约，正常目标是 6–8 次付费工具调用内做出有证据支持的首个修改；明确禁止为了尽早修改而编造装饰性补丁。
- 一次有界命令读取实现及调用者/测试；通常 80–120 行上下文；特性任务检查相似实现、导出、注册与分发。
- 为收尾保留至少 4 次付费调用和 75 秒；首个修改后、接近保留区时调用 get_status。
- 最后一次修改后重新编译，合并编译和小型行为检查，保留真实退出码；与修改相关的失败只纠正一次。
- 连续两次动作没有新证据时只转向一次或收尾；四分钟后只为明确的修正/验证继续，不再开启广泛探索。
- 以上是提示词里的停止规则，没有额外全局调度器。
- 当前 `submission.zip` 是 exp025，单独把调用从 28 加到 40；其他运行文件相同。metrics.json 中 public_lb=null、competition_submission_status=NOT_SUBMITTED、quality_measured=false。不能将历史 0.22 记到当前 40 调用候选。

相关派生：[Can Gemma 4 Become a Software Engineer?](https://www.kaggle.com/code/evgendvorkin/can-gemma-4-become-a-software-engineer)。当前包在 Patchsmith 上增加约第 16/20 次调用的决策检查点；无 LoRA。其说明明确将 0.22 归于父方案，不能把派生检查点称为已经提高了 LB。

## 8. Ayush：确实带 LoRA，但不能据此证明 0.22 来自 LoRA

来源：[Version 1 added Adaptor](https://www.kaggle.com/code/ayush04barai/version-1-added-adaptor)。配套训练：[lora-step-2](https://www.kaggle.com/code/ayush04barai/lora-step-2)。

- ZIP 的 agent.yaml 明确写 `adapter: main_lora`；中央目录有 adapter_config.json 和 adapter_model.safetensors（原始权重条目 54,503,808 字节）。这不是仅在 Notebook 标题中提及 LoRA。
- 实际适配器配置 r=16、alpha=16，第 30–59 层，q_proj/o_proj/down_proj。只训练一部分层和模块，并非全主干更新。
- 训练源码从 kit 中选择已解决轨迹的源码 edit_file 调用，只监督编辑调用目标；排除测试、临时脚本和过长样本。源码中的训练设置为学习率 2e-4、最长上下文 12288、最长目标 1536，按仓库选择少量 held-out 样本。
- 与我们 EXP011 的完整多步轨迹训练侧重点不同：这是 edit-only 训练，主要练精确编辑，而非完整探索与验证流程。
- 提交配置仍是单代理、8 分钟、28 次、输出 6144、thinking 4096，没有 V2 的严格 EASY/HARD 筛选。
- 作者说明写其以往分数范围 0.12–0.22，并强调单次分数波动。没有给出足以证明这份适配器稳定优于相同无适配器提示词的重复对照；本轮不把它作为“LoRA 导致 0.22”的证据。
- 本轮读取了适配器声明/配置和权重文件目录，没有加载权重，也没有核实训练日志中的实际训练样本数或收敛结果。

## 9. 其他抓取内容与去重

- [Hanh baseline](https://www.kaggle.com/code/honghanhhh/gemma-4-baseline)：当前说明为 v6、父方案 0.22；沿用 Flexonafft 配置，增加临时文件清理、同步/异步等平行实现与导出检查。不能沿用旧 URL/标题把当前 v6 自动称为已复现 0.24。
- [SuperAgent](https://www.kaggle.com/code/matterhorn3838/gemma-4-superagent)：名称是 SuperAgent，实际 ZIP 仍是单代理、无适配器、8 分钟/28 调用；主要改为有界假设验证、平行路径检查及边界情况审查。
- [Single Agent Anytime Patch](https://www.kaggle.com/code/leoprovorov/single-agent-anytime-patch)：源码先后有多组 FILES；实际输出 ZIP 的 temperature 为 1.0，不能把后面演示的 0.2 当成该输出的参数。无 LoRA。
- [Score To Gemma 4](https://www.kaggle.com/code/leoprovorov/score-to-gemma-4)：已保存源码；强调输出上限 8192、timeout 与精确接口契约。关于分数重复性的表述是其研究说明，未在本轮复算。

## 10. 相对 V2，哪些变化最实质

1. **接受策略**：V2 先严格判断能否做，几类公开基线先定位并尽快修。它们扩大尝试覆盖面，同时接受更高的单题失败风险；Patchsmith 用有证据的早修改与止损缓和这一取舍。
2. **代理结构**：V2 的读、分析报告、独立复核会消耗调用和上下文；本轮主要公开包都由一个代理完成。是否因此更强不能仅由跨方案单次成绩确定。
3. **资源使用**：不是简单给更多时间。常见上限反而是 8 分钟、28/40 次、8192 输出；V2 为 10 分钟、40 次、16384 输出。V2 不是完全没有工具和轮数限制。
4. **减少环境摩擦**：精确 git grep、有界阅读、编辑失败后换方法、只跑针对性检查、避免反复修测试环境。V2 已有针对性检查和清理要求，并非这些做法完全没有；公开包把阶段和停止条件写得更明确。
5. **动态收尾**：Patchsmith 4 调用/75 秒保留区、Davis 剩 90 秒提交，都是 get_status 驱动的单题软停止策略，不是整场 12 小时动态调度。
6. **LoRA 证据**：多份标注 0.22 的包没有 LoRA，所以不能将这一成绩档位归因于微调。确有 LoRA 提交代码，但仍缺同条件重复对照证明净收益。

## 11. 对抗性复核

- 不以 Notebook 标题、票数、分数排序名次当成当前版本的官方提交成绩。
- 不把 Bliv/Victor 或 Flexonafft/Shape of Doubt 的同包复刻计为多份独立证据。
- 不把 Patchsmith exp021 的 0.22 错配到 exp025，或把派生 P2 的行为检查点当成已验证提升。
- 不以源码中的 LoRA 教学/训练变量推断最终包启用；Ayush 已检查最终 ZIP 内声明及配置，但张量内容/在线加载仍未复验。
- 不以源码最后一次赋值推断已有输出 ZIP；Anytime 的实际输出存在不同参数。
- 早编辑/少验证的具体数字是作者策略，不是官方保证。把所有环境错误都忽略、无依据猜补丁、或声称所有图工具永远无用，都不应当作普遍正确的工程规则。
- 本轮没有产生新的 CV/LB，不能把跨方案分数差归因于任意单项改动。
