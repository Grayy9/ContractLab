"""读取样本文件的 AST，保留与 coverage.py 一致的绝对行号。"""

import ast
import tokenize
from importlib.util import find_spec
from pathlib import Path

from contractlab.analysis.flow import SourceAnalysisError, build_flow
from contractlab.models import Contract, FunctionInfo, Sample


def analyze(sample: Sample) -> FunctionInfo:
    module, _, name = sample.target.rpartition(".")
    if not module or not name:
        raise SourceAnalysisError(f"无效目标 {sample.target}")
    try:
        spec = find_spec(module)
    except (ImportError, ValueError) as error:
        raise SourceAnalysisError(f"无法定位模块 {module}") from error
    if not spec or not spec.origin:
        raise SourceAnalysisError(f"找不到模块 {module}")
    return analyze_path(spec.origin, name, module=module)


def _contracts(function: ast.FunctionDef) -> tuple[Contract, ...]:
    contracts = []
    for decorator in function.decorator_list:
        if not isinstance(decorator, ast.Call):
            continue
        name = ast.unparse(decorator.func)
        if name not in {"icontract.require", "icontract.ensure", "require", "ensure"}:
            continue
        condition = next((k.value for k in decorator.keywords if k.arg == "condition"), None)
        if decorator.args:
            condition = decorator.args[0]
        if condition is None:
            raise SourceAnalysisError(f"第 {decorator.lineno} 行缺少契约表达式")
        kind = "require" if name.endswith("require") else "ensure"
        contracts.append(Contract(kind, decorator.lineno, ast.unparse(condition)))
    return tuple(contracts)


def analyze_path(path: str | Path, function_name: str, *, module: str = "") -> FunctionInfo:
    path = Path(path)
    try:
        with tokenize.open(path) as source_file:
            source = source_file.read()
        tree = ast.parse(source, filename=str(path))
    except SyntaxError as error:
        raise SourceAnalysisError(f"{path.name}:{error.lineno}:{error.offset} {error.msg}") from error
    except (OSError, UnicodeError) as error:
        raise SourceAnalysisError(f"无法读取 {path.name}") from error

    function = next((node for node in tree.body if isinstance(node, ast.FunctionDef)
                     and node.name == function_name), None)
    if function is None:
        raise SourceAnalysisError(f"{path.name} 中找不到顶层函数 {function_name}")
    first_line = min([function.lineno, *(dec.lineno for dec in function.decorator_list)])
    end_line = function.end_lineno or function.lineno
    args = function.args
    return FunctionInfo(
        module=module or path.stem,
        name=function.name,
        parameters={
            arg.arg: ast.unparse(arg.annotation) if arg.annotation else ""
            for arg in (*args.posonlyargs, *args.args, *args.kwonlyargs)
        },
        returns=ast.unparse(function.returns) if function.returns else "",
        start_line=function.lineno,
        end_line=end_line,
        source="\n".join(source.splitlines()[first_line - 1:end_line]),
        contracts=_contracts(function),
        branches=build_flow(function).branches,
    )
