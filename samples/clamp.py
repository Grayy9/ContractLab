"""输入 -50 至 150，输出限制在 -10 至 100。"""

import icontract

from contractlab.models import Sample


@icontract.require(lambda value: -50 <= value <= 150)
@icontract.ensure(lambda value, result: result == min(max(value, -10), 100))
def clamp(value: int) -> int:
    if value < -10:
        return -10
    if value > 100:
        return 99
    return value


@icontract.require(lambda value: -50 <= value <= 150)
@icontract.ensure(lambda value, result: result == min(max(value, -10), 100))
def clamp_fixed(value: int) -> int:
    if value < -10:
        return -10
    if value > 100:
        return 100
    return value


def expected(value: int) -> int:
    if value < -10:
        return -10
    if value > 100:
        return 100
    return value


# 人工清单在运行工具前冻结：覆盖两端、夹取边界及边界两侧。
SAMPLES = tuple(
    Sample(
        sample_id="clamp",
        title="整数限幅",
        variant=variant,
        target=f"{__name__}.{target}",
        oracle=f"{__name__}.expected",
        domain={"value": (-50, 150)},
        manual_cases=tuple(
            {"value": value}
            for value in (-50, -11, -10, 0, 99, 100, 101, 150)
        ),
    )
    for variant, target in (("buggy", "clamp"), ("fixed", "clamp_fixed"))
)
