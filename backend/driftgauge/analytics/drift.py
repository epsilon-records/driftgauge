"""Compare the last week with the person's own earlier weeks.

Design choices, each there to keep false alarms rare and uncertainty visible:

* Robust statistics. Medians and the median absolute deviation, so one unusual day
  cannot create or hide a shift.
* Minimum data. A signal is not assessed without enough baseline days and enough recent
  days. "Not enough data" is a normal, visible result.
* Weekday adjustment. Weekly rhythm is removed when there is enough history to estimate it.
* Two gates. A shift must be large (effect size) and unlikely by chance (permutation test),
  with the false discovery rate controlled across all signals assessed together.
* Persistence. The same shift must also hold when measured one day earlier.
* Uncertainty. Every effect carries a bootstrap interval and the number of days behind it.

Daily values are correlated from one day to the next, which makes permutation p-values
somewhat optimistic. The effect-size gate and the persistence rule are there to offset
that; docs/clinical-validation-plan.md describes how the residual error rate is measured.
"""

import zlib
from dataclasses import asdict, dataclass

import numpy as np

from .metrics import METRICS

RECENT_DAYS = 7
BASELINE_DAYS = 56
MIN_BASELINE = 21
MIN_RECENT = 4
MIN_WEEKDAY_OBS = 3
PERMUTATIONS = 2000
BOOTSTRAPS = 1000
FDR = 0.05
EFFECT_CAP = 3.0
MIN_ASSESSED_FOR_INDEX = 3


@dataclass
class Signal:
    key: str
    status: str  # "assessed" or "insufficient_data"
    reason: str | None = None
    baseline_days: int = 0
    recent_days: int = 0
    baseline_median: float | None = None
    baseline_low: float | None = None
    baseline_high: float | None = None
    recent_median: float | None = None
    effect: float | None = None
    effect_low: float | None = None
    effect_high: float | None = None
    p_value: float | None = None
    q_value: float | None = None
    weekday_adjusted: bool = False
    flagged: bool = False
    persistent: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


def _scale(values: np.ndarray) -> float:
    mad = float(np.median(np.abs(values - np.median(values)))) * 1.4826
    if mad > 0:
        return mad
    q75, q25 = np.percentile(values, [75, 25])
    if q75 > q25:
        return float(q75 - q25) / 1.349
    return float(np.std(values))


def _windows(values: np.ndarray, end: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Split into baseline and recent windows ending at index `end` (inclusive)."""
    recent_start = end - RECENT_DAYS + 1
    base_start = max(recent_start - BASELINE_DAYS, 0)
    base_idx = np.arange(base_start, max(recent_start, 0))
    recent_idx = np.arange(max(recent_start, 0), end + 1)
    return values[base_idx], base_idx, values[recent_idx], recent_idx


def assess(key: str, values: np.ndarray, weekdays: np.ndarray, end: int) -> Signal:
    base, base_idx, recent, recent_idx = _windows(values, end)
    base_ok, recent_ok = ~np.isnan(base), ~np.isnan(recent)
    signal = Signal(key, "insufficient_data", baseline_days=int(base_ok.sum()),
                    recent_days=int(recent_ok.sum()))
    if signal.baseline_days < MIN_BASELINE:
        signal.reason = f"Needs {MIN_BASELINE} days of history; {signal.baseline_days} so far."
        return signal
    if signal.recent_days < MIN_RECENT:
        signal.reason = (
            f"Needs {MIN_RECENT} of the last {RECENT_DAYS} days; {signal.recent_days} recorded."
        )
        return signal

    b, r = base[base_ok], recent[recent_ok]
    b_wd, r_wd = weekdays[base_idx][base_ok], weekdays[recent_idx][recent_ok]
    signal.baseline_median = float(np.median(b))
    signal.recent_median = float(np.median(r))
    low, high = np.percentile(b, [10, 90])
    signal.baseline_low, signal.baseline_high = float(low), float(high)

    # Remove weekly rhythm when every weekday has been seen often enough.
    if all((b_wd == d).sum() >= MIN_WEEKDAY_OBS for d in range(7)):
        offsets = np.array([np.median(b[b_wd == d]) for d in range(7)]) - np.median(b)
        b, r = b - offsets[b_wd], r - offsets[r_wd]
        signal.weekday_adjusted = True

    scale = _scale(b)
    if scale == 0:
        signal.reason = "Your history shows no variation here, so a shift cannot be sized."
        return signal

    rng = np.random.default_rng(zlib.crc32(f"{key}:{end}".encode()))
    observed = float(np.median(r) - np.median(b))
    pooled = np.concatenate([b, r])
    n = len(r)
    # Sorting random keys row by row gives independent shuffles far faster than permuting.
    shuffled = pooled[np.argsort(rng.random((PERMUTATIONS, len(pooled))), axis=1)]
    diffs = np.median(shuffled[:, :n], axis=1) - np.median(shuffled[:, n:], axis=1)
    exceed = int((np.abs(diffs) >= abs(observed) - 1e-12).sum())
    boots = (
        np.median(rng.choice(r, (BOOTSTRAPS, len(r))), axis=1)
        - np.median(rng.choice(b, (BOOTSTRAPS, len(b))), axis=1)
    ) / scale

    signal.status = "assessed"
    signal.effect = float(observed / scale)
    signal.effect_low, signal.effect_high = (float(x) for x in np.percentile(boots, [5, 95]))
    signal.p_value = float((exceed + 1) / (PERMUTATIONS + 1))
    return signal


def _adjust(signals: list[Signal]) -> None:
    """Benjamini-Hochberg false discovery rate across the signals assessed together."""
    assessed = sorted((s for s in signals if s.status == "assessed"), key=lambda s: s.p_value)
    m, running = len(assessed), 1.0
    for rank in range(m, 0, -1):
        s = assessed[rank - 1]
        running = min(running, s.p_value * m / rank)
        s.q_value = float(running)


def _evaluate_once(series: dict[str, np.ndarray], weekdays: np.ndarray, end: int,
                   min_effect: float) -> dict[str, Signal]:
    signals = [assess(key, series[key], weekdays, end) for key in METRICS]
    _adjust(signals)
    for s in signals:
        s.flagged = bool(
            s.status == "assessed" and abs(s.effect) >= min_effect and s.q_value <= FDR
        )
    return {s.key: s for s in signals}


def pattern(signals: dict[str, Signal]) -> str:
    """Name the overall shape of the persistent shifts, as tentative context only."""
    shifts = [s for s in signals.values() if s.persistent]
    if not shifts:
        return "stable"
    elevated = sum(1 for s in shifts if np.sign(s.effect) == METRICS[s.key].elevated_sign != 0)
    lower = sum(1 for s in shifts if np.sign(s.effect) == METRICS[s.key].lower_sign != 0)
    if elevated >= 2 and elevated > lower:
        return "elevated"
    if lower >= 2 and lower > elevated:
        return "lower"
    return "mixed"


def evaluate(series: dict[str, np.ndarray], weekdays: np.ndarray, min_effect: float = 1.5,
             min_signals: int = 2) -> dict:
    """Assess every signal as of the last day in the series."""
    end = len(weekdays) - 1
    today = _evaluate_once(series, weekdays, end, min_effect)
    if end >= 1:
        yesterday = _evaluate_once(series, weekdays, end - 1, min_effect)
        for key, s in today.items():
            y = yesterday[key]
            s.persistent = bool(
                s.flagged and y.flagged and np.sign(s.effect) == np.sign(y.effect)
            )

    assessed = [s for s in today.values() if s.status == "assessed"]
    index = low = high = None
    if len(assessed) >= MIN_ASSESSED_FOR_INDEX:
        def capped(x: float) -> float:
            return min(abs(x), EFFECT_CAP) / EFFECT_CAP

        index = 100 * float(np.mean([capped(s.effect) for s in assessed]))
        # Interval: smallest and largest magnitude consistent with each signal's own interval.
        low = 100 * float(np.mean([
            0.0 if s.effect_low <= 0 <= s.effect_high
            else min(capped(s.effect_low), capped(s.effect_high)) for s in assessed
        ]))
        high = 100 * float(np.mean([
            max(capped(s.effect_low), capped(s.effect_high)) for s in assessed
        ]))
    persistent = [s.key for s in today.values() if s.persistent]
    return {
        "signals": today,
        "drift_index": index,
        "drift_low": low,
        "drift_high": high,
        "assessed": len(assessed),
        "persistent": persistent,
        "notable": len(persistent) >= min_signals,
        "pattern": pattern(today),
    }


def spearman(x: np.ndarray, y: np.ndarray, min_pairs: int = 14) -> dict:
    """Rank correlation with a 95% interval. Describes co-movement, never cause."""
    ok = ~np.isnan(x) & ~np.isnan(y)
    n = int(ok.sum())
    if n < min_pairs:
        return {"n": n, "rho": None, "low": None, "high": None,
                "reason": f"Needs {min_pairs} days with both values; {n} so far."}

    def ranks(v: np.ndarray) -> np.ndarray:
        order = np.argsort(v, kind="stable")
        out = np.empty(len(v))
        out[order] = np.arange(len(v))
        for value in np.unique(v):  # average ranks for ties
            tie = v == value
            out[tie] = out[tie].mean()
        return out

    rx, ry = ranks(x[ok]), ranks(y[ok])
    if rx.std() == 0 or ry.std() == 0:
        return {"n": n, "rho": None, "low": None, "high": None,
                "reason": "One of the two values never changed."}
    rho = float(np.clip(np.corrcoef(rx, ry)[0, 1], -0.999999, 0.999999))
    z, se = np.arctanh(rho), 1.03 / np.sqrt(n - 3)
    return {"n": n, "rho": rho, "low": float(np.tanh(z - 1.96 * se)),
            "high": float(np.tanh(z + 1.96 * se)), "reason": None}
