"""Analysis methods for fixed-input benchmarks and worker traces.

The archive's batch and trace inputs are required to use the raw-input functions.
See docs/methods.md for the schema, units, and assumptions.
"""
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from math import isfinite
from statistics import median


def prefill_cost(
    batches: Sequence[Mapping[str, str | int | float]],
    *,
    chunk: int,
    prompt_tokens: int,
    requests: int,
    drop_requests: int = 4,
) -> float:
    """Return execution µs per prompt token for fixed-length MB1 runs.

    The caller must sort rows in batch-ID order and confirm request integrity.
    Every request must end with one single-token decode batch.
    """
    if chunk <= 0 or prompt_tokens <= 0 or not 0 <= drop_requests < requests:
        raise ValueError("Invalid chunk, prompt length, or warm-up count.")
    steps = (prompt_tokens + chunk - 1) // chunk
    prefill_sizes = [chunk] * (steps - 1) + [prompt_tokens - chunk * (steps - 1)]
    expected = [(size, 0) for size in prefill_sizes] + [(0, 1)]
    actual = [
        (int(row["batch_num_prefill_tokens"]), int(row["batch_num_decode_tokens"]))
        for row in batches
    ]
    if actual != expected * requests:
        raise ValueError("The batch sequence does not match the fixed MB1 request pattern.")
    prefill_times = [
        float(row["batch_execution_time"])
        for row, (count, _) in zip(batches, actual)
        if count > 0
    ]
    if not all(isfinite(seconds) and seconds > 0 for seconds in prefill_times):
        raise ValueError("Expected finite, positive prefill batch durations.")
    seconds = sum(prefill_times[drop_requests * steps :])
    return seconds * 1_000_000 / ((requests - drop_requests) * prompt_tokens)


def merge_intervals(intervals: Iterable[tuple[float, float]]) -> list[tuple[float, float]]:
    """Return ordered, disjoint intervals."""
    merged: list[tuple[float, float]] = []
    for start, stop in sorted(intervals):
        if stop <= start:
            continue
        if merged and start <= merged[-1][1]:
            previous_start, previous_stop = merged[-1]
            merged[-1] = (previous_start, max(previous_stop, stop))
        else:
            merged.append((start, stop))
    return merged


def interval_length(intervals: Iterable[tuple[float, float]]) -> float:
    return sum(stop - start for start, stop in merge_intervals(intervals))


def kernel_category(name: str) -> str:
    """Group kernel names using the historical profiling rules."""
    name = name.lower()
    categories = {
        "GEMM and reductions": ("gemm", "cublas", "splitkreduce"),
        "Attention": ("flash_fwd", "attention", "paged_attention"),
        "Norm and activation": ("rms_norm", "layer_norm", "silu"),
        "Softmax and sampling": ("softmax", "argmax", "reduce_kernel"),
        "Embedding and rotary": ("rotary", "embedding", "indexselect"),
        "Elementwise": ("elementwise",),
    }
    for category, fragments in categories.items():
        if any(fragment in name for fragment in fragments):
            return category
    return "Other / unclassified"


def trace_summary(events: Iterable[Mapping]) -> dict:
    """Summarize a worker trace whose timestamps and durations are in µs."""
    activity = [event for event in events if event.get("dur", 0) > 0]
    kernels = [event for event in activity if event.get("cat") == "kernel"]
    if not kernels:
        raise ValueError("Expected at least one positive-duration kernel.")
    intervals = [(event["ts"], event["ts"] + event["dur"]) for event in kernels]
    start = min(left for left, _ in intervals)
    stop = max(right for _, right in intervals)
    memory = [
        (max(event["ts"], start), min(event["ts"] + event["dur"], stop))
        for event in activity
        if event.get("cat") in ("gpu_memcpy", "gpu_memset")
    ]
    kernel_coverage = interval_length(intervals)
    gpu_coverage = interval_length(intervals + memory)
    durations = defaultdict(float)
    for event in kernels:
        durations[kernel_category(event["name"])] += event["dur"]
    return {
        "kernels": len(kernels),
        "kernel_span_ms": (stop - start) / 1_000,
        "kernel_sum_ms": sum(event["dur"] for event in kernels) / 1_000,
        "kernel_union_ms": kernel_coverage / 1_000,
        "memory_only_ms": (gpu_coverage - kernel_coverage) / 1_000,
        "uncovered_by_recorded_gpu_ms": (stop - start - gpu_coverage) / 1_000,
        "category_sum_ms": {key: value / 1_000 for key, value in durations.items()},
    }


def capacity_measurements(
    exported_quantiles: Sequence[tuple[float, float]],
    scheduling_delays_s: Sequence[float],
) -> tuple[float, float]:
    """Take the exported value nearest p99 and the request delay median.

    Quantile entries are (cdf, seconds). The result is (milliseconds, seconds).
    """
    _, tbt_s = min(exported_quantiles, key=lambda row: abs(row[0] - 0.99))
    return tbt_s * 1_000, median(scheduling_delays_s)


def passes_constraints(
    tbt_p99_ms: float,
    queue_p50_s: float,
    *,
    tbt_limit_ms: float,
    queue_limit_s: float,
) -> bool:
    return tbt_p99_ms <= tbt_limit_ms and queue_p50_s <= queue_limit_s
