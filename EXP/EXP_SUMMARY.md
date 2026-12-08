# EXP_SUMMARY.md - 实验记忆表

> 本文件记录本比赛的实验。每个实验（成功或失败）都必须追加结果；提新想法前先 grep 本文件，不能重复已失败方案。

## TL;DR（当前状态）

- 最新训练推送及验收（2026-11-18 23:02 API核验）：EXP010 v6已COMPLETE；真实4×NVIDIA L4，单题9样本完整5轮/45更新，无截断。两个极值反向、适配器有限性、输出改变和保存重载检查全部通过；训练脚本用时2551.34秒（42分31秒），不含排队，不是比赛评分。

- 最新训练结果：EXP010 v6单题LoRA链路已打通。五轮按目标token加权的训练loss依次0.444055、0.442110、0.428602、0.410750、0.360560；四卡张量显存峰值20.351/20.656/20.829/18.746 GiB。adapter 244,980,744字节，重载输出误差0。仅说明训练流程通过，无独立验证集/CV/LB或新任务能力结论；本地下载完整性另见验收文件。

- 最新官方提交（2026-11-15 20:43:16，Asia/Shanghai）：V9 self-triage10m 已提交，编号 `58384638`；20:48:19 API回查为 PENDING，尚无分数/错误。Kernel `laicxm/exp003-v9-self-triage-10m` v1（ID145194459）CPU打包COMPLETE；下载ZIP与本地冻结包逐字节一致，9文件/单一31B/仅显式10分钟预算通过核对，双方自定义输出/thinking上限仍缺省、官方默认仍生效。主提示词/子代理/skill及冻结包未改，只发起一次代码提交请求。SHA256 `506000a1ec07ae176ed0f7a9c91b481faf1e0989902182eeecffc4343cbb65b1`；证据在该版本outputs/remote-verification.json、submission-attempt-2026-11-15.json、submission-status-2026-11-15.json。11月14日周报仍在7天内。此为提交受理，尚非评分成功。

- 最新本地候选（2026-11-15）：`EXP003/v9-self-triage10m/` 已按用户批准改为自主保守判断；调查工具前可仅凭题面直接跳过明显难题，后续依据自身修复/验证把握判断，删除单文件/单函数等四条硬门槛和分析请求中的冲突约束。每题10分钟，eval_config.yaml仅显式保留max_time_minutes；删除自定义工具总次数、轮数、命令超时及主/子输出和thinking token上限。温度0.2/top_p0.95/include_thoughts保留。官方默认仍生效（文档：100工具/500轮/300秒命令；本地官方约束编译实测主/子均16384输出/4096思考），不称无限制；子代理默认token比V8更大，可能增加耗时。31B/只读子代理/定位脚本不变，skill说明同步初筛顺序。40项本地检查通过，含9项变异拒绝和真实ADK/官方技能执行器WSL冒烟；无本地模型推理、Kaggle Docker全任务或评分verifier；现已提交58384638，PENDING、尚无CV/LB结果。ZIP9文件/7686字节，SHA256 `506000a1ec07ae176ed0f7a9c91b481faf1e0989902182eeecffc4343cbb65b1`；证据、差异及完整中文在该版本outputs/，V8保持原样。

- 最新评分结果（2026-11-15 API核对）：V8提交 `58348309` 已结束，状态 COMPLETE，但公榜分数为空，官方错误为 `Your submission notebook exceeded the allowed runtime`，应记作整次评测超时失败，不是0分或评分成功。暂无隐藏逐题轨迹，不能仅凭该错误确定是留题数量、筛选耗时、单题求解还是阶段2验证导致总时限耗尽。证据 `EXP003/v8-skill-locator12m/outputs/scoring-result-2026-11-15.json`。方案、预算、模型和提交包未修改，未再次提交。

- 最新官方提交（2026-11-14 23:55:21，Asia/Shanghai）：EXP003 V8 skill-locator12m 已提交，编号 `58348309`；23:55:36 API回查为 PENDING，暂无分数/错误。Kernel `laicxm/exp003-v8-skill-locator-12m` v1（ID145025348）CPU打包 COMPLETE；下载ZIP与本地冻结包逐字节一致，9文件/单一31B/12分钟均核对通过。31B主代理+只读分析子代理+code-locator skill，40工具/100轮/600秒命令不变；只调用一次代码提交接口，未重复提交。证据 `EXP003/v8-skill-locator12m/outputs/{remote-verification,submission-attempt-2026-11-14,submission-status-2026-11-14}.json`。提交前周报 `docs/Idea_Research/weekly-2026-11-14.md` 已更新，包含未解答的隐藏技能环境风险；GitHub7897代理失败，未绕过。此为提交受理，尚不能宣称评分成功。

- 最新本地候选（2026-11-14）：`EXP003/v8-skill-locator12m/` 将定位命令迁入官方 skill。主提示词只保留用户正文的英文翻译，且经用户单独同意，仅把第一步入口改为加载 code-locator 技能并执行定位脚本；删除附加说明和编码命令。新增最短使用说明 SKILL.md 与 scripts/locate_code.py，agent.yaml 注册该 skill；31B、子代理、12分钟/40工具/100轮/600秒命令及采样不变。脚本明确扫描 /workspace、以 --anchors 接收 JSON、保留 -I -S 隔离进程，并忽略官方 .adk_exec_<8hex>.py 包装文件以避免自匹配。33项预检通过（包含21项迁移核心回归组）；真实 google-adk 1.34.0 / adk-submission 0.2.13 编译、技能发现/加载、run_skill_script 经官方 adk-eval-core 0.1.0 执行器在 WSL 沙箱运行通过；非法输入/缺标记/错名/Unicode/注入/只读与清理均验证。九个业务工具在编译测试中为不执行的占位注册；未运行本地模型、Kaggle Docker 全任务或评分 verifier；现已提交58348309，PENDING、尚无CV/LB结果。ZIP9文件/7628字节，SHA256 `263c72271d512d812aec04fbcadbd5eb6a33caf910f0f4f6dc07bb87e2097cfc`；中文全文 `outputs/prompt-zh.md`，证据 `outputs/preflight.json`、`verification.log`。V7原包保留。官方会自动加入技能指导，不能把主提示词缩短等同于总输入token或耗时必然减少。

- 上一版主提示词修订（2026-11-14）：按用户提供的完整前半段更新 `EXP003/v7-fixed-triage12m/submission/prompts/system.md` 的英文指令，并拼回压缩前的定位说明和原固定命令；新增 HARD 时只输出 HARD、仅输出工具原文/结论、严禁防御性编程等用户条款，其余文字按用户提供版本替换。脚本载荷及包内其余六文件逐字节不变；实际预算仍12分钟/40工具/100轮/600秒命令，31B和分析子代理不变。保留原文“十分钟”接受条件表述。更新ZIP7299字节，SHA256 `b0bb6dff59c14cbd48136189bd976b5fb3adeb2671f95cf30f5209efe00399cd`；原12分钟包/提示词/检查已备份。源码-ZIP/CRC/确定性打包/原定位脚本哈希/官方缓存schema通过，6项越界变更被拒绝。完整中文在 `EXP003/v7-fixed-triage12m/outputs/prompt-zh-user-rewrite-2026-11-14.md`；证据 `outputs/preflight.json`。未模型评测、完整官方verifier、推送或提交评分，无新CV/LB。

- 历史12分钟候选（2026-11-13）：EXP003 V7 fixed-triage12m，单独保存在`EXP003/v7-fixed-triage12m/`；基于上方对话已提供的V7精简10分钟包，仅将`evaluation.max_time_minutes`从10改为12。原10分钟包保留；主/子提示词、31B、40工具、100轮、600秒单命令及采样逐字节不变。7文件ZIP6148字节，SHA256 `3c017d91adc14a90bac7ab7934607a8d4865162dbb9f57cf4016d8ad883980aa`。实际检查：源文件/ZIP一致、CRC、确定性重打包、缓存官方目录/YAML/Agent schema通过，4项越界变更被拒绝；未跑模型或完整官方verifier、未推送或提交评分。交由用户手动提交，尚无CV/LB。证据：`EXP003/v7-fixed-triage12m/outputs/preflight-before-user-rewrite-2026-11-14.json`。

- 最新本地候选（2026-11-13）：EXP003 V7 fixed-triage10m；本轮按用户要求压缩主提示词，中文自然语言300字符（含标点/工具名/换行），英文自然语言1154字符、全文5125字节；另有3971字符固定脚本命令，保持原样。保留脚本→三个图工具→主代理粗筛→一次分析子代理→复核/修复/自测/提交；包内其余六文件、31B、10分钟和原预算不变。Linux29项通过，Windows27通过/2跳过且Linux覆盖，15项异常包拒绝、缓存官方schema和FastAPI定位冒烟通过。未模型评测、推送或评分。ZIP6146字节，SHA256 `35b393333df836ac7d0088f8b2d30065b8de97b66ff8bfc2a76934414221f9a4`；证据：`EXP003/v7-fixed-triage10m/outputs/preflight.json`、`prompt-zh-300.md`。
- V7 同日精简历史：自然语言7441→3942→3107字符，随后本轮压到1154英文字符；中文译文300字符，不含固定脚本命令。历史全文11412→7913→7078字节，当前5125字节。脚本、调用命令、其余提交文件和预算未变；各次修订前提示词在outputs留档。

- 本地候选（2026-11-13）：按用户确认生成 EXP003 V6 efficient10m；从0.17/0.15 V2归档复制，仅在主、子代理提示词后追加减少重复输出/探索的规则，五个YAML逐字节保留。31B、主代理粗筛、只读分析子代理、10分钟/40工具/100轮/600秒命令、根输出16384/thinking4096及子输出4096/thinking1024不变。包与官方缓存schema检查通过，17项非法包/越界变更拒绝测试通过。仅本地准备，未推送、未运行模型或提交评分。文件：`EXP003/v6-efficient10m/outputs/preflight.json`。

- 本地经验审查（2026-11-13）：已静态提炼 `D:/kaggle/openai/openai/kaggle_aas` 的输出约束、结果复用与预算机制，形成[研究记录与英文提示词草案](../docs/Idea_Research/local-agent-efficiency-2026-11-13.md)。研究阶段未改Agent；随后按用户确认生成上方V6独立候选，无新增CV/LB。已发现工作目录`EXP003/submission`并非V2，以及源项目一处成本公式漏计失败概率，详见记录。

- 最新周报（2026-11-04）：[本轮抓取与证据审查](../docs/Idea_Research/weekly-2026-11-04.md)。讨论区访问恢复，主榜API快照最高0.29；V5仍PENDING。新增重复评测、解码耗时、定位工具与LoRA源码审计资料；本轮仅研究，未改实验配置或启动任务。

- 最新提交结果（2026-11-12 API核对）：V5单代理版 `57949541` 为 `COMPLETE`、公榜0.13、无错误；主代理粗筛后直接解题，12分钟/28工具/240秒命令/80轮/8192输出，已移除子代理及报告复筛。低于历史V2的0.17/0.15，但预算及流程不同、单次评分有波动，不能仅凭此证明子代理必要或上下文压缩是降分根因。证据：`EXP003/v5-single-agent12m/outputs/scoring-result-2026-11-12.json`。

- 最新已结束提交（2026-11-03核对）：EXP003 V2 BudgetFit 12m `57887168` 因整次运行超过时限失败，无分数。按用户要求准备V5单代理粗筛后直接解题，保持12分钟及其余预算。

- 当前最佳：EXP003 v2（提交 `57504935`，官方公开分数 0.17；同一归档再次提交 `57634655` 得 0.15；两次均 `COMPLETE` 且无错误；每任务 10 分钟，严格 EASY/HARD 筛选）
- 关键教训：旧 `EXP000` 是 CSIRO Image2Biomass 图像任务骨架，不能作为本比赛的有效 baseline。
- 当前状态：EXP003 v1 `57092154` 因 Notebook 运行超时无分数；v2 `57472660` 因未处理异常无分数；同一 v2 归档于 2026-10-22 09:41（Asia/Shanghai）重提为 `57504935`，现已正常出分 0.17。
- 运行时间：已查询的 Kaggle API 未提供精确隐藏评测用时；`57547261` 和 `57579639` 均明确返回 Notebook exceeded allowed runtime。CPU 打包日志时长不等于模型评测耗时。
- 最新结果：提交 `57634655` 于 2026-10-25 23:25（Asia/Shanghai）得到 0.15；下载包与 `57504935` 的 0.17 归档 SHA256 完全一致，仍是 EXP003 v2。v3 的 `57547261` 和 `57579639` 均超时无分。暂无可证明 v2 距总时限余量或不同分数原因的逐题数据。
- 当前最佳仍为 EXP003 v2（0.17）。EXP003 V4 已完成评分：提交 `57694586` 得 0.10；它采用“子代理先题面快筛，再分析”的顺序，低于主代理先粗筛的 v2（0.17）。目前证据更支持主代理先粗筛，但同一方案评分存在波动，不能仅凭一次分数断言因果。
- E2B 流程试验：EXP004 已完成 600 步 LoRA 训练与真实 adapter 候选包校验；留出窗口 loss 2.094126 → 1.283671，尚无公开任务通过率或榜分。候选包：`EXP/EXP004/submission.zip`。
- EXP005 当前：V10 已运行完成，输出 10 条任务轨迹；其中明确完成 EASY/HARD 判断的仅 1 条，判为 HARD 并跳过；另外 9 条在模型 API 读取超时后中断，不能计入简单或困难。V10 只处理公开任务前 10 条，尚未完成公开验证或 SFT 数据筛选。
- EXP007 当前（2026-10-29）：已提交官方评分，提交 `57774779`，采用 EXP003 v2 的主代理先粗筛、再调用只读分析子代理方案，仅将根代理和子代理模型替换为 `gemma-4-e4b-it-qat-w4a16-ct`；无 LoRA、skills 或新工具。初始状态 `PENDING`，等待官方评分。包 SHA256 `bd599b9dffc66c583aa9e86018a3ade35c23a751138a68c8267b4f670575fbda`。
- EXP006 当前（2026-10-30）：Qwen-only E4B 全语言投影 LoRA 的 GPU R2 v8 已结束，但由时间护栏保存为 `PARTIAL_TIME_GUARD`，不是完整训练。4x NVIDIA L4 上完成 372 次 optimizer update，处理 1,488/8,720 个训练行（17.06%），耗时 37,803.8 秒（10.501 小时）；初始固定验证 loss 为 0.530670，最后训练 loss 为 0.329523，未产生 final validation loss 或官方任务评分。checkpoint 可恢复：`trainer.pt` 279,490,118 字节，adapter 139,602,808 字节、516 个张量，全部 finite；adapter SHA256 `bd13d240214d261fedf590c365f862488fa363ee79ccf45381bb4e4976682abb`。数据准备 READY，仍使用 16k、r16/alpha8/dropout0.05/LR2e-5；外部成功标签未重跑验证。

## 实验记录

| 实验 | 改动 | CV | LB | 成败 | 备注 |
|---|---|---|---|---|---|
| EXP010 31B 单题五轮 LoRA v6 | 原生expandable_segments分配器，保留BF16 AMP、禁止LoRA FP32输入复制、同步诊断 | 完整5轮45更新；训练loss 0.444055→0.360560；无独立验证/CV | 未提交评分 | COMPLETE：真实4×L4训练、保存、重载全通过 | 2026-11-18 23:02 API COMPLETE，版本6/ID145754204。脚本2551.34秒，不含排队；两项极值smoke通过；四卡张量峰值20.351/20.656/20.829/18.746 GiB。61,214,720可训练参数、410目标模块、r8/alpha4/LR2e-5/60语言层；零截断，原配置和数据完全一致。适配器244,980,744字节，SHA256 28315997c5ddaab6ca635758a2da3176b310dafb82390e01c740727a96b99609；输出相对base最大改变2.359375，重载误差0。loss.jsonl核实45连续更新，每轮9条各一次；逐轮目标token加权loss核对一致。v5→v6数值代码未变，仅分配器环境及日志字段变化；本配置通过不代表任意长上下文都能装下。证据EXP010/outputs/recovery-v6/inspection.json和result/。 |
| EXP010 31B 单题五轮 LoRA v5 | 同步CUDA诊断；保留禁输入FP32复制和AMP | 真实4×L4双极值反向通过；2/45更新、0/5轮 | 未提交评分 | ERROR：第三次更新306 MiB OOM | 2026-11-18 22:06 API ERROR。最长7417-token反向峰值19.848/20.528/20.701/18.641 GiB；最多目标token样本峰值20.117/18.966/19.116/16.869 GiB。正式更新step5 loss0.8488、step3 loss0.3808成功，下一长样本反向申请306 MiB失败；GPU2 allocated20.24 GiB、reserved/unallocated1.54 GiB、free19.12 MiB，提示碎片/余量。没有完成epoch和adapter；results.json的TRAINING/0更新是旧快照，以loss.jsonl和日志为准。v6按官方错误建议只启用expandable_segments，不改训练方案。证据EXP010/outputs/recovery-v5/result/。 |
| EXP010 31B 单题五轮 LoRA v4 | 官方上下文禁止FP32输入复制；保留AMP和FP32参数 | 13项CPU通过；云端0/45更新、0/5轮，无adapter | 未提交评分 | ERROR：CUDA unspecified launch failure | 2026-11-18 21:43 API和版本4日志确认。MODEL_READY 549.68秒，首次最长样本loss.backward约50秒后得到异步CUDA launch failure，没有明确OOM申请量。不能将报错改变视为显存已通过，也不能凭此确认硬件故障。保留原数据与全部超参数，下一次只增加CUDA_LAUNCH_BLOCKING定位。证据EXP010/outputs/recovery-v4/result/decoded-log.txt、exp010/error.json。 |
| EXP010 31B 单题五轮 LoRA v3 | BF16 autocast前向；FP32适配器主参数；双极值预检 | 12项CPU通过，但云端最长样本反向失败；0/45更新、0/5轮 | 未提交评分 | ERROR：PEFT显式输入FP32转换OOM | 2026-11-18 21:07 API和版本3日志确认。MODEL_READY 504.22秒，GPU2在checkpoint重算的down_proj→_cast_input_dtype→x.to(dtype)申请610 MiB，余9.12 MiB；没有memory-smoke.json或adapter。autocast只修正算子精度，未消除显式输入复制。证据EXP010/outputs/recovery-v3/result/decoded-log.txt、exp010/error.json；训练配置和数据未变。 |
| EXP010 31B 单题五轮 LoRA v2 | balanced四卡加载修复；每卡权重上限17 GiB；最长样本无更新前后向预检 | 加载与前向通过；反向失败；0/45更新、0/5轮；无训练loss曲线 | 未提交评分 | ERROR：最长样本反向CUDA OOM | 2026-11-18 19:36 Asia/Shanghai API及v2日志确认ERROR。真实4×L4，MODEL_READY在704.7秒；权重/LoRA加载后四卡张量占用14.642/15.436/15.538/12.862 GiB，语言层分配12/17/17/14。LoRA共61,214,720参数、410目标模块。最长7417-token样本前向通过，在smoke.backward的梯度检查点重算、MLP LoRA分支GPU2显存溢出：余333.12 MiB、申请610 MiB、进程占21.70 GiB。无LONGEST_SAMPLE_BACKWARD_OK/TRAIN_UPDATE/EPOCH_SAVED，未执行optimizer.step，未到适配器保存。总日志约756.9秒（12分37秒，含收尾）；旧results.json的TRAINING是失败前快照，不能视为成功。分卡加载问题已解决，训练峰值显存仍未通过。10项CPU检查及远端源码字节一致是前置检查，不代表GPU反向通过。数据/模型/5轮目标/LoRA配置保持不变。证据EXP010/outputs/training-v2-result/inspection.json、decoded-log.txt、exp010/error.json；本次只拉取诊断并记录，未改训练代码、未再推送。 |
| EXP010 31B 单题五轮 LoRA v1 | fastapi_14448，9样本、5 epochs；4×L4、BF16主干、r8全部语言投影LoRA | 未开始训练，无loss/参数更新 | 未提交评分 | ERROR：加载分发阶段CUDA OOM | 2026-11-18 API与下载日志确认；kernel laicxm/exp010-31b-one-task-lora-5ep v1（145754204）。DATA_READY通过：最长7417 tokens、目标2102 tokens、零截断。实际分配4×NVIDIA L4，每张22.03 GiB；权重读取100%后，在from_pretrained→Accelerate dispatch→root hook.init_hook发生OOM：GPU0仅余163.12 MiB，申请222 MiB失败。explicit_model_map含根映射空字符串→0；accelerate1.11.0会为该根节点设置place_submodules=True并递归搬权重到GPU0，与堆栈吻合。未到MODEL_READY、LoRA挂载或训练循环，TRAIN_UPDATE/EPOCH_SAVED均0。不能据此断言四卡总容量不够。证据EXP010/outputs/failure-diagnosis-20261118-171855/diagnosis.md、decoded-log.txt、exp010/error.json；本次仅诊断记录，未修改训练代码或重推。 |
| EXP003 V9 self-triage10m | 题面前置快筛+模型自主保守判难易；删除结构硬门槛和自定义资源上限，只显式设置10分钟 | 未本地模型评测；40项本地检查、4项打包检查通过；云端ZIP逐字节一致 | 待评分（提交58384638） | PENDING，暂无分数/错误 | 2026-11-15 20:43:16（Asia/Shanghai）官方提交58384638，Kernel laicxm/exp003-v9-self-triage-10m v1，ID145194459；20:48:19 API确认PENDING，暂无分数/错误。提交前1次额度且无pending，仅一次代码提交请求。相对V8只改主提示词、eval_config、两份采样YAML、skill说明，共5文件；31B/子代理声明和提示词/定位脚本不变。删max_tool_calls/max_turns/timeout_seconds及双方max_output_tokens/thinking_budget；官方默认不会随删除而消失，实测生成默认16384输出/4096思考，文档会话默认100工具/500轮/300秒命令。ZIP9文件/7686字节，SHA256 506000a1ec07ae176ed0f7a9c91b481faf1e0989902182eeecffc4343cbb65b1。自评信心未经校准，不能保证筛题更少或总时长不过限；未本地LLM/全任务/官方评分验证；已推送CPU打包并下载比对冻结ZIP，逐字节一致。证据preflight.json、effective-defaults.json、changes.diff、verification.log、remote-verification.json、submission-attempt-2026-11-15.json、submission-status-2026-11-15.json；完整中文prompt-zh.md。V8原包保留。 |
| EXP003 V8 skill-locator12m | 官方 code-locator skill + 命名 Python 脚本；主提示词只留用户正文，用户批准修正第一步执行入口 | 未本地模型评测；33项预检通过，含21项核心回归组；真实ADK编译/官方技能执行器本地WSL冒烟通过；云端ZIP逐字节一致 | 无分数（提交58348309） | 已结束，超时失败 | 2026-11-14 23:55:21（Asia/Shanghai）提交；Kernel laicxm/exp003-v8-skill-locator-12m v1，ID145025348，CPU打包COMPLETE。只修改原包agent.yaml和prompts/system.md，新增SKILL.md和locate_code.py；其他五文件逐字节保留，31B/子代理/12分钟/采样不变。40工具/100轮/600秒命令；ZIP9文件/7628字节，SHA256 263c72271d512d812aec04fbcadbd5eb6a33caf910f0f4f6dc07bb87e2097cfc。官方编译测试的业务工具为未执行占位，未本地全量Docker任务或评分verifier；受理不等于隐藏运行成功。23:55:36 API确认ref和PENDING；提交前无pending且允许1次，只调用一次代码提交接口。证据 remote-verification.json、submission-attempt-2026-11-14.json、submission-status-2026-11-14.json；完整中文及其他证据在该版本outputs/。V7保留；周报见docs/Idea_Research/weekly-2026-11-14.md。 2026-11-15 API确认COMPLETE、公榜为空、错误为exceeded the allowed runtime；此前PENDING为历史受理状态。结果证据scoring-result-2026-11-15.json，不能从API定位隐藏逐题耗时。 |
| EXP003 V7 fixed-triage12m 用户改稿 | 仅替换主代理英文提示词前半段，拼接原定位说明与不变命令；对应用户完整中文稿 | 未模型评测；包/缓存schema检查通过，6项异常变更拒绝 | 未提交 | 本地候选已更新 | 2026-11-14：主提示词7611字节；ZIP7文件/7299字节，SHA256 b0bb6dff59c14cbd48136189bd976b5fb3adeb2671f95cf30f5209efe00399cd；包内其余六文件、定位脚本、31B/子代理/12分钟及其他预算不变。历史原包及检查保留在outputs/*before-user-rewrite-2026-11-14*；新中文稿、diff和preflight均在该outputs目录。未完整官方verifier、未模型评测、推送或评分，未证明行为/时间收益。 |
| EXP003 V7 fixed-triage12m（11月13日原版） | V7精简提示词10分钟包仅改每题时间10→12分钟 | 未模型评测；包/缓存官方目录与schema检查通过，4项越界变更拒绝 | 未提交 | 本地包已准备，交用户手动提交 | 2026-11-13；保留原10分钟包，提示词和其余6文件逐字节一致。31B、分析子代理、40工具/100轮/600秒命令及采样不变。ZIP6148字节，SHA256 `3c017d91adc14a90bac7ab7934607a8d4865162dbb9f57cf4016d8ad883980aa`。未完整ADK编译/官方verifier/评分，不能由包检查推断总运行时间。文件与证据位于`EXP003/v7-fixed-triage12m/`。 | 原12分钟归档及检查记录现备份于 outputs/*before-user-rewrite-2026-11-14*，当前同目录包已按下方用户新提示词更新。
| EXP003 V7 fixed-triage10m | 固定定位脚本和三个图工具；主代理粗筛、一次子代理、复核修复；中文指令压缩为300字符 | 未模型评测；Linux29项通过、15项异常包拒绝、缓存官方schema和定位冒烟通过 | 未提交 | 本地候选已准备 | 2026-11-13本轮只精简英文主提示词，保留脚本命令及其余六文件和预算。中文正文300字符，不含3971字符脚本载荷；英文正文1154字符，全文5125字节。ZIP6146字节，SHA256 `35b393333df836ac7d0088f8b2d30065b8de97b66ff8bfc2a76934414221f9a4`。旧英文提示词留档于prompt-before-300.md；未完整ADK编译、模型评测、官方verifier、推送或评分。短指令的行为与性能尚未验证。 |
| EXP003 V6 efficient10m | 原0.17/0.15 V2，仅追加主/子代理效率提示词：少旁白、有界读取、复用发现、避免无收益循环、五字段分析报告 | 未运行模型评测；官方缓存YAML/schema、包一致性及17项异常拒绝检查通过 | 未提交 | 本地候选已准备 | 2026-11-13用户确认。保留31B、主代理前置粗筛、一次只读分析代理及父代理复核；10分钟/40工具/100轮/600秒命令，根输出16384/thinking4096、子输出4096/thinking1024；五个YAML逐字节不变，原提示词全文保留为前缀。7文件ZIP4377字节，SHA256 `7cdffc07be69102c51db3ef397fe071679e98f44e0cb00fdf1272da8c7c165e5`。源码/包位于`EXP003/v6-efficient10m/`，差异与检查见`outputs/changes.diff`、`outputs/preflight.json`。未推送Kaggle、未完整编译ADK、未跑官方verifier，无token/时间收益或新榜分。 |
| EXP003 V5 single-agent 12m | 基于最新57887168移除子代理与报告复筛；主代理粗筛后直接自行修复/自测/提交；保留保守范围约束 | 未运行本地模型评测；本地包审计及10项异常拒绝测试、远端源码/ZIP/CRC检查均通过 | 0.13（提交57949541） | COMPLETE，无错误 | 2026-11-12 API确认公榜0.13，错误为空；不能从单次分数证明子代理必要或compaction致降分，无隐藏逐题轨迹。结果证据：EXP003/v5-single-agent12m/outputs/scoring-result-2026-11-12.json。历史提交：2026-11-03 21:37:36（Asia/Shanghai）；Kernel laicxm/exp003-v5-single-agent-12m v1，ID142524265。仅改agent.yaml和prompts/system.md，删除3个子代理文件；eval_config和root sampling逐字节保留：12分钟/28工具/240秒/80轮/8192输出/thinking4096，31B、温度0.2/top_p0.95、9官方工具不变。4文件ZIP2336字节，本地云端逐字节一致，SHA256 80ab43f434f82d6d38a4c731a13b629eacedc5965eb421ef3f2c0f7b00f7a768。历史证据：EXP003/v5-single-agent12m/outputs/submission-attempt-2026-11-03.json、remote-verification.json、preflight.json、changes.diff。 |
| EXP003 V2 BudgetFit 12m | 保留0.17/0.15 V2的主代理前置粗筛与只读分析子代理；28工具/240秒命令/80轮/8192根输出，每题12分钟 | 未运行本地模型评测；包一致性与7项非法输入拒绝测试通过，云端7文件/源码/CRC验证通过 | 无分数（提交57887168） | 已结束，超时失败 | 2026-11-02 08:00:15（Asia/Shanghai）通过create_code_submission成功提交；Kernel laicxm/exp003-v2-budgetfit-12m v1，ID142128286。提交前57843709已COMPLETE、0.17、无错误，其归档本轮未审计；每日额度允许1次。本轮只使用11月1日验证的同一远端包，3722字节，SHA256 029b9a919139c18a88a6f5014fc81031f0c405fc90aa73d6cb770cd59f04e153。相对原V2只改eval_config.yaml和configs/sampling.yaml，其余5文件逐字节不变；根thinking4096、子输出4096/thinking1024、31B与采样保留。11月1日因pending限制被拒的原始证据保留；此次响应ref与提交列表均确认57887168 PENDING，尚无新分数。证据：EXP003/v2-budgetfit12m/outputs/submission-attempt-2026-11-02.json、remote-verification.json、preflight.json。 2026-11-03 API确认COMPLETE但public_score为空，错误为Your submission notebook exceeded the allowed runtime；这是整次隐藏评测超时，不是成功评分或0分。核对证据：EXP003/v5-single-agent12m/outputs/baseline-status.json。 |
| EXP008 31B V2 public triage | EXP003 v2 只读筛选129条公开任务；主代理先粗筛、子代理分析后主代理复核 | 非通过率：81题明确分类，EASY29（35.8%）/HARD52（64.2%） | 不提交 | Kernel COMPLETE；PARTIAL_TIME_GUARD，部分完成 | 2026-10-31核对：已处理103/129，另UNKNOWN15（10题十分钟超时、5题40工具耗尽），ERROR7均为32k上下文超限；剩26题均Rich未处理。脚本总耗时38336秒（10小时38分56秒），由安全护栏主动退出。HARD中24题主代理阶段过滤、28题分析后过滤。103条workspace_unchanged均true；CSV/JSONL/summary/云端最终日志逐题标签核对一致，配置/任务指纹一致。另有6条在标签保存后终结回复阶段出现错误，保留已保存的分类；不计入未分类ERROR7。根/子31B、10分钟/40工具/100turns、采样与子代理提示词保持V2，仅改只读工具与分类终结。证据：`EXP008/outputs/distribution-v1.json`、`distribution-v1.md`、`run-v1-final/exp008/classifications.csv`、`stats-v1/exp008/summary.json`。无修复/测试/榜分，不代表E4B解题能力。 |
| EXP009 Qwen 29 EASY trajectories | 使用 `Qwen/Qwen3.8-27B` API 为 EXP008 的29个 EASY候选生成可续传工具轨迹；不训练、不提交榜单 | 0/29 completed; 2 partial teacher traces; 0 patches; official verification not run | 不提交 | v5 Kernel COMPLETE, batch STOPPED early; generation failed | 2026-11-01 FINAL: task loop 14:13:50-14:19:19 Asia/Shanghai (~5m29s). 3 records / 29 selected: fastapi_15588 (162.31s, 7 calls) and fastapi_14964 (146.37s, 2 calls) hit API read timeouts (90s request timeout); requests_7315 failed snapshot link extraction at ./tests/certs/mtls/client/ca before any teacher call, triggering batch_stop=true. 26 tasks unattempted; all patches empty; no successful SFT examples; no balance/quota error observed. Raw records preserved, no rerun/training launched. Evidence: EXP009/outputs/results-v5.json, v5-cloud-final.log, run-v5/exp009/run_state.json and trajectories.raw.jsonl. Audit passed: JSON, unique expected task IDs, tool cap, state count, empty patches, no plaintext key pattern. Historical startup/failure notes follow: v5成功启动核验：北京时间2026-11-01 14:13:50读取凭据成功（source=private_dataset），29题全部进入待处理队列；14:14:23首题fastapi_15588收到真实Qwen响应，含2个工具调用。当前不代表29题全部完成或修复成功。证据：`EXP009/outputs/v5-startup-evidence.json`、`v5-live-startup.jsonl`、`remote-v5-source-check.json`。 2026-11-01：按用户提供密钥接通私有凭据Dataset `laicxm/exp009-siliconflow-credentials`，API核实ready且isPrivate=true；密钥验证HTTP200且账号列出Qwen/Qwen3.8-27B，未写入源码/内核metadata/输出日志，本地临时明文文件已清理。v5运行时读取私有输入；任务集合与600秒/28工具/240秒命令/100turns预算不变，11项本地测试通过。证据：`EXP009/outputs/credential-private-check.json`、`preflight-v5.log`。 v4于北京时间2026-11-01 14:05启动，14:05:16确认api_key_available=False，后台仍返回该Kernel ID无SILICONFLOW_API_KEY；此为用户报告已保存后新启动的运行，并非旧日志。API调用0次、轨迹0条。证据：`EXP009/outputs/v4-startup-evidence.json`、`v4-cloud-log.txt`。具体关联/保存版本原因未确认。 Kernel `laicxm/exp009-qwen-29-easy-trajectory-generation`，ID `142057014`。用户确认附加后重推，云端仍返回 `No user secrets exist for kernel id 142057014 and label SILICONFLOW_API_KEY`，具体关联/版本原因未确认。v3保留600秒/28工具/单命令240秒/100 turns、16,384输出和90秒请求超时；修复同一响应多工具绕过28次上限、以剩余时间限制请求/命令等待、显式CLI默认29题/exp009目录、无submit不得计completed；缺密钥在解包前退出，不伪造轨迹。9项本地mock/契约检查通过；远端源码与本地一致。证据：`EXP009/outputs/v3-startup-evidence.json`、`v3-cloud-log.txt`、`preflight-v3.log`、`remote-v3-source-check.json`。需要在该Kernel编辑页确认Secret并Save Version→Save & Run All；成功轨迹后续须官方verifier确认。 |
| EXP009 Terra teacher | User-authorized teacher switch to gpt-6.1-terra at api.schyler.top; same 29 EASY tasks, prompt, tools and budgets | Not run; 17 offline Terra checks + 11 baseline checks passed; official verification not run | No submission | Prepared; API_BLOCKED; cloud batch not launched | 2026-11-01: authenticated /v1/models lists gpt-6.1-terra; supplied gpt6.1-terra spelling returned 404 model_not_found. Exact-ID Responses probes returned upstream_error 502 and then rate_limit_error 429: all available upstream accounts rate-limited. No teacher completion or live tool round trip obtained. Isolated source at EXP009/terra/kernel; Qwen v5 source hash preserved. 600s/task, 28 calls, 240s/command, 100 turns, 90s/request, 16384 output, temperature 0.2 unchanged; Responses adapter preserves reasoning items/call IDs and records usage. Fixed verified snapshot-link rejection with tarfile data filter; actual official requests_7315 snapshot extracts on Windows; hostile archive tests pass. Private credential Dataset laicxm/exp009-terra-credentials ready and isPrivate=true; temporary local plaintext removed; no key in sources/logs. Evidence: EXP009/outputs/terra-api-probe*.json, terra-credential-private-check.json, terra-snapshot-smoke.json, terra-preflight.log. |
| EXP000-child000 | 旧项目 CNN 图像基线（`csiro-biomass`，与本比赛无关） | - | - | 未验证 | 历史脚手架保留；未在 Gemma 4 Developer Agent 上运行，不得据此提出结论 |
| EXP001 | 原生 `gemma-4-31b-it-qat-w4a16-ct`；仅官方工具和最小 system prompt；无 sub-agent、skills、LoRA | - | 0.06 | 已完成 | 提交编号 `56767507`；状态 `COMPLETE`；Kernel `laicxm/gemma-4-native-31b-prompt-only-baseline` v3；提交时间 2026-10-02；公开 API 未返回运行时、完成任务数或逐题结果 |
| EXP002 | 在 EXP001 上增加一个只读代码分析 AgentTool；根 Agent 负责修改和验证；无 skills、LoRA；每任务 5 分钟 | 未运行（按用户要求跳过 Notebook 验证） | v1: 0.08；v2: 0.13 | v1、v2 均已完成 | 2026-10-12 API 核对 `56928299` 为 `COMPLETE`、0.08，修复版 `56985311` 为 `COMPLETE`、0.13；对应 Kernel `laicxm/gemma-4-31b-code-analyzer-agenttool` v1/v2；v2 将 analyzer 配置移到根目录，include 路径无 `..`；远端 zip 2789 字节，完整性和路径审计通过；API 未提供评测耗时和逐题完成数 |
| EXP003 | EXP002 + EASY/HARD 筛选，每题 10 分钟；v2 只收紧主提示词为单文件局部修复，提前跳过明显难题 | 本地模型评测未运行 | v1: 无分数；v2: 0.17；同包复提: 0.15 | v1 超时；v2 两次成功评分 | v1 `57092154` 明确运行超时；v2 `57472660` 未处理异常，无分数。相同 v2 包提交 `57504935` 得 0.17；2026-10-25 再提交为 `57634655` 得 0.15。下载归档与 v2 SHA256 相同，确认仍是“主代理先粗筛，再调用子代理分析”的流程。v2 保留 31B 只读分析 sub-agent、10 分钟/40 次工具调用/100 turns、原采样，无 skills/LoRA。不同评分的原因、隐藏评测耗时和逐题完成数不可见。证据：`EXP003/outputs/v2/scoring-result-runtime-check-2026-10-23.json`、`EXP003/outputs/submission-57634655/submission-recheck-2026-10-27.json`；失败诊断保留 |
| EXP003 v3-12m | 子 Agent 先调查、主 Agent 根据报告筛选；每题 12 分钟 | 未运行模型评测 | 无分数 | 超时 | 提交 `57547261`，Kernel v3；2026-10-24 API 确认 `COMPLETE`，错误为 Notebook 超过允许运行时长。远端包检查通过，但隐藏评测超过总时限。证据：`EXP/EXP003/outputs/v3/submission-detail-2026-10-24.json` |
| EXP003 v3-retry10m | 保留 v3 analyzer-first 分工，仅恢复每题 10 分钟 | 未运行模型评测 | 无分数 | 超时 | 提交 `57579639`，2026-10-24 10:26（Asia/Shanghai），Kernel v4；2026-10-25 API 确认 `COMPLETE`、公榜分数缺失，错误为 Notebook 超过允许运行时长。单命令 600 秒、40 次调用、100 turns，31B、严格筛选和采样不变，无 skills/LoRA。此前远端 ZIP 与 12 项本地检查通过，只证明打包一致性。结果证据：`EXP/EXP003/outputs/v3-retry10m/submission-detail-2026-10-25.json`。 |
| EXP003 V4 | 子代理先无工具题面快筛，失败仅回 `跳过`；通过后再调查并给报告，主代理依回复退出或修复 | 未运行模型评测 | 0.10 | 已完成 | 2026-10-27 在 `EXP/EXP003/v4/` 独立准备；相对 v3 十分钟版仅修改两份英文提示词并同步 Kernel 内嵌内容，保留 10 分钟/40 次调用/100 turns、单命令 600 秒、31B、采样和工具，无 skills/LoRA。本地 32 项静态与打包检查通过；Kernel v5 完成并提交 `57694586`，API 核对为 `COMPLETE`、公榜 0.10。相较主代理先粗筛的 EXP003 v2（0.17），当前结果支持先由主代理粗筛更合适；评分重复性仍未充分验证。远端 ZIP 4800 字节，SHA256 `a41bae4b2844f459c541962ca85feecc3b62387b0e8fd35515b826499ceb5ded`。证据：`EXP/EXP003/v4/outputs/preflight-2026-10-27.json`、`EXP/EXP003/v4/outputs/submission-57694586.json`。 |
| EXP004 E2B LoRA pilot | 用外部 curated SWE agent 轨迹对 E2B 做 rank-16 SFT LoRA；不使用官方 129 个公开任务的参考 patch 训练 | 未跑比赛 CV；5 个留出窗口 loss 2.094126 → 1.283671 | 未提交评分 | v1-v6 失败；训练 v7 与 CPU 打包 v1 均 COMPLETE；候选包已验证，未评分 | 2026-10-28 08:56（Asia/Shanghai）完成 600 步；4×L4 分配中仅 CUDA 0 训练，峰值张量显存 12.641 GiB；训练及最终检查 1288.6 秒，总脚本 1658.5 秒。4472832 个 LoRA 参数，35 层语言模型 q/o，140 个 F32 张量；g4kit PEFT 名称/形状/覆盖检查及下载后权重有限性检查通过；canary logit delta 12.78125；adapter 17912152 字节，SHA256 b4118d24808dcf8a6c713590f7377d726bc044fe1d66adbe6544026ed92bf9b0。训练 CPU 4 项、打包前置 CPU 4 项测试通过；train 86 / valid 5，所选 128 条轨迹的 118 个仓库与官方 4 个开发仓库无交集。CPU 打包 v1 的官方目录/schema/生成约束、adapter 发现/rank、单模型声明检查通过；下载后 CRC、6 文件清单、文件哈希、训练产物及模板一致性通过。候选 submission.zip 为 16548215 字节，SHA256 ca520618b0f449ea397b60628220c61af48d7159d9d0334c1c1f3cde4f662380。首次报告下载遇 502 HTML，被 JSON 检查拦截后定向重下成功。验证 loss 不是解题通过率；未跑完整编译、公开任务推理或官方评分。证据：EXP004/outputs/kernel-v7/exp004-metrics.json、artifact-validation.json；outputs/package-v1/package-validation.json、local-validation.json。 |
| EXP005 Qwen public trajectories | Kaggle Notebook 挂载公开任务，调用 `SiliconFlow Qwen/Qwen3.8-27B`，通过受限代码工具生成轨迹，后续用官方公开验证筛选 SFT 样本 | 未运行 | 未运行 | 进行中 | 骨架位于 `EXP/EXP005/`；CPU 预检读取 129 条任务和 4 个仓库，工具隔离冒烟通过。账号级探针确认精确模型支持 OpenAI `tools/tool_calls`。v2-v6 因 Kaggle Secret 服务地址问题在首题前停止；v7 已确认 Secret 成功读取，首题实际完成 49 次工具调用后因 API 读取超时中断，未产生提交 patch，耗时约 19 分钟。v8/v9 的 5 分钟、24 次调用配置只是 API 成本冒烟配置，v9 已由用户手动停止，不能视为 0.17/0.15 对照。当前代码已恢复 EXP003 v2 的 600 秒/40 次工具调用/100 turns/16384 输出上限，保留前 10 题成本试跑；由于 Qwen 无官方 analyzer tool，主代理第二阶段自行执行原 analyzer 的只读分析流程，再作 EASY/HARD 决策。v10 已于 2026-10-28 推送并完成。下载的 `run_state.json` 为 `complete`，`completed_count=1`；`trajectories.raw.jsonl` 共 10 条：1 条完整，模型分析后判 HARD 并调用 `submit_patch` 放弃；其余 9 条均因 `API transport/JSON stop: TimeoutError: The read operation timed out` 中断。故目前只能确认筛选结果为 HARD 1/1（100%），不能把 9 条超时记录算作 EASY/HARD；轨迹记录总数 10，完整轨迹 1。2026-10-29 新建 `EXP/EXP005/gemini_workspace/` 作为 Antigravity 工作区，实际教师模型为 Claude Opus 4.6：生成不含 `patch`/`test_patch` 的 129 条任务清单（127 个 base commit），准备脚本按任务隔离仓库，并用 `trajectory_draft.json` + `finalize_task.py` 落盘可观察动作轨迹。首个 FastAPI 任务已按清单 base commit 精确准备；旧快照因 commit 不匹配被拒绝，改用 GitHub partial clone；终结脚本的空 diff、非法 `test_patch` 字段拒绝路径均通过。证据：`EXP/EXP005/outputs/kernel-output-v10/exp005/run_state.json`、`trajectories.raw.jsonl`、`EXP/EXP005/gemini_workspace/`。 |
| EXP006 Qwen External A+B E4B LoRA R2 v8 | Qwen-only External A+B；E4B 全语言 q/k/v/o/gate/up/down LoRA；时间护栏和可恢复 checkpoint | 未完成验证；initial validation loss 0.530670，last train loss 0.329523 | 未提交评分 | 部分训练成功 | 4x L4；372 updates，cursor 1,488/8,720（17.06%），10.501 小时后 `PARTIAL_TIME_GUARD`。adapter 139,602,808 字节、516 tensors、全 finite；trainer checkpoint 279,490,118 字节。未完成全量训练、final validation、公开任务推理或官方评分。证据：`EXP/EXP006/outputs/gpu-r2-v8-output/exp006/checkpoint/progress.json`、`adapter/adapter_model.safetensors`。 |

## EXP006 执行记录（2026-10-29）

| 运行 | CV / LB | 状态与证据 |
|---|---|---|
| 初始 GPU v1 | 未运行 / 未提交 | 数据集 owner 错拼，ERROR，未训练 |
| R2 GPU v1 | 未运行 / 未提交 | `Empty evaluation split: valid=0 heldout=0`，ERROR，未训练；`EXP006/outputs/r2-v1/` |
| CPU preparation v1 | 不适用 / 未提交 | RUNNING；挂载真实 Kit、E4B 和公开任务；`EXP006/outputs/prepare-live.log` |
| 修正版本地预检 | 不等于解题 CV / 未提交 | 6 项通过，真实 85 条结构检查、微型模型 LoRA 反传/保存/重载/恢复和错误配方拒绝；`EXP006/outputs/preflight-resume.log` |
| CPU preparation R4 v1 | 不适用 / 未提交 | 堆栈确认逐 token 调用 tokenizer.__len__ 导致极慢，不是数据渲染或模型训练；`EXP006/outputs/prepare-r4-live.log` |
| CPU preparation R4 v2 | 不适用 / 未提交 | 已缓存词表大小，7 项本地测试通过；进度到 292/743 时，在第二次定时 faulthandler 堆栈转储中 segmentation fault，ERROR，尚无 READY；`EXP006/outputs/prepare-r4-v2-live.log` |
| CPU preparation R4 v3 | 不适用 / 未提交 | 移除已经完成诊断用途的定时 faulthandler，保留词表缓存和逐条进度；已推送，等待 READY。没有改数据、划分或训练参数 |
| GPU R2 v2-v4 | 未运行 / 未提交 | 真实 4×L4 加载成功，但 Gemma4 PLE 跨卡 Accelerate 搬运连续两次在最长序列反传前失败（cuda:0/cuda:1）；未开始 optimizer。下一版改为全模型 cuda:0 正确性预检 |
| GPU R2 v5 | 未运行 / 未提交 | 同卡正确性预检触发真实 16,383 token OOM：22.03 GiB L4 还差 640 MiB；无 optimizer。证据 `outputs/gpu-r2-v5-final.log` |
| GPU R2 v6-v7 | 未运行 / 未提交 | 恢复四卡后仍因 Accelerate 子模块 hooks 搬运方向错误失败；无 optimizer。证据 `outputs/gpu-r2-v6-final.log`、`gpu-r2-v7-final.log` |
| GPU R2 v8 | 部分训练 / 未提交 | 移除递归 Accelerate hooks 并自管跨卡 forward；真实 4×L4 完成长序列反传，完成 372 次 optimizer update，cursor 1,488/8,720（17.06%），10.501 小时后触发 `PARTIAL_TIME_GUARD`。adapter 与 trainer checkpoint 均存在且通过有限值检查；未完成全量训练或 final validation。 |

## 失败的尝试（防重复）

- EXP004 v1：误用 31B 模板 SHA256 检查 E2B 模板，报 `Unexpected Gemma chat template fingerprint`。已从 E2B v4/v5 实际日志确认正确指纹为 `33204f1acb5bd0002713e16a593847f24ceeafe711ed88bda2a352dc996a3373`。
- EXP004 v2：Kaggle 只上传主脚本，旁置 `tools.json` 未打包，报 `FileNotFoundError: /kaggle/src/tools.json`；已改为脚本内嵌工具声明及 system prompt。
- EXP004 v3：泛化的 q/o 目标误匹配视觉塔的 `Gemma4ClippableLinear`，PEFT 不支持该包装类。v4/v5 改成 `.linear` 的修复方向不正确：语言模型 q/o 原本就是普通 Linear，这样反而选中了视觉分支。v6 使用显式 vision/audio 排除并断言完整的语言模型 q/o 目标集合；微型多模态模型已复现旧错并通过修复后的反向传播和保存/重载。
- EXP004 v4：前 128 条轨迹、2% instance-ID 哈希分桶在渲染后未产生可训练验证窗口（`train.jsonl` 91 行，`valid.jsonl` 空），于模型加载前报 `No trainable windows were produced`。不是简单向下取整导致；v5 提高到 10% 后得到 train 86 / valid 5。
- EXP004 v5：运行约 383 秒后 `ERROR`，在 `get_peft_model` 中报 `Found an incompatible version of torchao. Found version 0.10.0, but only versions above 0.16.0 are supported`，尚未开始 optimizer 更新或导出 adapter。v6 仅从隔离的 Kaggle 内核移除 BF16 训练不使用的 torchao，不更换 PyTorch 或新增量化训练。日志保存在 `EXP/EXP004/outputs/kernel-v1` 至 `kernel-v5`；截至修复前，实时 GPU 配额为已用 0.89h、剩余 29.11h。
- EXP004 v6：运行约 400 秒后 `ERROR`；语言模型 LoRA 已正确挂载（4,472,832 / 5,108,770,336 个参数可训练），在初始验证 loss 的交叉熵阶段 CUDA OOM，额外申请 1.90 GiB，日志报告设备总显存 14.56 GiB。虽远端元数据为 NvidiaL4，实际硬件型号当时未打印，不能据此声称使用了 L4；具体分配原因待 v7 验证。v7 使用硬件预检、官方入门内核的 competition_sources 绑定、明确 accelerator/timeout CLI 标志，并通过只投影有监督位置降低显存；CPU loss/梯度等价测试通过。无 adapter，无比赛分数。证据：`EXP004/outputs/kernel-v6/exp004-gemma-e2b-lora-pilot.log`、`outputs/preflight-v7.log`。截至重跑前 GPU 配额已用 1.00h、剩余 29.00h。
- EXP004 v7 推送前置条件：联网 + competition_sources + L4 被 API 以 HTTP 400 / FAILED_PRECONDITION 拒绝，原文 `Internet cannot be enabled for this competition with the current accelerator.`，未创建该版本，不能记作模型评分失败。改为先在无 GPU 的 CPU 内核 `laicxm/exp004-e2b-lora-offline-dependencies` v1 准备依赖（COMPLETE，33 个 wheel，导出哈希逐一核对）；再将训练内核改为官方入门镜像、绑定比赛、禁网、挂载依赖输出，成功推送训练 v7 并在日志确认真正的 4×L4。参数未调整，待实际训练和 adapter 导出结果。

- EXP002 v1：此前观察到 `ERROR` 和通用的 `A system error...`；当时本地审计把 `!include ../...` 视为疑点并在 v2 调整。2026-10-10 API 已返回该提交 `COMPLETE`、0.08，因此不能继续将 v1 记作最终失败，先前的解析失败归因未获服务端细节证实。
- EXP003：2026-10-10 提交请求因队伍已有 1 个待评分提交被拒绝，属于提交前置条件阻塞，不能记作模型评测失败或 0 分；2026-10-12 阻塞解除后已成功提交同一 Kernel v1。
- EXP003 v1：2026-10-21 核对 `57092154`，错误为 `Your submission notebook exceeded the allowed runtime...`，无公榜分数。仅凭每题 10 分钟上限和宽松的“路线清楚”筛选未能避免整次超时；无逐题数据，不能精确归因于接受题数。用户授权 v2 只收紧提示词重试，禁止把相同 v1 包再次当作已修复方案提交。

- EXP003 v2：2026-10-21 实时查询 `57472660`，返回 `Your notebook hit an unhandled error while rerunning your code. Note that the hidden dataset can be larger/smaller/different than the public dataset`，无公榜分数。提交详情 API 返回相同错误，episode 接口返回空对象；没有可用于定位的隐藏评测堆栈或逐题结果。Discussion 744807 的官方回复曾将同类错误关联到 2026-10-01 的 GPU outage；这只是历史背景，不能证明本次根因。
- EXP003 v2 重试：用户授权后使用相同的 `submission.zip` 和 Kernel v2 重新提交，提交编号 `57504935`，2026-10-22 09:41（Asia/Shanghai），初始状态为 `PENDING`。2026-10-23 核对为 `COMPLETE`、0.17、无错误。本次没有修改 Agent 配置，说明该归档能够正常评分，但不能据此确定上次异常的具体原因。

## 2026-10-12 结果解读

- 公榜 0.13 对应 EXP002 v2（5 分钟、无 EASY/HARD 筛选），不是 EXP003。API 快照已保存至 `EXP003/outputs/submissions-2026-10-12.json`。
- EXP002 v2 比 v1 高 0.05、比 EXP001 高 0.07；目前不能把差异归因于增加时间预算，因为两次 EXP002 都是 5 分钟。
- 对 EXP001/EXP002，`COMPLETE`、非空分数和无错误共同确认评分成功；单独 `COMPLETE` 只表示处理结束。API 不含 agent 评测耗时或逐题完成数，无法确认任务完成数或距离 12 小时上限的余量。
- EXP003 同时改动筛选策略和时间预算，未来得分只能先作为组合方案效果，不能单独证明 10 分钟预算的贡献。

## 2026-10-23 重试结果与运行时间核对

- 实时提交详情确认 `57504935` 为 `COMPLETE`、公榜 0.17、`error_description` 为空；当前最佳由 EXP002 v2 的 0.13 更新为 EXP003 v2 的 0.17。
- 从本次提交下载的包为 3722 字节、7 个文件，CRC 检查通过，SHA256 与此前 v2 完全一致。提交详情中的 `totalBytes: 77454` 与实际下载包大小不同，不能把该元数据字段解释为日志或任务数。
- 提交详情无评测开始、结束或时长字段；episode 接口返回 `{}`；下载接口仅返回原 Agent 包。公开 Kernel 为 CPU 打包脚本，其日志最后事件时间 `7.16625424` 秒不代表隐藏评测耗时。无法确认本次运行了几小时、完成了多少题或离 12 小时上限还有多少余量。
- 0.17 比 EXP002 v2 高 0.04，反映十分钟预算和严格筛选的组合效果，不能单独归因于其中一项。社区所说的“不加 LoRA 上限 0.18”不是已证实的能力上限。
- 查询证据保存在 `EXP003/outputs/v2/scoring-result-runtime-check-2026-10-23.json`。本轮没有修改 Agent 配置或新增提交。

## 2026-10-24 十分钟重试

- Kaggle API 确认 12 分钟提交 `57547261` 因超过允许运行时长失败，无分数。
- 按用户要求将每题预算恢复为 10 分钟，保留 v3 analyzer-first 分工。Kernel v4 远端 ZIP 与本地 7 个声明文件一致，CRC/路径/hash 检查通过；提交 `57579639` 于 2026-10-24 10:26（Asia/Shanghai）提交，初始状态 `PENDING`。
- 本次评分同时包含 analyzer-first 分工调整及从 12 分钟改为 10 分钟的效果，无法单独归因。10 分钟预算仍不保证总评测时间低于 12 小时。

## 2026-10-25 十分钟重试超时确认

- 实时提交详情确认 `57579639` 为 `COMPLETE`，没有公榜分数，错误原文：`Your submission notebook exceeded the allowed runtime. Review the competition's Code Requirements page for the time limits. Note that the hidden dataset can be larger/smaller/different than the public dataset.`。应记为超时失败，无分数，不能记作成功评分或模型得分为 0。
- 对照查询确认 `57547261` 同样超时；`57504935` 仍为 `COMPLETE`、0.17、无错误。当前最佳归档仍是 v2，没有修改或覆盖该包。
- v2 与 v3 十分钟版的每题上限相同；v3 改为每题先调用子代理调查，v2 可以先跳过明显难题。因此，额外耗时可能来自被跳过任务的调查，也可能来自接受题数、实际解题耗时等变化；此次结果没有逐题数据可区分这些因素，不能确认“留下的题更多”或“0.17 版本已接近 12 小时”。移除主代理前置步骤是否节省总耗时尚未得到验证。
- episode 接口仍返回 `{}`，不能解释为没有执行任务；未取得精确隐藏评测用时或逐题日志。API 快照保存于 `EXP/EXP003/outputs/v3-retry10m/`：`submission-detail-2026-10-25.json`、`comparison-57547261-2026-10-25.json`、`comparison-57504935-2026-10-25.json` 和 `submission-episodes-2026-10-25.json`。新快照按 UTC 正确换算提交时间。
- 本轮仅查询与回填结果，未修改 Agent 提交配置、运行模型评测或新增提交。

## 2026-10-27 v2 同包复提得分核对

- Kaggle 提交 `57634655` 于 2026-10-25 23:25（Asia/Shanghai）完成，公榜 0.15，无错误。
- 从 Kaggle 下载该提交的原始 `submission.zip`，大小 3722 字节，CRC 检查通过，SHA256 为 `5872220caee51d7c4de969f83453b9173221c247858f3e7f2516e6809350087c`；与已得 0.17 的提交 `57504935` 归档逐字节一致。该提交确定使用 EXP003 v2。
- v2 的实际流程为：主代理先阅读题目并跳过明显 HARD 项；其余题目先定位相关实现，再调用一次只读代码分析子代理，随后由主代理复核证据并作 EASY/HARD 决定。它不是 v3 的“第一步就对每道题调用子代理，再由主代理筛选”。
- 同一归档两次分别得到 0.17 和 0.15；API 未给逐题结果或评分随机性说明，暂不能确认差异原因。不能把这次 0.15 解释为使用了 v3 子代理先分析方案。
- 证据与下载归档：`EXP/EXP003/outputs/submission-57634655/submission-recheck-2026-10-27.json`、`EXP/EXP003/outputs/submission-57634655/submission.zip`。本轮仅核对提交包并更新记录，未改 Agent 配置或新增提交。

## 下一步候选

- EXP003 v2 重试 `57504935` 已正常出分 0.17；相同归档一次异常、一次成功，支持上次故障并非稳定复现，但没有后台堆栈，仍不能确认是基础设施问题。
- 2026-10-21 提交前抓取已完成，详见 [本周周报](../docs/Idea_Research/weekly-2026-10-21.md)。当前只执行用户要求的筛选变更；新公开小模型结果、单 agent 对照和输出上限候选均未混入本轮。
- 2026-10-12 完成本周开源抓取，详见 [周报](../docs/Idea_Research/weekly-2026-10-12.md)：公榜最高 0.24；本轮找到参数和公开复用成绩说明的主要路线为 Budget-Fit 0.18，未自行复现。未创建新实验或修改 EXP003。
- 出分后优先考虑独立候选：仅将主 agent 输出上限从 16384 降至 8192；随后单独增加精确题目要求和功能注册检查；最后再对照单 agent。已查本表，无对应失败记录，均尚未创建或运行。
| EXP007 E4B triage reproduction | EXP003 v2（0.17）原样迁移；根代理和只读 analyzer 均替换为 E4B；10 分钟/40 次调用/100 turns；无 LoRA、skills | 未运行本地模型评测 | 待评分（提交 `57774779`） | 已提交，PENDING | 本地 7 文件包检查通过；提交包 3,760 字节，SHA256 `bd599b9dffc66c583aa9e86018a3ade35c23a751138a68c8267b4f670575fbda`。



## 2026-11-18: fastapi_14448 single-task data for 31B
- Output: EXP/EXP005/reconstructed/fastapi_14448/20261118-152056; one task, 9 assistant-turn examples; train.candidate.jsonl.
- Candidate only: local acceptance has not passed. Source preserved. No training, native 31B tokenization, full official harness, Kaggle submission, CV or LB result.


## 2026-11-18: fastapi_14448 single-task data for 31B
- Output: EXP/EXP005/reconstructed/fastapi_14448/20261118-160344; one task, 9 assistant-turn examples; train.jsonl.
- Local fail-to-pass acceptance passed. Source preserved. No training, native 31B tokenization, full official harness, Kaggle submission, CV or LB result.


## 2026-11-18：EXP010 31B 单题五轮 LoRA（用户授权云端执行）
- 1题/9个逐回合样本；目标Gemma31B，5 epochs/预期45更新，4×L4，rank8/alpha4，全部语言投影LoRA。仅Kaggle执行GPU工作，不提交榜单评分。
- 数据已通过本地公开测试：基线28项失败8项，补丁后28项全通过；22项既有针对性检查通过。7项CPU数据/遮罩测试通过。
- CPU预检v1（laicxm/exp010-31b-data-preflight）发现真实31B模板前缀边界不匹配；v2已推送定位。尚未启动GPU训练，无训练结果/CV/LB；证据保存在EXP/EXP010/outputs。

- EXP010进展：31B原生模板空thought前缀差异已修复；云端CPU预检v3 COMPLETE，9条样本、最长7417 tokens、目标2102 tokens、零截断。7项CPU检查复跑通过。正式4×L4五轮训练已推送，返回信息保存在EXP010/outputs/training-push-v1.json；尚未将推送成功记为训练完成。

- EXP010正式训练内核v1推送成功：laicxm/exp010-31b-one-task-lora-5ep，kernelId145754204；回查状态RUNNING。已核对上传载荷与源码一致，1题9样本、5轮、预期45更新、声明NvidiaL4。尚无完成训练或适配器结果；不把排队/运行状态视为反向传播成功。

- EXP010最终诊断（2026-11-18）：上述RUNNING已结束为ERROR；模型加载后的Accelerate分发阶段GPU0 OOM，尚未进入训练。根级device_map空字符串→0触发递归放置，导致权重向GPU0汇聚；四张L4已真实分配。详见表中v1失败记录和EXP010/outputs/failure-diagnosis-20261118-171855/diagnosis.md。未修改训练代码、未重新推送。

- EXP010 v2恢复（2026-11-18）：用户授权修复并重推，采用balanced自动分卡和最长样本前后向预检；10项CPU检查通过，数据/训练配置/内核声明未变。API已返回versionNumber=2，远端源码与冻结载荷逐字节一致，18:01:08 Asia/Shanghai状态RUNNING；尚无真实31B前后向通过或训练完成证据。当前证据保存在EXP010/outputs/recovery-v2，旧v1失败证据保留。

- EXP010 v2最终结果（2026-11-18 19:36 Asia/Shanghai核验）：ERROR；MODEL_READY已通过，但最长7417-token样本的smoke.backward在GPU2申请610 MiB时OOM。0次更新、0轮完成，未产生训练后的adapter。四卡加载修复有效，前次RUNNING仅是历史运行快照；真实反向仍未打通。证据EXP010/outputs/training-v2-result/，本次未修改训练代码或启动新运行。

- EXP010 v3修复并重推（2026-11-18）：已完成用户要求的讨论区定向调研，12项CPU检查通过；仅补BF16前向autocast与双极值显存检查，保留FP32适配器/优化器及原数据超参数。kernel laicxm/exp010-31b-one-task-lora-5ep v3，ID145754204，20:56:36 Asia/Shanghai回查RUNNING；上传载荷逐字节一致。尚不视为GPU反向或训练成功，证据EXP010/outputs/recovery-v3/。

- EXP010 v3最终结果（2026-11-18 21:07核验）：ERROR。BF16 autocast未能阻止PEFT在down_proj的LoRA A之前显式将BF16输入复制为FP32；最长样本反向重算仍OOM，0/45更新，无adapter。v4准备使用官方disable_input_dtype_casting上下文覆盖forward和backward，避免checkpoint重算时恢复旧行为。

- EXP010 v4（2026-11-18 21:34核验）：官方disable_input_dtype_casting覆盖完整forward与backward，补LoRA A实际输入dtype/重算/梯度一致性和错误恢复回归，13项CPU通过；同一kernel已推送version4，API RUNNING，远端SHA256 a87f2b62b282df00c1ba4dc2438b5404ef48f1b771fe7e7757cb8110890f3334与本地一致。原数据/配置/硬件声明字节不变；云端最终结果待回查。

- EXP010 v4最终结果：2026-11-18 21:43:37 API ERROR。模型加载通过，第一次最长样本反向出现CUDA unspecified launch failure（日志约601秒），0/45更新、无adapter。不得把13项CPU通过或历史RUNNING记作训练成功。v5开启同步CUDA诊断以定位实际算子。

- EXP010 v5最终云端验证：最长样本与最多目标token样本反向均通过，并完成2次真实更新。随后GPU2申请306 MiB OOM，保留未分配1.54 GiB；尚未保存adapter，不能称训练完成。下一版仅启用PyTorch可扩展分配段以处理不同长度样本的分配碎片。

- EXP010 v6最终验收（2026-11-18）：真实Kaggle 4×L4完成5轮45更新、保存和重载。API COMPLETE与results.json、45条loss、5条EPOCH_SAVED和TRAINING_COMPLETE交叉一致；无error.json。两个极值检查通过后仍完整完成训练，未减少上下文、rank、层数或训练量。训练loss下降不等于泛化或比赛收益，本次未提交评分。先前v3/v4/v5错误均保留；本轮结果和后续本地适配器完整性记录在recovery-v6。

- EXP010 v6产物备份边界：完整adapter在Kaggle输出中，云端有限性和重载检查通过；本地已保存日志、结果、配置和SHA记录。大权重代理传输缓慢，已停止可选本地备份并清理未验证的临时/零字节文件，本地尚无完整adapter权重。此操作未影响已完成的GPU训练。


## 2026-11-19：EASY13 SWE训练资料（仅CPU准备）
- 范围：按教师自述起止时间≤15分钟的13题；新增12题85条助手回合，原样复用fastapi_14448的9条，共13题94条。其余16题未加入。目标Gemma31B，本轮未改训练脚本、启动GPU训练或提交评分；CV/LB均无新结果。
- 正式数据：EXP/EXP005/reconstructed/easy13-20261119-100809/train.jsonl；完整任务与轨迹swe_tasks.jsonl；SHA256 12eb24adc95a8156a77df47a3fcab0306e9ea9a8fc58e4ae2d332118b0bc3791。
- 验收：新增12题各自基线失败后补丁通过，共23项公开test_patch相关检查通过；旧题复用28项通过证据。10项CPU数据/失败路径/重放审查检查通过。详见同目录AUDIT.md与audit.json。
- 失败保留：requests_7315首次测试选择为空；两题公开diff需仅修复文件头格式；fastapi_14485基线为真实产品NameError导致的fixture错误。修正后全部纳入通过集，历史candidate和日志保留，正式训练勿使用partial/candidate文件。
- 来源与边界：solution-guided重建、真实本地工具返回，非原始Gemini会话；源文件和原有单题数据hash未变。训练对话冻结后才独立访问test_patch，验收资料不作训练输入。未跑完整官方Linux harness、31B原生多题分词/显存预检或独立留出评估；教师耗时不保证31B易度或十分钟可解。


## 2026-11-19：EXP011 31B EASY13 五轮LoRA（已授权执行）
- 基于EXP010成功v6另存EXP011；13题94个逐回合样本、五轮470更新；只在Kaggle 4×L4训练，不提交比赛评分。旧EXP010不改，未加载旧单题adapter叠加训练。
- 保留balanced四卡17GiB权重预算、BF16前向、覆盖反向重算的禁输入升精度、梯度检查点、监督位置稀疏logits、expandable_segments。多题极值检查修复step重号可能漏测。
- 新增完整adapter/AdamW/RNG/样本游标断点，每5更新及每轮末保存，保留两份；11小时主动PAUSED，恢复目标仍总计5轮470更新。断点文件指纹/原子提交/失败路径和真实CPU LoRA恢复等价性已检查；完整云端恢复仍待真实结果。
- CPU preflight已推送laicxm/exp011-31b-data-preflight v1（kernelId145894431），API COMPLETE；正在拉取实际数据报告核对，尚未启动本轮GPU训练，无训练结果/CV/LB。

- EXP011正式推送（2026-11-19）：CPU preflight v1已回填核验，94条、最长7417 tokens、总目标9010 tokens、零截断；18项独立CPU检查通过。训练kernel laicxm/exp011-31b-easy13-lora-5ep v1，ID145896395，显式NvidiaL4/43200秒推送成功，11:01:16 Asia/Shanghai API RUNNING。远端源码LF文本SHA256 6b81b859a15e222e364d4da1ffc175bc2c71dd34cc2e2be77180081c8eb2555e与冻结载荷一致，并核对回读文件bytes相同。已生成未运行的r1恢复包装；尚无GPU反向通过/训练完成证据，CV/LB无新结果。

- EXP011末次状态回查：2026-11-19T11:09:48.232191+08:00，API RUNNING；恢复包装确认resume_required=True且仍总计5轮。此次尚未取得本轮GPU前后向/最终470更新完成证据，未将RUNNING计为成功训练。


## 2026-11-19：EXP011 五轮训练完成及曲线验收
- 13题/94样本、五轮470更新实际完成；API COMPLETE、results.json COMPLETE、470条TRAIN_UPDATE、5条EPOCH_SAVED和TRAINING_COMPLETE交叉一致；无error.json、暂停/恢复或OOM记录。4×L4，脚本总9391.34秒（2h36m31s，含加载/检查/保存，不含排队）。
- 逐轮按目标token加权训练loss：0.719855、0.330296、0.189785、0.139395、0.106279；首末下降85.24%，末轮较上轮下降23.76%；13题各自平均loss均下降，全部loss有限，94个样本每轮恰好各一次且顺序/数据hash与冻结配置一致。
- 逐卡峰值20.207/20.656/20.829/18.746 GiB；adapter 244980744字节，云端有限性与重载通过，重载差0；云端SHA256 1aba53bc035a37cf0d5c3ec3e39f84de6e4b3c46b9b3d53cb84eaa5dd9d7e562。465/470步完整断点元数据与训练指纹一致，470步adapter hash与最终adapter一致。本地未下载大权重/AdamW状态，不冒称本地hash复验。
- 曲线、结构化验收及分析：EXP/EXP011/outputs/training-v1-result/；CPU分析脚本EXP/EXP011/analyze_training.py。无独立验证集，不把训练loss下降解释为泛化或LB改善；CV/LB无新结果，本轮仅查询/分析，未启动额外训练或提交评分。

## 2026-11-19：EXP012 31B+EXP011 LoRA 留出8题评测（用户授权）
- 范围为教师耗时15–20分钟的8题，与EXP011的13道训练题零交集；仅评测，不再训练、不做无适配器对照、不提交榜单。
- 用户明确取消每题10分钟方案；不设置时间/工具数/模型轮数/命令等待/API等待/输出token预算。保留模型32768上下文、Kaggle12小时平台边界。使用同训练BF16 QAT base、EXP011最终adapter（SHA256 1aba53bc…7e562）、4×L4及原训练主提示词/4工具；不使用EASY/HARD筛选。
- 复用官方安装与快照/工具/独立verify_task验证，使用无轮数上限的直接模型工具循环以避开ADK默认500轮限制。逐事件和逐题保存耗时、模型轮数、所有工具调用（含失败与提交）、补丁、终止原因及验证结果；失败/未完成仍在8题分母中。
- CPU测试与云端启动核验尚在进行；当前无通过率/耗时结果或新LB。文件EXP/EXP012/。
- EXP012 v1已推送并回读源码一致（LF SHA256 a60783c7e57d48c868fb6aec56b4cf329110c064674041394b72ad006470032b）；实际Kaggle slug由标题生成，为laicxm/exp012-31b-lora-heldout-eight-evaluation，kernelId145932600。12项CPU检查通过；本地完整官方运行时检查因缺docker Python包未执行通过，未安装额外本地依赖。
- 云端实际日志已确认官方运行时安装、MODEL_START、MODEL_READY（exp011_easy13 adapter）及首题fastapi_14372 TASK_START；说明31B+LoRA服务已启动并开始8题循环，尚不能记为8题完成或测试通过。首个本地launch guard对不存在slug的403以及后续标题slug变化已修复，只创建了这一个GPU内核，没有重复推送。证据EXP012/outputs/launch-v1/。
- EXP012进度核查（2026-11-19 15:58 Asia/Shanghai）：API RUNNING；实时日志显示4/8已完成，fastapi_14372、fastapi_11194、rich_3718为FAIL，rich_3894为PASS；已开始第5题requests_6592，剩余3题尚无TASK_START。仅阶段结果，不作为最终8题通过率或LB。证据EXP012/outputs/monitor/progress-snapshot.json及live-events.jsonl；日志流空闲断开不代表云端任务终止，本次未停止或修改运行。
- EXP012 v1最终核查（2026-11-19 16:42起拉取）：API COMPLETE，8题全部结束；51个输出文件下载和SHA核对成功，173项结果一致性检查通过。原始CV/公开任务通过率1/8=12.5%，LB未提交；存在验证环境问题，不能把其余7题全部解释为补丁错误，也不能据此归因LoRA收益/损害（无未微调对照）。
- 逐题解题时间/模型轮数/工具调用数：fastapi_14372 542.68s/18/18；fastapi_11194 2116.46s/258/258；rich_3718 329.24s/10/10；rich_3894 127.14s/12/12；requests_6592 227.74s/24/24；fastapi_13207 2090.78s/314/314；requests_6589 97.13s/11/11；fastapi_14297 164.73s/8/8。解题合计5695.91s，655轮/655工具调用，657次模型请求；启动至末题完成6465.31s（1h47m45s，含模型加载/准备，不含排队）。
- 确认通过：rich_3894（42 passed/4 skipped）。明确补丁失败：fastapi_14372仍Depends不可哈希；rich_3718给Console.render传入不支持的style参数，5 failed/8 passed。fastapi_11194/fastapi_13207分别258/314轮后32K上下文溢出，均无编辑/空补丁，合计占解题时间73.86%；不是10分钟预算触发。
- 环境导致3份已提交补丁有效性未定：requests_6592/requests_6589判卷出现httpbin夹具递归依赖（185/187个ERROR），解题自测还导入宿主requests而非仓库；fastapi_14297判卷缺inline_snapshot，收集阶段退出。fastapi_13207最终验证也缺该依赖，但本身已无补丁。原始FAIL保留，不擅自改PASS；本轮未修复环境、重跑模型或重新提交。
- 结果/完整轨迹/补丁/判卷日志保存在EXP012/outputs/final-v1/；CPU审查脚本analyze_evaluation.py生成audit.json、analysis_report.md。优先补全验证依赖、修正Requests源码导入及夹具后CPU复验已保存补丁，暂不依据本次原始比例追加训练轮次或重跑整批GPU；该项为后续建议，尚未执行。

## 2026-11-19：EXP013 历史0.17 V2 + EXP011 LoRA评分（用户授权）
- 从真实EXP003 V2归档开始（SHA256 5872220c…50087c），保留主代理粗筛/只读分析子代理/独立复核流程、两份提示词和全部采样/预算配置；每题10分钟/40工具调用/100轮，命令timeout600秒。没有采用后续V3/V4/V9或EXP012无限预算。
- 仅给主代理和分析子代理各加adapter声明，装入EXP011 v1五轮470更新的最终rank8/alpha4适配器（SHA256 1aba53bc…7e562）；官方31B量化模型别名不变。不再训练，不跑额外公开集对照。
- 5项本地打包保护检查通过（历史归档篡改、模型/adapter声明篡改、缺失/错误权重、额外/改动文件等失败路径）；云端CPU打包v1 COMPLETE，官方格式/两代理schema/采样配置/单模型/适配器发现通过，820个张量有限，归档9文件CRC及逐文件hash通过。提交包226627427字节，解压245009408字节（<3GiB），SHA256 6946720ed7b660d0000502672c912055ea95ca804be413ef58c648dbe2fdddd2；两份提示词/采样/预算字节未变。
- 2026-11-19 22:56:40 Asia/Shanghai已通过API提交评分，submission ref 58565784；kernel laicxm/exp013-v2-31b-exp011-lora v1（ID146014896，scriptVersionId371467151）。上传源码回读相同，提交前再次核对，使用云端submission.zip而非本地重传大权重。提交API已接受，初次列表尚未返回status/score；无本轮CV/LB新结果，不将格式校验或提交接受记为模型后端运行成功。证据EXP013/outputs/。

## 2026-11-20：LoRA与参赛经验周报（研究记录，非新实验）
- 已通过Kaggle API刷新364个主题索引，抓取33帖/143条正文及回复，下载6份Notebook源码；经7897代理完成GitHub搜索并获取7份README。原始快照`.kaggle_tmp/weekly-2026-11-20/`；详见[本轮周报](../docs/Idea_Research/weekly-2026-11-20.md)。
- 重点新增：LoRA零权重对照的服务成本、E4B 1800+次实验复盘、91道可判题的验证信号分析、31B LoRA帖的新回复。作者报告不等于本项目复现，未找到足以支持稳定LoRA净收益的通用配方；未将E4B结论、单次差值或训练loss当31B收益。
- 对照本地文件确认EXP011训练关闭thinking，EXP013保留V2 root4096/analyzer1024且双方挂adapter；记为待验证差异，不确认故障。优先级：沿用已有EXP012 CPU验证环境复验待办；新增候选为固定条件base/zero-LoRA/trained-LoRA服务对照，尚未创建或运行。
- 本轮仅研究/记录，无新CV/LB；未查询EXP013新状态，未改提示词、预算、数据或适配器，未训练、启动GPU或提交评分。旧0.17/0.15及其他实验记录保留；评分修复和排队公告的时点/证据限制见周报。

## 2026-11-23：公开约0.22 Notebook与原始V2对照（研究记录，非新实验）
- 按用户要求通过Kaggle API抓取，保存13份Notebook源码（含1份配套LoRA训练源码）、9个Notebook的11个输出ZIP；小包CRC和文件hash已核对。Bliv字面量FILES与Victor复刻输出的四份文件逐字节一致；Flexonafft与Shape of Doubt的输出ZIP hash相同，复刻不算独立策略证据。
- 对照使用历史得0.17/0.15的真实V2归档，SHA256 5872220c…50087c；未用后来已变成子代理先行的可变工作目录。V2是主代理粗筛+一次只读分析+独立复核，10分钟/40调用/100轮/timeout600，主输出16384、thinking4096，无LoRA。
- 主要公开0.22基线代码为单代理、无LoRA、无skills，常见8分钟/28或40调用/输出8192；核心差异是更早落盘、有界阅读和验证、少重复探索、保留收尾时间，而非单纯增加题目预算。Patchsmith历史best为28调用，当前40调用exp025的metrics明确未评分，不能套用父方案0.22。
- Ayush提交包已通过HTTP Range核实adapter声明、配置与权重文件目录：rank16/alpha16，第30–59层q/o/down，edit-only训练；未完整下载/加载张量，未确认其历史0.12–0.22范围的成绩由LoRA带来。未据此宣称稳定微调收益。
- 详见[本轮方案核查](../docs/Idea_Research/notebook-strategies-2026-11-23.md)，原始材料与机器可读profiles位于`.kaggle_tmp/notebook-strategies-2026-11-23/`。本轮无新CV/LB，未查询EXP013评分、修改Agent/训练配置、启动GPU或提交。

## 2026-11-24：EXP003 V7 10 分钟精简稿扩写、28 次调用（待手动提交）

- 新包位于 `EXP003/v7-fixed-triage10m-28calls/submission.zip`。基于原始 V7 10 分钟归档，新增对图查询不可用或无结果的处理、子代理交接与独立复核的要求，以及区分检查失败原因和收尾的具体指令。中文参考正文 608 字符，实际英文提示词含原定位命令共 6008 字节。
- 修改 `prompts/system.md` 与 `eval_config.yaml`，每题 10 分钟、28 次工具调用、100 轮、600 秒命令超时。仍用 Gemma 31B、一次只读分析子代理和人工 EASY/HARD 判定标准，无 LoRA。定位命令和另外五个包内文件逐字节一致。
- 七文件 ZIP CRC、源码与归档一致性、确定性重打包、预算及本地缓存官方 ADK 编译检查通过。编译使用占位工具，无模型推理或评分。CV、LB 待测，用户手动提交。证据见该目录 `preflight.json`，ZIP SHA256 `418da64084f588373621056d96b2a5dde2361cc3954a59709b9360df54bda0dc`。
