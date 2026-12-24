"""加载样本目标函数与参考函数，按输入顺序逐例回放并判定结果。"""

from __future__ import annotations

import time
from collections.abc import Callable
from pkgutil import resolve_name
from typing import Any

import coverage
import icontract

from contractlab.execution.coverage import (
    build_function_coverage,
    resolve_target_source,
)
from contractlab.models import Case, CaseResult, ExecutionResult, Sample, Value


def _load_callable(path: str, role: str, sample: Sample) -> Callable[..., Any]:
    if not path or ("." not in path and ":" not in path):
        raise ValueError(
            f"无法加载 {sample.sample_id}/{sample.variant} 的 {role}：无效路径 {path!r}"
        )
    try:
        resolved = resolve_name(path)
    except Exception as error:
        raise RuntimeError(
            f"无法加载 {sample.sample_id}/{sample.variant} 的 {role} ({path})：{error}"
        ) from error
    if not callable(resolved):
        raise TypeError(
            f"{sample.sample_id}/{sample.variant} 的 {role} ({path}) 不是可调用对象"
        )
    return resolved


def _validate_case(sample: Sample, case: Case, index: int) -> None:
    if case.sample_id != sample.sample_id or case.variant != sample.variant:
        raise ValueError(
            f"第 {index} 条用例 ({case.sample_id}/{case.variant}, args={case.args!r}) "
            f"与目标样本 {sample.sample_id}/{sample.variant} 不匹配"
        )
    if not sample.accepts(case.args):
        raise ValueError(
            f"第 {index} 条用例参数超出样本 {sample.sample_id}/{sample.variant} 的输入域："
            f"args={case.args!r}"
        )


def _evaluate_oracle(
    oracle: Callable[..., Any], sample: Sample, case: Case
) -> Value:
    try:
        expected = oracle(**dict(case.args))
    except Exception as error:
        raise RuntimeError(
            f"参考函数 {sample.oracle} 执行失败"
            f"（样本 {sample.sample_id}/{sample.variant}，参数 {case.args!r}）："
            f"{type(error).__name__}: {error}"
        ) from error
    if type(expected) not in (int, bool):
        raise TypeError(
            f"参考函数 {sample.oracle} 返回了不支持的类型 {type(expected).__name__}"
            f"（样本 {sample.sample_id}/{sample.variant}，参数 {case.args!r}）"
        )
    return expected


def _run_case(
    target: Callable[..., Any],
    oracle: Callable[..., Any],
    sample: Sample,
    case: Case,
    measured: coverage.Coverage,
) -> CaseResult:
    expected = _evaluate_oracle(oracle, sample, case)
    measured.start()
    started = time.perf_counter()
    try:
        actual = target(**dict(case.args))
    except icontract.ViolationError as error:
        elapsed = time.perf_counter() - started
        message = str(error) or repr(error)
        return CaseResult(
            case=case,
            expected=expected,
            actual=None,
            verdict="violation",
            error=message,
            elapsed_s=elapsed,
        )
    except Exception as error:
        elapsed = time.perf_counter() - started
        detail = str(error).strip()
        prefix = f"{type(error).__name__}: {detail}" if detail else type(error).__name__
        return CaseResult(
            case=case,
            expected=expected,
            actual=None,
            verdict="error",
            error=f"{prefix} | args={case.args!r}",
            elapsed_s=elapsed,
        )
    else:
        elapsed = time.perf_counter() - started
    finally:
        measured.stop()
    matched = type(actual) is type(expected) and actual == expected
    return CaseResult(
        case=case,
        expected=expected,
        actual=actual,
        verdict="pass" if matched else "fail",
        error=None,
        elapsed_s=elapsed,
    )


def replay(sample: Sample, cases: list[Case]) -> ExecutionResult:
    """按输入顺序回放所有用例，隔离单条目标异常并独立采集函数级覆盖率。"""
    started = time.perf_counter()
    target = _load_callable(sample.target, "target", sample)
    oracle = _load_callable(sample.oracle, "oracle", sample)
    for index, case in enumerate(cases):
        _validate_case(sample, case, index)
    source_path, func_key = resolve_target_source(target)
    measured = coverage.Coverage(
        branch=True,
        data_file=None,
        config_file=False,
        include=[str(source_path)],
    )
    if cases:
        results = [_run_case(target, oracle, sample, case, measured) for case in cases]
    else:
        # 空输入仍需初始化分支采集上下文，使 missing_lines 与 missing_branches 完整。
        measured.start()
        measured.stop()
        results = []
    cov = build_function_coverage(measured, source_path, func_key)
    return ExecutionResult(
        results=results,
        coverage=cov,
        elapsed_s=time.perf_counter() - started,
    )
