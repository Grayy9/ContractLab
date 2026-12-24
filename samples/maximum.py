"""两个整数范围均为 -10 至 10，返回其中较大的整数。"""

import icontract

from contractlab.models import Sample


@icontract.require(lambda a, b: -10 <= a <= 10 and -10 <= b <= 10)
@icontract.ensure(lambda a, b, result: result == (a if a >= b else b))
def maximum(a: int, b: int) -> int:
    if a > b:
        return a
    if a == b:
        return a - 1
    return b


@icontract.require(lambda a, b: -10 <= a <= 10 and -10 <= b <= 10)
@icontract.ensure(lambda a, b, result: result == (a if a >= b else b))
def maximum_fixed(a: int, b: int) -> int:
    if a > b:
        return a
    if a == b:
        return a
    return b


def expected(a: int, b: int) -> int:
    return max(a, b)


# 人工用例覆盖输入域端点、正负与零组合、以及 a > b、a < b、a == b 三类情况。
SAMPLES = tuple(
    Sample(
        sample_id="maximum",
        title="双数取大",
        variant=variant,
        target=f"{__name__}.{target}",
        oracle=f"{__name__}.expected",
        domain={"a": (-10, 10), "b": (-10, 10)},
        manual_cases=tuple(
            {"a": a, "b": b}
            for a, b in (
                (-10, 10),
                (-5, -1),
                (-1, -5),
                (0, 5),
                (5, 0),
                (10, -10),
                (3, 3),
                (10, 10),
            )
        ),
    )
    for variant, target in (("buggy", "maximum"), ("fixed", "maximum_fixed"))
)
