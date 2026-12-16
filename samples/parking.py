"""停车时长 0 至 240 分钟，0 分钟免费，每开始 30 分钟收费 5 元。"""

import icontract

from contractlab.models import Sample


@icontract.require(lambda minutes: 0 <= minutes <= 240)
@icontract.ensure(lambda minutes, result: result == (0 if minutes == 0 else ((minutes - 1) // 30 + 1) * 5))
def parking_fee(minutes: int) -> int:
    if minutes == 0:
        return 0
    blocks = minutes // 30 + 1
    return blocks * 5


@icontract.require(lambda minutes: 0 <= minutes <= 240)
@icontract.ensure(lambda minutes, result: result == (0 if minutes == 0 else ((minutes - 1) // 30 + 1) * 5))
def parking_fee_fixed(minutes: int) -> int:
    if minutes == 0:
        return 0
    blocks = (minutes - 1) // 30 + 1
    return blocks * 5


def expected(minutes: int) -> int:
    return len(range(0, minutes, 30)) * 5


# 人工用例取免费边界、首个计费分钟、首段中点、30 分钟临界及相邻值、多段中点与上限。
SAMPLES = tuple(
    Sample(
        sample_id="parking",
        title="停车计费",
        variant=variant,
        target=f"{__name__}.{target}",
        oracle=f"{__name__}.expected",
        domain={"minutes": (0, 240)},
        manual_cases=tuple({"minutes": m} for m in (0, 1, 15, 29, 30, 31, 75, 240)),
    )
    for variant, target in (("buggy", "parking_fee"), ("fixed", "parking_fee_fixed"))
)
