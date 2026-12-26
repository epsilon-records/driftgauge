"""Plain-language explanations. Wording rules for this file:

Describe data, never the person's health. No diagnosis, no advice about medication or
treatment, no instruction to act. Always say how sure we are and what else could explain it.
"""

from .drift import Signal
from .metrics import METRICS

DISCLAIMER = (
    "DriftGauge compares your own data with your own past. It does not diagnose, cannot "
    "detect any condition and is not a substitute for professional care. Do not change "
    "medication or treatment because of anything shown here. If you are worried about how "
    "you feel, talk to someone you trust or a health professional; in an emergency contact "
    "your local emergency number."
)

PATTERN_TEXT = {
    "stable": "Your signals are within your own usual range.",
    "elevated": (
        "Several signals moved together in the direction that, in your data, goes with more "
        "activity and energy than usual. This is tentative context, not a conclusion."
    ),
    "lower": (
        "Several signals moved together in the direction that, in your data, goes with less "
        "activity and energy than usual. This is tentative context, not a conclusion."
    ),
    "mixed": "Some signals moved away from your usual range, without a common direction.",
}


def _fmt(value: float, decimals: int) -> str:
    return f"{value:.{decimals}f}"


def explain_signal(signal: Signal) -> dict:
    metric = METRICS[signal.key]
    out = {
        "key": signal.key,
        "label": metric.label,
        "unit": metric.unit,
        "source": metric.source,
        "measures": metric.measures,
        "alternatives": list(metric.alternatives),
        **signal.to_dict(),
    }
    if signal.status != "assessed":
        out["summary"] = f"Not assessed yet. {signal.reason}"
        out["direction"] = None
        return out
    d = metric.decimals
    direction = "higher" if signal.effect > 0 else "lower"
    out["direction"] = direction if signal.flagged else "usual"
    recent, usual = _fmt(signal.recent_median, d), _fmt(signal.baseline_median, d)
    span = f"{_fmt(signal.baseline_low, d)} to {_fmt(signal.baseline_high, d)}"
    if signal.flagged:
        out["summary"] = (
            f"{metric.label} over the last 7 days was {direction} than your usual: a typical "
            f"day was {recent} against your usual {usual} (most of your days fall between "
            f"{span})."
        )
    else:
        out["summary"] = (
            f"{metric.label} is within your usual range: a typical recent day was {recent}, "
            f"your usual is {usual}."
        )
    out["confidence"] = (
        f"Based on {signal.recent_days} recent days and {signal.baseline_days} earlier days. "
        f"The shift is {abs(signal.effect):.1f} times your normal day-to-day variation "
        f"(plausible range {signal.effect_low:.1f} to {signal.effect_high:.1f}); about "
        f"{signal.q_value:.0%} chance this is ordinary variation after accounting for all "
        f"signals checked."
        + (" Weekly rhythm was taken into account." if signal.weekday_adjusted else "")
        + ("" if signal.persistent or not signal.flagged
           else " It has not yet held for two days in a row, so it does not count as a shift.")
    )
    return out


def self_report_context(signals: dict[str, Signal]) -> str:
    """Link the picture to what the person themselves recorded, when they did."""
    mood, energy = signals["mood"], signals["energy"]
    parts = []
    for s in (mood, energy):
        if s.status == "assessed":
            label = METRICS[s.key].label.lower()
            parts.append(
                f"your {label}s were typically {s.recent_median:.1f} against your usual "
                f"{s.baseline_median:.1f}"
            )
    if not parts:
        return (
            "You have not recorded enough check-ins to compare this with how you felt. Your "
            "own account matters more than any signal here."
        )
    return "In your own check-ins over the same days, " + " and ".join(parts) + "."
