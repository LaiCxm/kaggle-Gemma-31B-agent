# AGENTS.md — Kaggle Agent 工作流护栏

本仓库是一套"本地 agent 思考 + Kaggle GPU 执行"的竞赛工作流。
结构复刻自 Kaggle CSIRO Image2Biomass 第 5 名方案(Gemini/Antigravity + Codex 协作)。

## 全局工作规则

### 一、始终生效

1. **第一性原理**：先还原问题本身，真实目标、硬约束、最小必要改动。
2. **奥卡姆剃刀（开发做减法）**：只实现被明确要求的范围。不擅自新增依赖、抽象层、配置项、登录态、防抖、国际化预留等“以后可能用到”的东西；确有必要时，先用一句话说明理由并等用户确认。
3. **墨菲定律（验收做加法）**：凡可能出错的一定会出错。验收不能只跑通正常路径，必须主动构造最坏情况：非法输入、空值与边界、失败路径、并发与中断、回滚。宣称“完成 / 全部通过”之前必须实际运行并附上输出证据；没跑过就明说没跑过。

### 二、按任务规模换档

1. **大任务**（新功能、架构或方案设计、大规模重构，以及任何不可逆操作如删数据、动生产配置）：先给简短计划，说明目标、拆解出的基础要素、被剃刀砍掉的非必要项和主要风险；等用户确认后再动手。
2. 执行严格限于已确认范围。
3. 完成后做对抗性审查：以恶意用户和挑剔评审的立场攻击自己的产出，列出问题、逐一修复，并附验证证据。

### 三、委派子任务（科斯定理）

默认自己做。拆给子 Agent 前先估交易成本：上下文打包、结果验收、返工协调。只有当子任务边界清晰、可独立验收、并行收益明显大于协调成本时才委派；委派时必须写明三件事：输入、期望输出、验收标准。

### 四、触发词

- 用户说“追问模式”时，切换为苏格拉底式逐轮提问，每次只问一个问题，基于用户的回答继续追问，直到需求的关键歧义全部消除，再给方案。
- 用户说“直接执行**”时，跳过计划确认，按最优判断执行，但验收与证据要求不变。

### 五、红线

- 不得以“应该没问题”替代实际验证。
- 不得在未被要求时扩展范围。
- 不得用提问转嫁本可自行做出的判断；要问就问在会改变方案的关键处。

## 项目结构(两级实验)

```
EXP/
  EXP{NNN}/                  # 大实验:改动 train.py 的主干逻辑时新建
    train.py                 # 训练脚本(接口契约见下)
    infer.py                 # 推理脚本
    config/
      child-exp{NNN}.yaml    # 小实验:只改参数/loss/模型设置时,只加新 yaml
    outputs/                 # 结果回填目录(本地,由 pull_results.py 拉取)
  EXP_SUMMARY.md             # 实验记忆表(必须持续维护)
docs/                        # OVERVIEW.md / DATASET.md / Idea_Research/
templates/                   # Kaggle 内核模板(不要手改,由 tools 渲染)
tools/                       # push/pull 工具脚本
output/CV_LB/                # CV-LB 相关性分析输出
```

## 会话启动消息语义

### 收到比赛链接时(新项目初始化)

如果新会话的用户消息包含 Kaggle 比赛链接，先浏览官方比赛页面及可访问的官方数据/规则说明，再开始写训练代码。将确认的信息集中写入 `docs/OVERVIEW.md`，并同步补充：

- `docs/OVERVIEW.md`：比赛身份、任务、官方 metric、提交格式、时间线和规则；
- `docs/DATASET.md`：数据规模、目录、字段、标签、泄露风险和验证策略；
- `EXP/EXP_SUMMARY.md`：保留基线记录，只有在基线确实完成后再填写结果。

不能从官方页面确认的内容标记为“待确认”，不得猜测。完成初始化后，向用户汇报已确认的信息、仍缺失的信息以及下一步动作。

### 收到精确消息 `new` 时(项目状态汇报)

`new` 是固定的工作流指令，含义是：**浏览项目文件夹，了解项目、汇报进度、汇报最新一次变更**。收到该消息时：

1. 阅读 `AGENTS.md`、`docs/OVERVIEW.md`、`docs/DATASET.md`、`EXP/EXP_SUMMARY.md` 和当前实验/工具文件；
2. 汇报当前比赛信息是否完整、当前最佳实验、最近一次实验结果、CV/LB 状态、未完成事项和阻塞点；
3. 根据实验记录、输出文件和文件内容识别最近一次变更，明确指出变更的文件、改动内容和影响；
4. 给出下一步建议。除非用户同时提出其他要求，不因 `new` 自动修改代码或启动训练。

如果没有真实结果或历史变更，明确报告“暂无结果”或“暂无可确认的变更”，不要用模板占位内容冒充进展。

## 硬性规则(违反即为任务未完成)

1. **评测函数必须与官方 metric 完全一致**。写任何实验代码前,先在
   `docs/DATASET.md` 确认 metric 定义,实现后**先写单元测试验证正确性**
   (参考教训:一个 `.mean()` 的评测实现错误曾导致 CV/LB gap 恶化 17%)。
2. **每个实验必须回填 EXP/EXP_SUMMARY.md**(CV、LB、成败、备注),
   失败也要记录。不回填 = 任务未完成。
3. **提新想法前,先 grep EXP_SUMMARY.md**,确认该想法没被试过。
   已失败的想法不许重复提出。
4. **改动默认数据增强/预处理风险极高**,默认配置往往已在测试分布上最优,
   非明确理由不得更改;确需尝试必须开新 child-exp 单独验证。
5. **CV 高 ≠ LB 高**。OOF 优化的 ensemble、过度的后处理往往不迁移到
   公开 LB,这类操作需谨慎并明确记录 gap。
6. **train.py 必须支持以下 CLI 接口**(tools 与内核模板依赖此契约):
   ```
   python train.py --config config/child-exp000.yaml \
                   --folds 0,1,2,3,4 \
                   --use_wandb True --create_oof True
   ```
   输出约定:
   - `outputs/models/best_model_fold{i}.pth`
   - `outputs/oof_predictions.csv`
   - `outputs/results.json`(含 fold 得分、mean CV、OOF 得分)

## 每周例行任务:开源方案抓取(每周至少一次,过期视为失职)

**目的**:竞赛环境每周都在变,公开讨论区/开源仓库里的新方案是最便宜的"情报"。
每过一周(从项目启用起算,每周固定一次)执行一次抓取,流程:

1. **Kaggle 讨论区与本比赛 Notebook**:
   - 访问本比赛 Discussion 页,抓取新增的高赞/精华帖(特别是 EDA、CV 策略、
     标签处理、数据泄露讨论)
   - 用 `kaggle kernels list --competition <slug> --sort-by voteCount` 拉取
     高票 notebook,重点看:指标实现、数据处理、模型结构、训练技巧
2. **GitHub 搜索**:
   - 搜索本比赛 slug(如 `rsna-knee-abnormality-detection`)和相似比赛
     (同类型任务、同数据形态、同 metric)的开源方案仓库
   - 关键词示例:`<比赛名> kaggle solution`、`kaggle 金牌`、`<metric> kaggle`
3. **借鉴参考并沉淀**(必须产出,否则抓取无意义):
   - 有价值的发现写入 `docs/Idea_Research/weekly-YYYY-MM-DD.md`(新文件,
     日期命名),格式:来源链接 + 一句话要点 + 可借鉴程度(高/中/低)+ 建议实验
   - 与当前实验冲突或可直接复用的想法,按护栏规则走:先查 EXP_SUMMARY.md
     是否试过,没试过就转成新 child-exp 提给用户
   - 每周抓取后,在 `docs/Idea_Research/weekly-*.md` 顶部更新一行"最近抓取日期"
4. **提交前检查**:每次准备提交新实验前,若距上次抓取超过 7 天,先执行本轮
   抓取再提交实验(防止重复造轮子)

## 指令模板(给 agent 下任务的标准句式)

- 大实验:在 EXP{NNN} 下写 train.py,实现 XX 方法
- 小实验:在 EXP{NNN}/config 下新建 child-exp{NNN}.yaml,把 loss 改成 XX,
  其余保持不变
- 分析:读 EXP{NNN}/outputs 的 results.json 和 oof_predictions.csv,分析
  CV/LB gap,给出下一轮建议,更新 EXP_SUMMARY.md

## 工具命令(本地执行)

```
python tools/push_training.py --exp EXP000 --child child-exp000 --competition <比赛slug> [--no-gpu]
python tools/pull_results.py --exp EXP000 --child child-exp000
python tools/push_inference.py --exp EXP000 --child child-exp000 --competition <比赛slug>
```

- GPU 配额:每周 30 小时,单次内核最长 12 小时。
- 调试/冒烟测试用 `--no-gpu`(CPU 内核不占 GPU 配额)。
- 模型等产物以 Kaggle Dataset 为中转:`{user}/exp-results-{exp}-{child}`。
