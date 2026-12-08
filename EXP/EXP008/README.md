# EXP008 — 31B V2 公开任务只读筛选

2026-10-30 用户确认执行。对官方 129 个任务逐题输出 EASY/HARD，不修复、不运行任务测试、不提交排行榜。
任务来自 4 个仓库：FastAPI 67、Rich 48、Requests 13、HTTPX 1。

## 对照与改动

唯一对照是 `EXP/EXP003/outputs/v2/triage_submission`（0.17，同包复提 0.15），不是后来覆盖的 V3。
维持：31B 根/子代理、主代理先题面粗筛、通过后定位和子代理分析、主代理独立复核、极保守 EASY 标准。
子代理提示词、两个采样配置、预算 YAML 原样保留：每题 agent 阶段 600 秒、40 工具调用、100 turns；根输出 16384/thinking4096，子代理 4096/1024。

必要差异：根提示词在分类处结束；移除 edit/write/submit_patch 工具，增加 `report_triage` 终结工具。
`run_command` 替换成纯 Python 实现的只读命令适配器，不调用 shell、解释器、仓库脚本或测试。
`read_file` 限制到快照内并阻止符号链接越界；图工具仍使用官方实现。
因此这是 V2 **筛选策略的受控近似**，不是与原评分环境逐字节相同的重放。

## 环境与执行

复用官方 Getting Started 的离线 wheelhouse、31B QAT 模型、vLLM 4 卡张量并行、32k 上下文、ADK 编译器和 `run_agent_sandbox`。
只执行 Phase 1；不调用 Phase 2 验证器。官方环境准备过程仍会安装快照依赖；agent 本身不能安装或执行程序。
2026-10-30 API 核对 wheelhouse：swegemma0.2.11、adk-submission0.2.13、adk-eval-core0.1.0、google-adk1.36.1。
真实运行版本写入 `runtime_versions.json`。

```powershell
python EXP/EXP008/build_kernel.py
python EXP/EXP008/test_screening.py
kaggle kernels push -p EXP/EXP008/kernel
kaggle kernels status laicxm/exp008-31b-v2-public-task-triage
kaggle kernels output laicxm/exp008-31b-v2-public-task-triage -p EXP/EXP008/outputs/run-v1
```

每题在单独 CPU worker 中连接共享 vLLM，agent 环节仍限十分钟；含环境准备的 worker 最多三十分钟。
整次脚本（含安装/模型启动）十一小时护栏，剩余不足一个 worker 上限时不再开新题。
连续三个 ERROR 则停机保存，避免系统性故障污染整批；UNKNOWN 不改成 HARD。

## 输出与续跑

`/kaggle/working/exp008/`：
- `classifications.csv`、`classifications.jsonl`：逐题标签、理由、阶段、耗时；JSONL 另含证据和审计信息。
- `records/<id>.json`：每题原子写入，分类一生成就保存；`summary.json` 分开统计 EASY/HARD/UNKNOWN/ERROR 与尚未处理数。
- `events/<id>.jsonl`：逐事件追加与 flush/fsync；`traces/` 为官方轨迹格式，`logs/`/`worker_logs/` 用于诊断。
- `tasks.public.json*`：仅 ID、repo、base_commit、题目、hints。参考 patch/test_patch 和测试节点标签均未传给模型。
- `runtime_safety.json`：Linux 启动时实际验证写入拒绝、目录/符号链接越界拒绝、worker 终止与快照不变。

保存和恢复边界：结果逐题保存在当前 Notebook 文件系统；平台强制终止能否导出最后文件仍由 Kaggle 决定，不能承诺异常硬停后全量恢复。
正常护栏停机后下载输出，重建时可嵌入原记录，跳过已记录任务；策略与任务指纹必须一致：

```powershell
python EXP/EXP008/build_kernel.py --resume-dir EXP/EXP008/outputs/run-v1/exp008
```

接着重新 push，同一脚本无需修改即可续跑剩余任务。含 UNKNOWN/ERROR 的已有记录也保留；若要重试这些题，先明确选出需要重试的记录，不自动混用重复结果。

## 解释限制

EASY 是 31B 对 V2 接题规则的判断，不是修复成功标签，也不是 E4B 能力标签。
本批 129 个公开任务与 EXP006 的 700 条外部训练轨迹不是同一组任务，不能直接按 ID 筛选 EXP006 数据。
不使用参考补丁长度或教师标签决定难易；公开任务分布也不代表隐藏榜分。

## 验收与对抗审查

本地测试覆盖：合法读取、写入/执行攻击、目录越界、无效命令、重复/非法任务、答案字段剥离、原子记录中断、续跑错配、UNKNOWN/ERROR 分离、V2 一致性及预算。
初次测试发现 `||` 未显式拒绝以及 Windows 换行破坏逐字节配置对照，均已修复并重测。
Windows 无符号链接权限，相关本地测试明确 skip，由 Linux 启动检查补足；本地不能验证 31B 推理，须以 Kaggle smoke 与任务记录为证据。
当前实际进展以 `EXP/EXP_SUMMARY.md` 和输出文件为准，不能将已推送等同于全部筛选完成。

## v1 实际启动证据

2026-10-30 API 确认 Kernel141608851 v1 RUNNING。04:03:25 UTC vLLM 服务就绪且官方根/子代理编译通过；04:04:40 UTC 首题 fastapi_15661 已保存 HARD，worker 耗时62.265秒。全批仍运行中，不能把首题结论当作129题统计。证据：`outputs/launch-verification.json`、`outputs/run-v1/live-log-verified.jsonl`；远端源码对照通过，见 `outputs/remote-v1-verification.json`。

## v1 结果核对（2026-10-31）

Kernel COMPLETE，脚本 PARTIAL_TIME_GUARD；103/129已处理，81题明确分类（EASY29、HARD52），UNKNOWN15、ERROR7，尚余26题未跑。全批未完成。耗时38336秒。逐题标签与CSV/JSONL/summary/最终运行日志一致，103条只读检查全部为true。详见 `outputs/distribution-v1.md` 与 `outputs/distribution-v1.json`。本轮未自动续跑或改动参数。
