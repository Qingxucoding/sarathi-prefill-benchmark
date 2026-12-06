# 分析方法与数据字段

## 纯 prefill 成本

固定 MB1 对照先审计请求数、输入与输出长度、batch ID 唯一性、token 算术、执行时长以及重启与忽略请求。将 batch 按 ID 升序排列，验证每个请求的 prefill 分块和末尾的单 token decode，再删除前四个完整请求。每进程的单位成本为其余纯 prefill 批次的执行秒数之和 × 10⁶，除以这些批次的输入 token 总数。

[指标源码](../analysis/metrics.py)的 prefill 输入是已完成运行审计的 batch 记录，读取 batch_num_prefill_tokens、batch_num_decode_tokens 和以秒计的 batch_execution_time。该方法依赖固定输入与固定批次序列。并发混合批或变长输入需要另外识别请求边界。历史扫描中的前四请求排除规则来自事后分析。

- [clean_per_run.csv](../evidence/clean_per_run.csv) 含两轮逐进程的 drop0、drop1、drop4、drop8 指标和包含 decode 的 all-batch 指标。initial 与 postfix 分开汇总。
- [clean_summary.csv](../evidence/clean_summary.csv) 汇总各轮次与 chunk 下的独立进程算术平均值、样本标准差和 95% t 均值区间半宽。均值之比没有对应置信区间。
- [historical_per_run.csv](../evidence/historical_per_run.csv) 含 27 个历史正式扫描点。[historical_scan_drop4.csv](../evidence/historical_scan_drop4.csv) 按长度和 chunk 汇总。[historical_latest_same_metric.csv](../evidence/historical_latest_same_metric.csv) 对照固定输入长度下的历史与后续运行，两个轮次的重复编号各自独立。

## Trace 统计

在各 trace 首 kernel 起点与末 kernel 终点之间，分别计算 kernel 累计时长、kernel 区间并集和包含 memcpy／memset 的已记录 GPU 活动并集。memory-only 是加入内存事件后并集增加的长度。未覆盖时间是窗口长度减去已记录 GPU 活动并集。输入事件采用 Chrome Trace 字段 cat、name、ts、dur，后两项单位为微秒。

- [trace_summary.csv](../evidence/trace_summary.csv) 给出每档一次 trace 的整体汇总。批次数来自该采集运行的批次统计，trace 时间轴缺少可靠的逐 batch 和阶段标记。
- [operator_summary.csv](../evidence/operator_summary.csv) 按 kernel 名称分类，分母为所有 kernel 时长之和。
- [timeline_10ms.csv](../evidence/timeline_10ms.csv) 按 10 ms 时间窗统计覆盖，末窗可更短。两档独立使用各自的观察窗口。

## 负载边界

从导出的分位摘要中选择 CDF 最接近 0.99 的一行，换算成毫秒作为 TBT 代理。对请求级调度延迟取中位数。两个指标同时小于或等于各自阈值时判为通过。TBT 值来自框架导出的分位摘要，精确的逐 token p99 需要原始逐 token 记录。

- [capacity_trials.csv](../evidence/capacity_trials.csv) 含两轮 48 个试点的输入速率、TBT 代理、调度延迟和判定。
- [capacity_boundaries.csv](../evidence/capacity_boundaries.csv) 汇总各轮次与 chunk 的最高已测通过点和下一已测失败点。两点间距反映离散试点间隔。结果适用于该历史负载、阈值与配置。

公开预览的 CSV 列经过筛选，原始路径留在内部来源记录。源码包含指标参考实现和汇总脚本。完整的数据导入校验、原始运行和主图重绘依赖原实验归档。
