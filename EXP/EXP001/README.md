# EXP001 - Native Gemma 4 31B Baseline

This experiment is a prompt-only baseline for the Gemma 4 Developer Agent competition.

- Base model: `gemma-4-31b-it-qat-w4a16-ct`
- Sub-agents: none
- Skills: none
- LoRA adapters: none
- Tools: official workspace, execution, patch, and code-graph tools
- Per-task budget: 5 minutes, 40 tool calls, 100 turns

The submission archive is generated from `submission/` with `agent.yaml` at the archive root.

## 已验证的 Kaggle 提交流程

这场比赛是 code competition，不能把本地 `submission.zip` 直接按普通文件提交。必须先推送一个 Kernel，由 Kernel 生成 `submission.zip`，再提交指定的 Kernel 版本。

Kernel metadata 必须包含比赛数据源并显式关闭 Internet：

```json
{
  "id": "<owner>/<kernel-slug>",
  "enable_internet": false,
  "competition_sources": ["gemma-4-developer-agent"]
}
```

成功流程：

```powershell
# 1. 推送 Kernel
kaggle kernels push -p EXP\EXP001\kernel

# 2. 等待 Kernel 完成
kaggle kernels status <owner>/<kernel-slug>

# 3. 提交 Kernel 生成的输出文件
kaggle competitions submit `
  -c gemma-4-developer-agent `
  -k <owner>/<kernel-slug> `
  -f submission.zip `
  -v <kernel-version> `
  -m "EXP001 native 31B prompt-only baseline"

# 4. 查询官方评测状态和分数
kaggle competitions submissions gemma-4-developer-agent --format json
```

这里的 `-f submission.zip` 是 Kernel 输出文件名，不是本地 zip 路径；`-v` 是 `kaggle kernels push` 返回的版本号。实际验证成功的提交是 Kernel `laicxm/gemma-4-native-31b-prompt-only-baseline` 的 v3，提交编号为 `56767507`。
