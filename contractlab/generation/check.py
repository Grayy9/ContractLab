"""CrossHair check invocation and counterexample extraction."""

import ast
from collections.abc import Callable
from inspect import Signature, signature
from pkgutil import resolve_name
import sys
from typing import Any

from contractlab.models import Case, Diagnostic, Sample

from .common import accepts, append_unique
from .cover import ToolCandidates
from .process import PROCESS_TIMEOUT_S, run_command

CONDITION_TIMEOUT_S = 2
COUNTEREXAMPLE_MARKER = "when calling "


def check_command(sample: Sample) -> list[str]:
    return [
        sys.executable,
        "-X",
        "utf8",
        "-m",
        "crosshair",
        "check",
        "--analysis_kind",
        "icontract",
        "--report_all",
        "--per_condition_timeout",
        str(CONDITION_TIMEOUT_S),
        sample.target,
    ]


def _extract_invocation(description: str) -> str:
    marker_at = description.find(COUNTEREXAMPLE_MARKER)
    if marker_at < 0:
        raise ValueError("消息中没有 when calling 反例")
    expression = description[marker_at + len(COUNTEREXAMPLE_MARKER) :].lstrip()
    depth = 0
    quote = ""
    escaped = False
    started = False
    for index, character in enumerate(expression):
        if quote:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == quote:
                quote = ""
            continue
        if character in {"'", '"'}:
            quote = character
        elif character == "(":
            depth += 1
            started = True
        elif character == ")":
            depth -= 1
            if started and depth == 0:
                return expression[: index + 1].strip()
            if depth < 0:
                break
    raise ValueError("反例调用缺少配对的右括号")


def _target_signature(sample: Sample) -> tuple[str, Signature]:
    target = resolve_name(sample.target)
    return target.__name__, signature(target)


def parse_counterexample(
    sample: Sample,
    description: str,
    *,
    target_name: str,
    target_signature: Signature,
) -> dict[str, object]:
    """Map a literal positional/keyword CrossHair call onto the target signature."""
    invocation = _extract_invocation(description)
    try:
        node = ast.parse(invocation, mode="eval").body
    except SyntaxError as error:
        raise ValueError(f"反例调用语法错误：{error.msg}") from error
    if not isinstance(node, ast.Call):
        raise ValueError("反例表达式不是函数调用")
    called_name = ast.unparse(node.func).split(".")[-1]
    if called_name != target_name:
        raise ValueError(f"反例函数名 {called_name} 与目标 {target_name} 不一致")

    positional: list[object] = []
    keywords: dict[str, object] = {}
    try:
        for argument in node.args:
            if isinstance(argument, ast.Starred):
                raise ValueError("不支持星号展开的位置参数")
            positional.append(ast.literal_eval(argument))
        for keyword in node.keywords:
            if keyword.arg is None:
                raise ValueError("不支持 ** 关键字展开")
            if keyword.arg in keywords:
                raise ValueError(f"关键字参数重复：{keyword.arg}")
            keywords[keyword.arg] = ast.literal_eval(keyword.value)
    except (SyntaxError, ValueError, TypeError) as error:
        raise ValueError(f"无法计算反例参数：{error}") from error

    try:
        bound = target_signature.bind(*positional, **keywords)
    except TypeError as error:
        raise ValueError(f"调用与目标签名不匹配：{error}") from error

    missing = [name for name in sample.domain if name not in bound.arguments]
    if missing:
        raise ValueError("反例缺少输入域参数：" + "、".join(missing))
    mapped = {name: bound.arguments[name] for name in sample.domain}
    if not accepts(sample, mapped):
        raise ValueError("反例参数类型或范围不在输入域内")
    return mapped


def parse_check_text(
    sample: Sample, stdout: str
) -> tuple[list[Case], list[Diagnostic]]:
    """Extract all parseable error-line counterexamples and isolate bad lines."""
    try:
        target_name, target_signature = _target_signature(sample)
    except Exception as error:
        return [], [
            Diagnostic(
                "check",
                "error",
                f"无法读取目标签名：{type(error).__name__}: {error}",
            )
        ]

    cases: list[Case] = []
    diagnostics: list[Diagnostic] = []
    seen: set[tuple[int, ...]] = set()
    for line_number, original in enumerate(stdout.splitlines(), start=1):
        if ": error: " not in original:
            continue
        description = original.split(": error: ", 1)[1]
        try:
            args = parse_counterexample(
                sample,
                description,
                target_name=target_name,
                target_signature=target_signature,
            )
        except ValueError as error:
            diagnostics.append(
                Diagnostic(
                    "check",
                    "error",
                    f"第 {line_number} 行无法解析反例：{error}；原文：{original}",
                )
            )
            continue
        append_unique(sample, cases, seen, args, ("check",))
    return cases, diagnostics


def check_cases(
    sample: Sample, *, runner: Callable[..., Any] | None = None
) -> ToolCandidates:
    run = run_command(
        check_command(sample), timeout=PROCESS_TIMEOUT_S, runner=runner
    )
    raw = run.message()
    if run.timed_out:
        return ToolCandidates(diagnostics=[Diagnostic("check", "timeout", raw)])
    if run.exception or run.returncode not in {0, 1}:
        return ToolCandidates(diagnostics=[Diagnostic("check", "error", raw)])

    cases, line_diagnostics = parse_check_text(sample, run.stdout)
    if run.returncode == 1:
        status = "counterexample" if cases else "error"
    else:
        output = f"{run.stdout}\n{run.stderr}"
        if "Not confirmed." in output or "contain no checkable functions" in output:
            status = "unknown"
        elif "Confirmed over all paths." in run.stdout:
            status = "ok"
        else:
            status = "unknown"
    return ToolCandidates(
        cases=cases,
        diagnostics=[Diagnostic("check", status, raw), *line_diagnostics],
    )
