# Kaggle Agent 工作流 — 使用手册

复刻自 Kaggle CSIRO Image2Biomass 第 5 名方案(Gemini/Antigravity + Codex 协作打竞赛)。
核心设计:**本地 agent 负责思考,Kaggle 官方 GPU 负责执行**。

## 部署到新比赛(每次只做一次)

```powershell
# 1. 把本模板的【内容】复制到比赛项目根目录(不要嵌套一层文件夹!)
#    agent 工具只读取工作目录根部的 AGENTS.md/GEMINI.md,必须平铺
Copy-Item "D:\kaggle\skills\kaggle-agent\*" "D:\kaggle\<新比赛>\"
# 2. 在该目录开 agent 会话(如 Antigravity / Codex)
# 3. 在新会话中发送比赛链接。让 agent 浏览官方页面，填写 docs/OVERVIEW.md
#    和 docs/DATASET.md
```

> 注意:母版 `D:\kaggle\skills\kaggle-agent` 永不改动,每打一个比赛复制一份。
> 复制后 `EXP/` 里的基线、`docs/` 里的比赛文档都按新比赛重写。

## 架构

```
┌──────────────────────────────────────────────────────────────┐
│  本地(你的机器)                          │  Kaggle 云端       │
│  ├─ Gemini/Antigravity / Codex           │  ├─ 训练内核(GPU)  │
│  ├─ EXP/ 两级实验 + EXP_SUMMARY.md 记忆  │  ├─ 推理提交内核    │
│  └─ tools/ push·pull 脚本                │  └─ Dataset 中转    │
└──────────────┬───────────────────────────┴─────┬─────────────┘
               │  kaggle kernels push            │  结果回传
               └────────────►  ────────────────► ┘
```

数据流:本地代码 → push 训练内核 → Kaggle GPU 训练 → 产物上传为
Dataset(`{user}/exp-results-{exp}-{child}`)→ pull 回本地 → agent 分析
→ 更新 EXP_SUMMARY → 下一轮。提交时 push 推理内核 → 拿 LB。

## 第 0 步:一次性配置

1. Kaggle 账号 → Settings → Create API Token,得到 kaggle.json,
   放到 `~/.kaggle/kaggle.json`(Windows:`C:\Users\你的用户名\.kaggle\kaggle.json`)
2. 验证:`kaggle competitions list` 能列出比赛即成功
3. 报名你要打的比赛(必须,数据才可下载)

## 第 1 步:开新比赛(一次)

1. 发送 Kaggle 比赛链接，让 agent 浏览官方页面并填写 `docs/OVERVIEW.md`
   (比赛身份、截止时间、规则、任务、metric 和提交约束)
2. 让 agent 拉数据样例，填写 `docs/DATASET.md`(字段、目标、CV 策略)
3. 让 agent 按接口契约写第一个基线 `EXP/EXP000/train.py` + `config/child-exp000.yaml`
   (参考现有骨架;评测函数必须写单测验证)

## 项目状态速查

在推进中的项目里，发送精确消息 `new`。Agent 读取 `docs/OVERVIEW.md`、`docs/DATASET.md`、`EXP/EXP_SUMMARY.md` 和当前项目文件，汇报当前项目理解、实验进度、最新一次变更、未完成事项和下一步建议。`new` 本身不要求启动训练或修改代码。

## 第 2 步:跑训练(每次实验)

```powershell
python tools/push_training.py --exp EXP000 --child child-exp000 --competition <slug>
```

- 冒烟测试(不占 GPU 配额):加 `--no-gpu`
- 比赛数据 >20GB 内核挂载会失败:加 `--no-competition`(不挂载比赛数据),
  需要的数据用 `--data-source <user/dataset>` 挂载或在内核内下载
- 查看状态:`kaggle kernels status <你的用户名>/exp000-child-exp000`
- 训练完成后内核会自动把模型+OOF+results.json 上传为 Dataset

## 第 3 步:拉结果 → 分析 → 记忆

```powershell
python tools/pull_results.py --exp EXP000 --child child-exp000
```

让 agent:读 `EXP/EXP000/outputs/child-exp000/results.json` 和
`oof_predictions.csv` → 分析 CV/LB gap → 更新 `EXP/EXP_SUMMARY.md`。

## 第 4 步:提交

```powershell
python tools/push_inference.py --exp EXP000 --child child-exp000 --competition <slug>
```

同样支持 `--no-competition` / `--data-source`(结果 Dataset 会自动挂载)。

内核跑完生成 submission.csv,在 Kaggle 上提交(或内核内 `kaggle competitions submit`),
拿到 LB 后回填 EXP_SUMMARY.md。

## 第 5 步:迭代纪律(照抄金牌选手的教训)

- 新想法先 grep EXP_SUMMARY.md,失败过的不要再试
- 大改动开新 EXP(改 train.py),小改动只加 child-exp yaml
- 默认 augmentation 别乱动;CV 高不代表 LB 高;OOF 优化的 ensemble 常不迁移
- 模型收敛后停止折腾,把时间留给集成或后处理

## 资源限制(必须遵守)

- GPU 每周 30 小时,单内核最长 12 小时,最多 2 个 GPU 会话
- 调试一律 --no-gpu;每个 12h 大训练前先短跑验证
- Kaggle 内核自带你的 kaggle 凭据(无需再配)

## 目录速览

```
AGENTS.md / GEMINI.md     护栏文件(agent 自动读取)
EXP/EXP{NNN}/             两级实验结构
EXP/EXP_SUMMARY.md        实验记忆表
docs/                     比赛上下文(OVERVIEW.md / DATASET.md / Idea_Research)
templates/                内核模板(勿手改,由 tools 渲染)
tools/                    push_training / push_inference / pull_results
output/CV_LB/             CV-LB 分析输出
```
