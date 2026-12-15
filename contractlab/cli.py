"""Run registered samples from the command line, using the same pipeline as the UI."""

import argparse
import sys
from collections.abc import Iterator
from pathlib import Path

from contractlab.analysis import analyze
from contractlab.batch import save_batch
from contractlab.models import RunReport, Sample, Variant
from contractlab.pipeline import STRATEGIES, describe_error, run_pair, run_sample
from samples import catalog


EXPERIMENT_SAMPLES = ("temperature", "discount", "clamp", "parking", "maximum")


def _runs(
    samples: dict[tuple[str, Variant], Sample], options: argparse.Namespace
) -> Iterator[tuple[RunReport, ...]]:
    if options.experiment:
        for sample_id in EXPERIMENT_SAMPLES:
            for strategy in STRATEGIES:
                seeds = range(10) if strategy == "random" else (0,)
                for seed in seeds:
                    yield run_pair(samples[sample_id, "buggy"], samples[sample_id, "fixed"],
                                   strategy, seed, 10)
        return
    params = options.strategy, options.seed, options.limit
    if options.variant == "both":
        yield run_pair(samples[options.sample, "buggy"], samples[options.sample, "fixed"], *params)
    else:
        yield (run_sample(samples[options.sample, options.variant], *params),)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ContractLab 函数分析与配对实验")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--analyze", action="store_true", help="只查看源码位置、契约和分支")
    mode.add_argument("--experiment", action="store_true", help="五组样本按固定计划进行 60 轮配对")
    parser.add_argument("--sample", help="登记的样本 ID，默认为 grade")
    parser.add_argument("--variant", choices=("buggy", "fixed", "both"), help="默认为 buggy")
    parser.add_argument("--strategy", choices=STRATEGIES, help="默认为 manual")
    parser.add_argument("--seed", type=int, help="非负随机种子，默认为 0")
    parser.add_argument("--limit", type=int, help="每轮输入上限，默认为 10")
    parser.add_argument("--output", type=Path, default=Path("runs"))
    options = parser.parse_args(argv)
    if options.experiment and any(value is not None for value in (
        options.sample, options.variant, options.strategy, options.seed, options.limit
    )):
        parser.error("正式实验使用固定的样本、版本、策略、种子和预算")
    options.sample = options.sample or "grade"
    options.variant = options.variant or "buggy"
    options.strategy = options.strategy or "manual"
    options.seed = 0 if options.seed is None else options.seed
    options.limit = 10 if options.limit is None else options.limit
    if options.seed < 0 or options.limit < 1:
        parser.error("seed 须为非负整数，limit 须为正整数")

    def skipped(module: str, error: Exception) -> None:
        print(f"已跳过 {module}。{describe_error(error)}", file=sys.stderr)

    try:
        samples = catalog(on_error=skipped)
        ids = EXPERIMENT_SAMPLES if options.experiment else (options.sample,)
        versions = ("buggy", "fixed") if options.experiment or options.variant == "both" else (options.variant,)
        missing = [f"{s}/{v}" for s in ids for v in versions if (s, v) not in samples]
        if missing:
            parser.error("缺少样本 " + "、".join(missing))
        if options.analyze:
            for version in versions:
                info = analyze(samples[options.sample, version])
                print(f"{info.module}.{info.name}  L{info.start_line}–{info.end_line}")
                for contract in info.contracts:
                    print(f"L{contract.line} {contract.kind}  {contract.expression}")
                for branch in info.branches:
                    print(f"L{branch.line} {branch.condition}  真 → {branch.true_line}  假 → {branch.false_line}")
            return 0
        manifest, entries = save_batch(_runs(samples, options), options.output)
    except (OSError, ValueError, ImportError, SyntaxError) as error:
        print(error, file=sys.stderr)
        return 1

    for entry in entries:
        label = f"{entry['sample_id']}/{entry['variant']} {entry['strategy']} seed={entry['seed']}"
        if entry["failed_stage"]:
            print(f"{label}  {entry['failed_stage']}  {entry['error']}", file=sys.stderr)
        else:
            print(f"{label}  {entry['run_id']}")
    print(f"批次清单 {manifest}")
    return int(any(entry["failed_stage"] for entry in entries))


if __name__ == "__main__":
    raise SystemExit(main())
