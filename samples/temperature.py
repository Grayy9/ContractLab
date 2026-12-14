"""气温范围为 -30 至 50 摄氏度，18 至 26 摄氏度为舒适区间，含两端。"""

import icontract

from contractlab.models import Sample


@icontract.require(lambda celsius: -30 <= celsius <= 50)
@icontract.ensure(lambda celsius, result: result == (18 <= celsius <= 26))
def is_comfortable(celsius: int) -> bool:
    if celsius < 18:
        return False
    if celsius >= 26:
        return False
    return True


@icontract.require(lambda celsius: -30 <= celsius <= 50)
@icontract.ensure(lambda celsius, result: result == (18 <= celsius <= 26))
def is_comfortable_fixed(celsius: int) -> bool:
    if celsius < 18:
        return False
    if celsius > 26:
        return False
    return True


def expected(celsius: int) -> bool:
    return celsius in range(18, 27)


# 人工用例取输入域两端、舒适区间两端及相邻的区间外温度、区间中点。
SAMPLES = tuple(
    Sample(
        sample_id="temperature",
        title="温度是否舒适",
        variant=variant,
        target=f"{__name__}.{target}",
        oracle=f"{__name__}.expected",
        domain={"celsius": (-30, 50)},
        manual_cases=tuple({"celsius": t} for t in (-30, 17, 18, 22, 26, 27, 50)),
    )
    for variant, target in (("buggy", "is_comfortable"), ("fixed", "is_comfortable_fixed"))
)
