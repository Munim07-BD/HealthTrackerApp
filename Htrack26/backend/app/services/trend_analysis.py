"""Rule-based trend detection over one test's values, oldest first.

The output describes *possible* trends for a clinician to judge. It is never a
diagnosis. Reference ranges are not stored yet, so there is no out-of-range rule.
"""

from dataclasses import dataclass, field

RISING = "rising"
FALLING = "falling"
SUDDEN_CHANGE = "sudden change"
STABLE = "stable"
NOT_ENOUGH_DATA = "not enough data"

MIN_STREAK = 2          # consecutive rises/falls that count as a trend
MIN_FIT = 0.6           # R² needed before a slope counts
MIN_RELATIVE_MOVE = 0.05
SUDDEN_JUMP = 0.25      # change since the previous value, relative to it


@dataclass(frozen=True)
class Rule:
    rule: str
    fired: bool
    detail: str


@dataclass(frozen=True)
class TrendResult:
    label: str
    rules: list[Rule] = field(default_factory=list)

    @property
    def is_concerning(self) -> bool:
        return self.label in (RISING, FALLING, SUDDEN_CHANGE)


def _streak(values: list[float], rising: bool) -> int:
    count = 0
    for previous, current in zip(reversed(values[:-1]), reversed(values[1:])):
        if (current > previous) if rising else (current < previous):
            count += 1
        else:
            break
    return count


def _fit(values: list[float]) -> tuple[float, float]:
    """Least-squares slope per report and R² of the fit."""
    n = len(values)
    mean_x = (n - 1) / 2
    mean_y = sum(values) / n
    sxx = sum((x - mean_x) ** 2 for x in range(n))
    sxy = sum((x - mean_x) * (y - mean_y) for x, y in enumerate(values))
    syy = sum((y - mean_y) ** 2 for y in values)
    slope = sxy / sxx
    r2 = (sxy * sxy) / (sxx * syy) if syy else 0.0
    return slope, r2


def _relative(change: float, base: float) -> float | None:
    return change / abs(base) if base else None


def analyze(values: list[float]) -> TrendResult:
    if len(values) < 2:
        return TrendResult(NOT_ENOUGH_DATA, [Rule("Data", False, "At least 2 results are needed.")])

    rises, falls = _streak(values, rising=True), _streak(values, rising=False)
    slope, r2 = _fit(values)
    overall = _relative(values[-1] - values[0], values[0])
    jump = _relative(values[-1] - values[-2], values[-2])

    slope_fired = (
        len(values) >= 3
        and r2 >= MIN_FIT
        and overall is not None
        and abs(overall) >= MIN_RELATIVE_MOVE
    )
    jump_fired = jump is not None and abs(jump) >= SUDDEN_JUMP

    rules = [
        Rule("Consecutive rises", rises >= MIN_STREAK, f"{rises} in a row"),
        Rule("Consecutive falls", falls >= MIN_STREAK, f"{falls} in a row"),
        Rule(
            "Slope",
            slope_fired,
            f"{'Rising' if slope > 0 else 'Falling' if slope < 0 else 'Flat'}, "
            f"fit R² {r2:.2f}" + (f", {overall:+.0%} overall" if overall is not None else ""),
        ),
        Rule(
            "Sudden jump",
            jump_fired,
            f"{jump:+.0%} since previous result" if jump is not None else "Previous value is 0",
        ),
    ]

    if rises >= MIN_STREAK or (slope_fired and slope > 0):
        label = RISING
    elif falls >= MIN_STREAK or (slope_fired and slope < 0):
        label = FALLING
    elif jump_fired:
        label = SUDDEN_CHANGE
    else:
        label = STABLE
    return TrendResult(label, rules)
