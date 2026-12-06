"""Summarize the bundled historical CSVs using the Python standard library."""
import csv
from collections import defaultdict
from pathlib import Path
from statistics import mean

from analysis.metrics import passes_constraints


def read_rows(name):
    with (Path(__file__).resolve().parent / "evidence" / name).open(
        encoding="utf-8", newline=""
    ) as handle:
        return list(csv.DictReader(handle))


def main():
    clean = defaultdict(list)
    for row in read_rows("clean_per_run.csv"):
        if row["cohort"] == "postfix":
            clean[int(row["chunk"])].append(float(row["prefill_drop4_us_per_prompt_token"]))
    costs = {chunk: mean(values) for chunk, values in clean.items()}
    for chunk, cost in sorted(costs.items()):
        print(f"Chunk {chunk}: {cost:.4f} µs/prompt-token, n={len(clean[chunk])}")
    print(f"Chunk 128 / 1024: {costs[128] / costs[1024]:.5f}x")

    trials = defaultdict(list)
    for row in read_rows("capacity_trials.csv"):
        passed = passes_constraints(
            float(row["tbt_p99_ms"]),
            float(row["queue_p50_s"]),
            tbt_limit_ms=float(row["tbt_limit_ms"]),
            queue_limit_s=float(row["queue_limit_s"]),
        )
        if passed != (row["pass_joint"] == "True"):
            raise ValueError(f"Inconsistent threshold decision: {row['cohort']}, "
                             f"chunk {row['chunk']}, {row['qps']} req/s.")
        trials[row["cohort"], int(row["chunk"])].append((float(row["qps"]), passed))
    for (cohort, chunk), points in sorted(trials.items()):
        highest_pass = max(qps for qps, passed in points if passed)
        next_fail = min(qps for qps, passed in points if qps > highest_pass and not passed)
        print(f"{cohort}, chunk {chunk}: {highest_pass:.2f} pass / {next_fail:.2f} fail req/s")


if __name__ == "__main__":
    main()
