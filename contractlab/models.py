"""三个模块共用的数据类型。源码位置从 1 开始，耗时以秒为单位。"""

from dataclasses import dataclass, field
from typing import Literal

type Variant = Literal["buggy", "fixed"]
type Strategy = Literal["manual", "random", "symbolic"]
type Source = Literal["manual", "random", "cover", "check"]
type Value = int | bool
type Arguments = dict[str, int]
type Arc = tuple[int, int]


@dataclass(frozen=True)
class Sample:
    sample_id: str
    title: str
    variant: Variant
    target: str
    oracle: str
    domain: dict[str, tuple[int, int]]
    manual_cases: tuple[Arguments, ...]

    def accepts(self, args: Arguments) -> bool:
        return args.keys() == self.domain.keys() and all(
            type(args[name]) is int and low <= args[name] <= high
            for name, (low, high) in self.domain.items()
        )


@dataclass(frozen=True)
class Case:
    sample_id: str
    variant: Variant
    args: Arguments
    sources: tuple[Source, ...]


@dataclass(frozen=True)
class Contract:
    kind: Literal["require", "ensure"]
    line: int
    expression: str


@dataclass(frozen=True)
class Branch:
    line: int
    condition: str
    true_line: int
    false_line: int


@dataclass(frozen=True)
class FunctionInfo:
    module: str
    name: str
    parameters: dict[str, str]
    returns: str
    start_line: int
    end_line: int
    source: str
    contracts: tuple[Contract, ...]
    branches: tuple[Branch, ...]


@dataclass(frozen=True)
class Diagnostic:
    tool: Literal["cover", "check"]
    status: Literal["ok", "counterexample", "unknown", "timeout", "error"]
    message: str


@dataclass(frozen=True)
class GenerationResult:
    cases: list[Case]
    diagnostics: list[Diagnostic] = field(default_factory=list)
    elapsed_s: float = 0.0


@dataclass(frozen=True)
class CaseResult:
    case: Case
    expected: Value
    actual: Value | None
    verdict: Literal["pass", "fail", "violation", "error"]
    error: str | None = None
    elapsed_s: float = 0.0


@dataclass(frozen=True)
class Coverage:
    executed_lines: list[int]
    missing_lines: list[int]
    executed_branches: list[Arc]
    missing_branches: list[Arc]


@dataclass(frozen=True)
class ExecutionResult:
    results: list[CaseResult]
    coverage: Coverage | None = None
    elapsed_s: float = 0.0


@dataclass
class RunReport:
    run_id: str
    sample: Sample
    strategy: Strategy
    seed: int
    limit: int
    analysis: FunctionInfo | None = None
    generation: GenerationResult | None = None
    execution: ExecutionResult | None = None
    failed_stage: Literal["analysis", "generation", "execution", "reporting"] | None = None
    error: str | None = None
