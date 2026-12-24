"""折扣档位范围为 0 至 300，满 100 返 10，满 200 返 20。"""

import icontract

from contractlab.models import Sample


@icontract.require(lambda amount: 0 <= amount <= 300)
@icontract.ensure(
    lambda amount, result: result
    == (20 if amount >= 200 else 10 if amount >= 100 else 0)
)
def discount(amount: int) -> int:
    if amount < 100:
        return 0
    if amount > 200:
        return 20
    return 10


@icontract.require(lambda amount: 0 <= amount <= 300)
@icontract.ensure(
    lambda amount, result: result
    == (20 if amount >= 200 else 10 if amount >= 100 else 0)
)
def discount_fixed(amount: int) -> int:
    if amount < 100:
        return 0
    if amount >= 200:
        return 20
    return 10


def expected(amount: int) -> int:
    if amount < 100:
        return 0
    if amount < 200:
        return 10
    return 20


# 人工清单按规格在运行工具前冻结：输入域端点与两个档位边界及相邻值。
SAMPLES = tuple(
    Sample(
        sample_id="discount",
        title="折扣档位",
        variant=variant,
        target=f"{__name__}.{target}",
        oracle=f"{__name__}.expected",
        domain={"amount": (0, 300)},
        manual_cases=tuple(
            {"amount": amount} for amount in (0, 99, 100, 199, 200, 201, 300)
        ),
    )
    for variant, target in (("buggy", "discount"), ("fixed", "discount_fixed"))
)
