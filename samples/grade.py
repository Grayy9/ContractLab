"""成绩范围 0 至 100，达到 60 分即及格。"""

import icontract

from contractlab.models import Sample


@icontract.require(lambda score: 0 <= score <= 100)
@icontract.ensure(lambda score, result: result == (score >= 60))
def is_pass(score: int) -> bool:
    if score > 60:
        return True
    return False


@icontract.require(lambda score: 0 <= score <= 100)
@icontract.ensure(lambda score, result: result == (score >= 60))
def is_pass_fixed(score: int) -> bool:
    if score >= 60:
        return True
    return False


def expected(score: int) -> bool:
    return score in range(60, 101)


SAMPLES = tuple(
    Sample(
        sample_id="grade",
        title="成绩是否及格",
        variant=variant,
        target=f"{__name__}.{target}",
        oracle=f"{__name__}.expected",
        domain={"score": (0, 100)},
        manual_cases=({"score": 50}, {"score": 80}),
    )
    for variant, target in (("buggy", "is_pass"), ("fixed", "is_pass_fixed"))
)
