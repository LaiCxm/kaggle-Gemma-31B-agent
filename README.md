# Google - The Gemma 4 Developer Agent Competition

Google 在 Kaggle 举办的软件工程智能体竞赛。参赛者基于 Gemma 4 构建代理，让它在给定的 Python 仓库快照中理解问题、定位代码、验证修改，并生成 Git 补丁。[比赛主页](https://www.kaggle.com/competitions/gemma-4-developer-agent/overview)

## 赛题与数据

每道题提供一个仓库的指定版本、问题描述和可选提示。官方评测框架提供文件读写、命令执行、补丁提交等工具，部分任务还提供代码关系图和语义搜索。

公开开发集有 **129 道任务**，来自 FastAPI（67 道）、Rich（48 道）、Requests（13 道）和 HTTPX（1 道）。公开数据包含仓库快照和用于评测开发任务的参考补丁、测试补丁。榜单使用独立的隐藏任务集。[官方数据](https://www.kaggle.com/competitions/gemma-4-developer-agent/data)

## 评分

Kaggle 先运行代理收集每道题的补丁，再将补丁应用到干净的仓库快照，在独立环境中运行验证测试。补丁成功应用且通过所有必需的测试，该题计为解决。

**得分 = 解决的任务数 ÷ 对应评测分区的任务总数。** 公榜和私榜使用隐藏测试集的不同分区，最终排名依据私榜。生成全部补丁的时限为 12 小时，包含沙箱初始化时间，验证阶段另计。[评分说明](https://www.kaggle.com/competitions/gemma-4-developer-agent/overview/evaluation) · [官方评测答疑](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/747519)

## 模型与提交

比赛允许使用指定的 Gemma 4 量化版本（31B、12B、E4B、E2B）。同一份提交的主代理和子代理使用相同的基础模型。LoRA、子代理和技能均为可选配置。[允许的模型版本](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/748287)

提交物为 Kaggle Notebook 输出的 `submission.zip`。压缩包根目录须包含 `agent.yaml`，可附带提示词、工具配置、子代理定义、技能、预算配置和 LoRA 权重。官方入门 Notebook 提供打包和公开任务评测的示例。[官方入门 Notebook](https://www.kaggle.com/code/ryanholbrook/getting-started-gemma-4-developer-agent)

## 时间线

比赛于 **2026 年 9 月 23 日**开始，最终提交截止时间为 **2026 年 12 月 2 日 23:59 UTC**（美国太平洋时间 15:59）。[官方时间线](https://www.kaggle.com/competitions/gemma-4-developer-agent/overview/timeline) · [排行榜](https://www.kaggle.com/competitions/gemma-4-developer-agent/leaderboard) · [比赛规则](https://www.kaggle.com/competitions/gemma-4-developer-agent/rules)
