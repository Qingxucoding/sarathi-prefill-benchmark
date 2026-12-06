# Sarathi-Serve 分块预填充基准与 GPU 分析

在单张 NVIDIA H100 上测量 Mistral-7B-Instruct-v0.2 推理的分块预填充成本，比较不同 chunk 大小下的 GPU 活动与负载边界。材料包含用 Python 整理的指标计算、历史结果表和 Matplotlib 实验图。所用框架见 [Sarathi-Serve 官方实现](https://github.com/microsoft/sarathi-serve)和 [OSDI 2024 论文](https://www.usenix.org/conference/osdi24/presentation/agrawal)。

## 个人贡献

我负责实验设计、H100 上的推理实验与 GPU 数据采集，并用 Python 实现纯 prefill 成本统计、kernel 分类和活动区间分析。我用 TBT 代理与排队延迟评估不同 chunk 的负载边界，并用 Matplotlib 制作对照图、GPU 时间线和容量图。

## 分块大小与预填充成本

历史扫描覆盖两种输入长度、九种配置和 27 次独立进程。后续对照采用 FP16、dummy 权重和 FlashAttention，固定为 2,047 个输入 token、1 个输出 token、最大批大小 1。每档运行三个独立进程，每个进程处理 64 个请求。分析去掉前四个完整请求，再用纯 prefill 批次执行时间之和除以实际输入 token 数。

在这组固定配置下，chunk 128 和 1024 的均值分别为 **83.8851** 和 **30.7610 µs/prompt-token**，前者是后者的 **2.72699 倍**。图中每根柱对应一个进程。

![两档 chunk 各三次独立进程的纯 prefill 成本](media/clean-prefill.png)

[历史粒度扫描](media/historical-scan.png) · [跨轮次同指标对照](media/same-metric-comparison.png) · [逐进程结果](evidence/clean_per_run.csv)

## GPU 活动

对 chunk 128 和 1024 各记录一次八请求 worker trace，请求并发为 1，窗口包含 prefill 和 decode。对照 kernel 数、累计时长和时间区间并集。

| 指标 | Chunk 128 | Chunk 1024 |
| --- | ---: | ---: |
| 批次数 | 136 | 24 |
| Kernel 数 | 53,176 | 9,128 |
| Kernel 累计时长（ms） | 1,077.32 | 506.11 |
| 未被已记录 GPU 活动覆盖的时间（ms） | 800.57 | 157.16 |

左图用累计 kernel 时长计算算子占比，右图用区间并集计算时间窗覆盖。现有 trace 能描述活动覆盖情况。归因到 CPU 调度还需要额外观测。

![按算子组统计的累计时长与按时间窗统计的活动覆盖](media/profile-mechanism.png)

[10 ms 时间线](media/profile-timeline.png) · [Trace 摘要](evidence/trace_summary.csv) · [算子分组](evidence/operator_summary.csv)

## 联合延迟约束下的负载边界

两轮共 48 个试点，每点 1,024 个请求。通过要求导出 TBT（两 token 间隔）代理 p99 ≤ 50 ms，且调度排队 p50 ≤ 2 s。后续一轮的最高已测通过点与其后的首个已测失败点如下，三个失败点均先触发排队约束。

| Chunk | 最高已测通过（请求/s） | 下一已测失败（请求/s） |
| --- | ---: | ---: |
| 128 | 11.44 | 11.66 |
| 256 | 15.16 | 15.38 |
| 512 | 15.16 | 15.38 |

![三档 chunk 在两轮试验中的离散通过和失败边界](media/capacity-brackets.png)

[双约束曲线](media/capacity-constraints.png) · [48 个试点](evidence/capacity_trials.csv)

## 查看和核对

- 从 [分析方法与字段说明](docs/methods.md)了解指标定义及适用配置。[指标源码](analysis/metrics.py)整理了固定 MB1 预热排除、kernel 分类和区间合并、TBT 代理与联合阈值判定。
- 使用 Python 3.10+，在项目根目录运行下列命令。它从随包 CSV 汇总均值、比例及负载边界，无需 GPU 或额外依赖。

  ~~~sh
  python review_results.py
  ~~~

- 实验图和派生数据来自已有运行。完整 GPU 复现仍需要原始批次、请求和 trace 数据，以及完整的引擎版本与历史 workload 输入。
