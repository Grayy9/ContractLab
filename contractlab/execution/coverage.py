"""从 coverage.py JSON 报告中筛选目标函数的行覆盖与分支覆盖。"""

from __future__ import annotations

import inspect
import json
import tempfile
import warnings
from collections.abc import Callable
from pathlib import Path
from typing import Any

import coverage

from contractlab.models import Arc, Coverage


def resolve_target_source(target: Callable[..., Any]) -> tuple[Path, str]:
    """穿透 icontract 等装饰器，定位真实源文件与函数限定名。"""
    unwrapped = inspect.unwrap(target)
    source = inspect.getsourcefile(unwrapped)
    if not source:
        raise ValueError(f"无法定位目标函数 {target!r} 的源文件")
    source_path = Path(source).resolve()
    func_key = getattr(unwrapped, "__qualname__", None) or unwrapped.__name__
    return source_path, func_key


def _to_arcs(raw: list[list[int]] | list[tuple[int, int]] | None) -> list[Arc]:
    if not raw:
        return []
    return [(int(start), int(end)) for start, end in raw]


def _match_file_entry(files: dict[str, Any], source_path: Path) -> dict[str, Any]:
    target = source_path.resolve()
    for raw_path, entry in files.items():
        if Path(raw_path).resolve() == target:
            return entry
    raise KeyError(f"coverage 报告中未找到源文件：{source_path}")


def extract_function_coverage(
    report_data: dict[str, Any],
    source_path: Path,
    function_key: str,
) -> Coverage:
    """只提取目标函数条目，排除同文件其他函数及模块级登记代码。"""
    file_entry = _match_file_entry(report_data.get("files", {}), source_path)
    functions = file_entry.get("functions", {})
    if function_key in functions:
        func_entry = functions[function_key]
    else:
        short_name = function_key.rsplit(".", 1)[-1]
        if short_name in functions:
            func_entry = functions[short_name]
        else:
            raise KeyError(
                f"coverage 报告中未找到函数 {function_key}（源文件：{source_path}）"
            )
    return Coverage(
        executed_lines=[int(line) for line in func_entry.get("executed_lines", [])],
        missing_lines=[int(line) for line in func_entry.get("missing_lines", [])],
        executed_branches=_to_arcs(func_entry.get("executed_branches")),
        missing_branches=_to_arcs(func_entry.get("missing_branches")),
    )


def build_function_coverage(
    measured: coverage.Coverage,
    source_path: Path,
    function_key: str,
) -> Coverage:
    """将本次独立采集的数据导出为临时 JSON 并提取目标函数覆盖。"""
    with tempfile.TemporaryDirectory() as directory:
        json_path = Path(directory) / "coverage.json"
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message="No data was collected.*", module="coverage")
            measured.json_report(morfs=[str(source_path)], outfile=str(json_path))
        report_data = json.loads(json_path.read_text(encoding="utf-8"))
    return extract_function_coverage(report_data, source_path, function_key)


def format_coverage(cov: Coverage) -> tuple[str, str]:
    """格式化语句与分支覆盖率；分母为零时显式标注。"""
    executed_lines = len(cov.executed_lines)
    total_lines = executed_lines + len(cov.missing_lines)
    line_text = f"{executed_lines}/{total_lines} 行" if total_lines else "无可执行语句"

    executed_branches = len(cov.executed_branches)
    total_branches = executed_branches + len(cov.missing_branches)
    branch_text = f"{executed_branches}/{total_branches} 条" if total_branches else "无分支"
    return line_text, branch_text
