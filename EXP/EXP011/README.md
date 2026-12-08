# EXP011：Gemma 31B，13道简单题，五轮LoRA

用户已授权直接执行。本实验复制EXP010成功的v6实现；EXP010原文件与产物保持不变。
本地仅进行CPU代码/数据/微型随机模型检查，真实31B训练只在Kaggle 4×NVIDIA L4执行。不提交比赛评分。

- 输入：`data/exp011-source.jsonl`，13题94个逐助手回合样本，完整遍历五轮，共470次更新。
- 来源：`EXP/EXP005/reconstructed/easy13-20261119-100809/train.jsonl`。
- 从原始31B基座开始本次五轮，不额外叠加先前单题五轮的adapter。续跑时才加载本实验完整断点。
- 模型与依赖、学习率2e-5、rank8/alpha4、全部60语言层的q/k/v/o/gate/up/down投影LoRA均沿用成功版本。
- batch=1，梯度累积=1；完整保留上下文，超出16384时直接报错，禁止静默截断。
- completion-only loss：历史助手回合、用户、工具观察都遮罩，只监督当前助手工具调用。
- 这13题全部用于训练，无独立验证集；loss不等同官方metric或泛化能力。未修改官方metric。

## 保留的OOM经验

1. BF16基座，balanced四卡分片，权重放置上限每卡17GiB；拒绝根级/祖先重叠映射及CPU/disk卸载。
2. 梯度检查点、use_cache=False，BF16前向；FP32 LoRA参数与AdamW状态不变。
3. `disable_input_dtype_casting`覆盖前向和整个反向重算，避免LoRA分支复制宽FP32输入。
4. 只计算被监督位置的logits与loss。
5. CUDA初始化前设置`PYTORCH_ALLOC_CONF=expandable_segments:True`，保留已验证的同步CUDA设置。
6. 正式训练前对最长序列及最多目标token的样本做真实前后向检查，保存逐卡峰值。
7. 多题的step编号会重复，极值检查按样本身份区分，避免漏测另一题的极值。

## 完整断点

- 每5次更新及每轮末保存：adapter、AdamW状态、Python/PyTorch/四卡CUDA RNG、epoch/下一样本位置、历史loss、当前轮加权loss累计值。
- checkpoint先写临时目录，文件指纹齐备后原子提交；只保留最近两份完整断点，避免每份约数百MB导致磁盘耗尽。
- 恢复时核对数据、模型/分词模板、训练参数指纹及每个文件SHA256，检查历史样本顺序；不匹配则拒绝恢复。
- 从断点中记录的下一条样本继续，目标仍是总共五轮470次更新，不是再加五轮。
- 每次运行到11小时或收到可捕获的终止信号，在完整更新边界保存并以`PAUSED`正常退出，给平台12小时上限留出余量。
- 突然断电、SIGKILL或平台硬终止不保证最新未保存更新持久化。最近完整断点最多重算5次更新；也需Kaggle保留该次输出才能跨会话挂载恢复。
- OOM/异常时不把可能仅部分完成的AdamW更新保存成新断点；保留上一次已提交断点。

云端断点目录：`/kaggle/working/exp011/checkpoints/checkpoint-XXXXXX/`。

如需续跑，先确认上个内核版本及输出存在，然后：

```powershell
python EXP/EXP011/build_kernel.py --resume-source laicxm/exp011-31b-easy13-lora-5ep/1 --run-name r1
kaggle kernels push -p EXP/EXP011/kernel-r1 --accelerator NvidiaL4 --timeout 43200
```

续跑会创建单独内核并云端挂载旧输出，`resume_required=True`；找不到有效断点时不允许悄悄从零开始。
无需把31B权重或断点下载到本地。上例版本号需要以真实待恢复版本为准。

## 执行与验收

`build_kernel.py`冻结训练源码、数据、配置和checkpoint代码，生成CPU preflight及4×L4训练内核。
先核对CPU preflight的94条实际31B分词/模板/长度/遮罩结果，再推送GPU训练。

最终完成条件：Kaggle状态、results.json的COMPLETE、五轮470更新、loss序列、完整断点、最终adapter有限性与卸载重载检查共同一致。
若仅RUNNING/PREPARED/PAUSED，均不记作训练完成。

产物：`exp011/results.json`、`loss.jsonl`、`memory-smoke.json`、`device-map.json`、`checkpoints/`、最终`adapter/`。
本地`outputs/`保存推送回执、CPU测试、源码冻结审查及云端结果。GPU恢复的完整数值一致性仍以云端实际运行验证为准。


## 2026-11-19 EXP011云端最终结果

完整5轮470更新，API及日志交叉核验通过。脚本总用时2小时36分31秒；每轮加权训练loss为0.719855、0.330296、0.189785、0.139395、0.106279，13题各自均下降。没有OOM，adapter云端有限性与重载验证通过（重载误差0），保存465/470步完整断点。

详见outputs/training-v1-result/analysis_report.md与training_curve.png。本轮没有独立验证集或新比赛分数；没有新启动训练或评分。
