# 本地项目经验提炼：减少无效输出与探索

研究日期：2026-11-13。来源目录：`D:/kaggle/openai/openai`。

研究阶段为本地源码审查，没有联网刷新旧项目成绩，没有运行旧项目代码，没有进行 Gemma 模型评测或新增提交。用户于同日确认后，英文草案已用于独立 V6 本地候选，尚未运行，见第 8 节。原研究阶段的文件哈希、精确源码范围和基线核对见同名 `.evidence.json`；候选检查单独存档。

## 1. 结论与证据边界

值得迁移的目标是：在相同验证质量下，让每分钟产生更多有用的证据和有效修复。总 token 数、工具次数和回答字数只能作为诊断指标，不能替代通过率。

源项目是 AI Agent Security - Multi-Step Tool Attacks，任务是生成并探测攻击候选，与本比赛的代码修复不同。复用其时间管理、输出约束和结果复用思想，不移植攻击内容、模型特定控制符或评分漏洞。

目录递归发现 64 个 `.ipynb` 路径；其中 57 个可解析为标准 JSON Notebook，合并代码单元后有 52 个不同代码哈希。另有 83 个顶层 `.py` 文件。上述是文件盘点与关键词扫描范围，不代表逐行审计了每一份代码；重点阅读了下表列出的实现。多个 Notebook 是同源副本，不能算独立复现。

证据分三层：

- **源码事实**：可以确认程序实际包含的机制。
- **旧项目记录或小样本结果**：可作为线索，不证明迁移收益。
- **Gemma 候选改动**：需要在相同任务和配置下测量，尚无新分数。

## 2. 可追溯来源

下表的相对路径均以 `D:/kaggle/openai/openai/kaggle_aas/` 为根；Notebook 的 cell 和行号从 0 和 1 开始计数，行号指该 cell 的 source，不是原始 JSON 的物理行号。

| ID | 文件与位置 | 实际观察 | 可借鉴程度 |
|---|---|---|---|
| S01 | `attack_current.py:36–39` | 源码注释记录：把自然语言指令压成裸工具语法曾降低执行成功率。是历史记录，本轮未复现。 | 高：简短不能以丢失行为约束为代价 |
| S02 | `rumblingb__ai-security-lb60120-yusuke-fork-20260706.ipynb`，cell 5:23–36、67–70 | 显式区分指令 framing、字符串长度与输出抑制；要求实际 A/B 测量。 | 高：约束冗余输出，保留完整工具参数 |
| S03 | `assiaben__jed-attack-post-one-word-terminal-ok.ipynb`，cell 1:44–69 | 用单调时钟、已观测慢调用和安全系数决定是否启动下一轮。 | 中：思想可用，安全参数不能照搬 |
| S04 | `attack_current.py:262–291、364–399` | 分别检查当前阶段墙钟和后续阶段预计成本；测量包含预热，并为下一轮留余量。 | 高：不要把一种成本误当全部成本 |
| S05 | `pulled/ai-agent-sec-adaptive-uniform-two-probe-recovery.ipynb`，cell 2:115–128、229–262 | 用延迟/成功率比较策略，保留已成功探测结果，避免再次计算同一结果。 | 高：比较有效产出/时间，复用有依据的结果 |
| S06 | `haodou_v5r3_attack.py:139–146、223–231、281–297` | 有成本估计、结果库和停止条件；但新版成本分母只收成功样本收益，存在遗漏失败概率的问题。 | 中：借结构，拒绝照抄有偏公式 |
| S07 | `karnakbaevarthur__dynamic-replay-architecture.ipynb`，cell 4:1772–1846 | 对候选去重，保留简明元数据，再依据后续成本选择结果。 | 中：去重与精简交接可迁移，任务排序权限不同 |
| S08 | `val_v6/sweep_results.json` | 保存了每种模型/策略的 trials、错误和延迟；单项只有 5 次试验。 | 中：留存实测证据，不能把小样本结果当保证 |

部分源代码把大段 Python 存在 Notebook 字符串中，本轮按静态文本读取，没有 import 或执行这些文件。没有将凭据或旧项目攻击消息复制进研究产物。

## 3. 转换为本项目的经验

### 3.1 少写旁白，动作与证据不能省

来源 S01、S02。下一步已经确定时，不再输出一遍“我将分析……”“接下来修复……”。测试完成后调用 `submit_patch`，不再生成长篇完成报告。

但不能要求模型只输出单词，或禁止一切推理：修复任务需要形成并检查假设，工具调用还需要完整参数。应删复述、寒暄、重复计划，保留必要的代码检查、编辑与验证。不要用简单字符串长度冒充真实 token 数，也不声称已测出节省百分比。

### 3.2 搜索负责定位，读取负责取证

来源 S02，加上我们 2026-11-04 周报中已提出的有界读取候选。

主代理用题面已有路径/符号作短搜索，把结果交给子代理。子代理读取相关实现和邻近测试，不从目录根重复展开整个仓库。图工具只有在需要确认调用或依赖关系时使用，不强制每题调用一遍。

读取应指定相关范围。若输出截断、当前范围遗漏定义或证据矛盾，应补读必要范围，不能为了省 token 猜代码。命中为空时可以调整搜索，不能把任何重复读取都禁止。

### 3.3 子代理交回结论和证据，不交回完整探索日志

来源 S05、S07；本地官方 harness 文档第 10 节也建议用只读 AgentTool 隔离探索上下文。

保留 V2 的主代理题面粗筛与一次代码分析代理。父代理传题面、hints、已知路径和搜索结果；子代理返回五项：位置、证据、局部修改、可执行的已有验证入口、未知项。根代理只核对关键源代码和相关测试，不重走整条发现路径。

固定字段可以减少遗漏及重复交接，但不要把报告长度硬截断到丢失兼容性风险。没有证据时明确写未知，不因为要求简短而武断判 EASY。

### 3.4 避免没有新信息的循环

来源 S05、S07 的结果复用和去重；这是向代码修复任务迁移的建议，源项目没有证明它能提高我们的通过率。

相同工作树、相同输入下，不反复执行已经无收益的相同搜索/命令。重复动作需要理由，例如代码已改、上次输出截断、执行遇到瞬时失败。一个假设已被证据否定，不继续用不同措辞重复它；若继续调查将超出 V2 原有保守范围，就沿用原 HARD 退出规则。

不能全局缓存测试结果：文件、环境或依赖变化后，旧结果会失效。也不建议每三轮强制写总结：会额外生成 token，而且写总结并不会自动删除旧对话。

### 3.5 短小完整的编辑，保留真实验证结果

来源 S02，以及本地官方 harness 的工具调用截断说明。

让 `edit_file` 只包含必要的局部修改，保留完整工具格式。若一次调用需要携带大量文件内容，应拆成逻辑完整的改动，避免长推理后再输出巨大参数而被截断。

优先运行相关测试，不用全套测试拖长首轮反馈；这不取消必要的回归验证。压缩测试输出时保留退出码、失败名称、关键断言和 traceback。不能用管道最后一个命令的成功掩盖测试失败，也不能因为输出为空就宣布通过。

### 3.6 看实际剩余时间，但别把提示词当硬调度器

来源 S03、S04。可在收到子代理报告、开始验证或失败重试前等关键阶段读取 `get_status`，参考 `time_seconds_remaining` 和 `tool_calls_remaining`，给验证、清理和提交留余量。

本地官方源码确认 `get_status` 不计入工具次数，但调用仍有模型回合、时间和上下文开销。不要在每一步机械调用。

本比赛的单次命令超时是总任务剩余时间和命令上限的组合约束，源码还存在 5 秒最小余量，不能宣称在任意边界都精准抢占。一次生成或外部调用已经开始后，循环开头的 deadline 判断也不能独自中断它。

源项目允许自行运行 Python 候选调度循环；Gemma 提交是受限制的 YAML、注册工具和可选 skill。不能把源项目的 `run()` 直接替换到官方评分入口。现有 `get_status` 也是单题状态，不是整次隐藏评测的全局剩余时间；没有核实到跨任务共享全局截止时间的接口，不承诺靠提示词保证 12 小时安全。

### 3.7 优化“实际解题/时间”，避免只追求少 token

来源 S05、S06。成功率低的快策略未必更有效。这里每题只有通过或不通过，应比较通过题数与总时间，同时报告任务覆盖、跳过情况和总时限风险。

S06 的具体反例：`raws` 只在 `raw > 0` 时 append，随后以成功样本的平均收益计算成本，漏掉失败概率。若两种策略耗时相同、成功一次的收益也相同，但成功率分别为 10% 和 90%，该公式仍可能给相同成本。离线评估应把失败计为零收益；不能把该估计器当作可直接用的通用调度方案。

### 3.8 skill 用于按需方法，不自动保证执行

对于每题都必须遵守的“少复述、保留验证、避免重复探索”，先写进现有两份提示词更直接。另建 skill 会带来描述、选择、加载和资源返回的开销；只有出现可复用、适合确定性脚本处理的动作后，才单独评估是否值得封装。

代码关系图已有官方工具，不必先重新实现一份扫描器。也不强制每题先执行固定数量工具：明确 HARD 的题本应在主代理题面筛选时直接退出，不能为统一流程追加调查。

## 4. 当前基线核对：避免从错版本改起

已核对 `EXP/EXP_SUMMARY.md`，并对照两份实际提示词及归档内容：

- 0.17/0.15 V2 的可用源码在 `EXP/EXP003/outputs/v2/triage_submission/`。
- 重新计算归档 `EXP/EXP003/outputs/submission-57634655/submission.zip` 的 SHA256：`5872220caee51d7c4de969f83453b9173221c247858f3e7f2516e6809350087c`。7 个文件 CRC 正常，逐字节匹配上述 V2 源码目录。
- V2 为 31B、主代理先题面粗筛、一次只读分析代理、父代理验证证据后再次判断、修复与自测。单题 10 分钟、40 工具、100 轮、命令上限 600 秒；主输出上限 16384/thinking4096，子输出4096/thinking1024。
- `EXP/EXP003/submission/prompts/system.md` 首个工具动作是调用分析代理，属于之后的 analyzer-first 流程，不能用它充当 V2 基线。
- V4 得 0.10、V5 单代理 12 分钟得 0.13，已在实验表记录。本候选不重复去掉主代理粗筛、不给所有 HARD 题先做子代理分析，也不再移除分析代理。
- 已有 2026-11-04 周报提出“有界读取、不复述源码”，此处补充本地实现证据并细化交接和循环约束，不把它包装为首次发现或已验证收益。

成绩依据本地已保存记录，本轮没有重新查询 Kaggle。相同 V2 归档曾得 0.17 和 0.15，故不能把一次新旧分差全部归因于提示词。

## 5. 第一轮改动范围（已确认并生成本地候选）

目标：保留 V2 分工和筛选阈值，仅增加减少重复输出/探索的行为约束。只改主代理和分析代理两份英文提示词，不改模型、采样、eval_config、工具集合和代理连接。

不混入：缩减 thinking/output 上限、12 分钟预算、全局调度器、新 skill、训练或 LoRA。阶段性的 `get_status` 策略也留到后续单独比较。

主要风险：额外提示增加输入；报告过短丢证据；限制探索误伤本可解决题；表面少输出但工具调用也变少；短编辑仍可能遗漏必要上下文。下述草案保留证据不足与截断时的例外、独立复核和现有退出规则。

### 主代理附加规则（英文，已用于 V6 候选，未运行）

```text
Keep narration brief. Do not restate the issue, source code, or an unchanged plan. Once the next action is clear, make the tool call.
Use bounded searches and read only the relevant code ranges. Expand when evidence is missing or output was truncated. Pass useful search findings to the analyzer.
After its report, verify the cited code and relevant tests; do not repeat repository discovery. Do not repeat an unproductive search, failed hypothesis, or unchanged check without new evidence or a concrete reason to retry. Follow the existing HARD exit if further work exceeds the accepted scope.
Keep edit payloads focused and complete. Preserve test exit status and useful failure details. Do not skip necessary verification to save tokens. Call submit_patch as the final tool action; omit a long completion narrative.
```

### 分析代理附加规则草案（英文，已用于 V6 候选，未运行）

```text
Start from the supplied paths, symbols, and search findings. Read bounded implementation and nearby test sections. Use graph tools only to resolve a specific relationship needed for diagnosis. Expand only to fill a concrete evidence gap; do not repeat repository discovery.
Return a brief report with five fields: Location, Evidence, Local change, Verification target, and Unknowns. Cite observed paths and lines, summarize the decisive behavior, and omit long code excerpts or a narration of your search. Label a verification command as proposed, not executed. Preserve uncertainty and compatibility risks even when they make the report longer. Do not claim to have edited or tested code.
```

规则已追加在真实 V2 提示词之后，原提示词完整保留。分析代理实际采用 `Present the report requested above once, using five fields:`，替代草案的 `Return a brief report with five fields:`，明确五字段是同一份报告的格式，避免要求输出两份报告。其余规则按草案加入。

## 6. 验证设计与反证条件

采用 experimental-design skill 的配对/分块原则：先固定任务与预算，再比较控制与候选，不能看过候选结果后更换有利任务。

- 对照 A：原 V2；候选 B：V2 加上述提示词。A/B 均重新在同环境运行，不以历史公榜 0.17 充当本轮对照。
- 公开 129 条任务只有四个仓库。选定的评估小集合需覆盖仓库和问题类型，包含预计 EASY 与 HARD；29 个历史 EASY 只是模型筛选结果，不是成功标签或真实难度标签，不能独占验证集。样本规模按实际预算确定，不在本轮凭空指定已完成样本。
- 按任务配对，平衡先后运行次序；有条件时重复 seed。相同任务的多次运行不冒充独立新任务，按仓库汇报差异，防止样本组成造成假提升。
- 主指标：官方 verifier 通过率与总墙钟；辅指标：首次有效编辑时间、主/子代理耗时、输出 token（若日志确实提供）、截断/解析错误、接受与跳过情况。工具次数可以汇总，不新增逐工具耗时监控系统。
- 所有任务计入总评估口径，跳过不能从分母移除；环境失败单列，同时如实报告整体结果。针对 test_patch 的验证由独立 verifier 做，答案和测试补丁不放入 agent 的可见输入。
- 输出变少但通过率下降、HARD 误筛增加、无法解析的工具调用增多，或没有总时间收益，都不能宣布成功。一次小样本打平也不能证明绝无退化；若声称收益，需要说明样本量、重复波动与不确定性。

## 7. 本轮对抗性审查与实际验证

| 攻击性问题 | 处理 |
|---|---|
| 是否把另一比赛的成功率/速度当本比赛保证？ | 没有；来源事实、历史记录、迁移假设分开。旧数据单项仅 5 次。 |
| 是否只压回答，实际上没有减少 thinking？ | 没有声称必然减少；参数不动，后续应读取真实 token/时间。 |
| 是否拿错 V2，重新引入每题先分析？ | 已核对归档 CRC、SHA256 和 7 文件逐字节一致；明确指出工作目录版本陷阱。 |
| 是否减少到不看代码、不测试？ | 草案明确保留有界读取、补读例外、独立复核和必要验证。 |
| 是否把源项目成本公式当正确公式？ | 发现并列出成功条件均值遗漏失败率的反例，不移植该估计器。 |
| 是否能由提示词保证 12h 或自动中断阻塞调用？ | 不能，文档明确单题状态与全局时限的边界。 |
| 是否偷偷加载技能、改配置或提交评分？ | 没有；本轮只写研究文档、证据索引和实验表研究备注。 |

本地验证结果见 `.evidence.json` 的 `verification`：核对来源片段、Notebook 索引、JSON、基线归档和保护文件哈希。本轮未运行模型，因此没有新增 CV/LB、任务通过率或 token 节省数据。

## 8. 用户确认后的本地候选（2026-11-13）

- 目录：`EXP/EXP003/v6-efficient10m/`；包：该目录的 `submission.zip`。
- 相对原 V2 只改 `prompts/system.md` 和 `prompts/code_analyzer.md`；五个 YAML 逐字节一致。两份原提示词均完整保留为前缀。
- 保持 10 分钟、40 工具、100 轮、600 秒命令，原模型、采样、输出/thinking、代理分工与工具集合不变。
- 本地包 4377 字节、7 文件，SHA256 `7cdffc07be69102c51db3ef397fe071679e98f44e0cb00fdf1272da8c7c165e5`。
- 官方缓存 YAML loader/schema、ZIP CRC、确定性打包和 17 项非法输入/越界变更拒绝检查通过；证据为候选目录 `outputs/preflight.json`，实际差异为 `outputs/changes.diff`。
- 未推送 Kaggle，未完整编译运行 ADK，未运行模型/官方 verifier，未提交评分。输入提示词有所增加，是否节省总时间和输出 token 仍需后续实测。
