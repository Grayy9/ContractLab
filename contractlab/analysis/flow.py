"""Build the flow of a registered function using original source line numbers."""

import ast
from dataclasses import dataclass

from contractlab.models import Branch, FunctionInfo


class SourceAnalysisError(ValueError):
    """样本路径或源码结构无法解析。"""


@dataclass(frozen=True)
class ControlFlow:
    branches: tuple[Branch, ...]
    links: dict[int, int]


def build_flow(function: ast.FunctionDef) -> ControlFlow:
    # The definition is the entry. Its negative line number denotes the exit.
    exit_line = -function.lineno
    branches = []
    links = {}

    def visit_block(body: list[ast.stmt], continuation: int) -> bool:
        """Return whether execution can reach the end of this block."""
        for index, statement in enumerate(body):
            line = statement.lineno
            following = body[index + 1].lineno if index + 1 < len(body) else continuation
            if line == following or line == function.lineno:
                raise SourceAnalysisError(f"第 {line} 行请将每条语句单独写一行")
            if isinstance(statement, (ast.Return, ast.Raise)):
                links[line] = exit_line
                return False
            if isinstance(statement, ast.If):
                yes = statement.body[0].lineno
                no = statement.orelse[0].lineno if statement.orelse else following
                if yes == line:
                    raise SourceAnalysisError(f"第 {line} 行请将条件与分支体分行书写")
                branches.append(Branch(line, ast.unparse(statement.test), yes, no))
                true_continues = visit_block(statement.body, following)
                false_continues = visit_block(statement.orelse, following)
                if not true_continues and not false_continues:
                    return False
            elif isinstance(statement, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.Expr, ast.Pass)):
                links[line] = following
            else:
                raise SourceAnalysisError(f"第 {line} 行暂不支持 {type(statement).__name__}")
        return True

    body = function.body[1:] if ast.get_docstring(function) is not None else function.body
    links[function.lineno] = body[0].lineno if body else exit_line
    visit_block(body, exit_line)
    return ControlFlow(tuple(branches), links)


def control_flow(info: FunctionInfo) -> ControlFlow:
    """Rebuild links from the stored snapshot even after the file has changed."""
    function = ast.parse(info.source).body[0]
    if not isinstance(function, ast.FunctionDef) or function.name != info.name:
        raise SourceAnalysisError(f"源码与 {info.name} 不一致")
    ast.increment_lineno(function, info.start_line - function.lineno)
    return build_flow(function)
