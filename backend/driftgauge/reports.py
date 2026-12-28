"""A report the person can download and choose to show a clinician.

It is produced only when they ask for it and is never transmitted anywhere by DriftGauge.
"""

from datetime import timedelta

from jinja2 import Environment, select_autoescape

from . import services
from .security import Identity

_TEMPLATE = Environment(autoescape=select_autoescape(default=True)).from_string("""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>DriftGauge report {{ d.as_of }}</title>
<style>
body{font:15px/1.5 system-ui,sans-serif;max-width:46rem;margin:2rem auto;padding:0 1rem;color:#16181d}
h1{font-size:1.5rem;margin-bottom:0}h2{font-size:1.1rem;margin-top:2rem;border-bottom:1px solid #d5d8de}
table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:.35rem .5rem;border-bottom:1px solid #e6e8ec;vertical-align:top}
.note{background:#f4f5f7;border-left:4px solid #5b6472;padding:.75rem 1rem;margin:1rem 0}
.muted{color:#5b6472}small{color:#5b6472}
</style></head><body>
<h1>DriftGauge personal report</h1>
<p class="muted">Prepared {{ d.as_of }} by the account holder, who chose to share it.
{% if d.demo %}<strong>Synthetic demonstration data.</strong>{% endif %}</p>
<div class="note"><strong>How to read this.</strong> {{ d.disclaimer }}
This report describes self-recorded and self-imported data compared with the same person's
own earlier data. It has not been clinically validated.</div>

<h2>Overview</h2>
<p>{% if d.drift.index is none %}There is not yet enough data to compare with a personal baseline.
{% else %}Drift index <strong>{{ d.drift.index }}</strong> of 100
(plausible range {{ d.drift.low }} to {{ d.drift.high }}), from {{ d.drift.assessed }} of
{{ d.drift.total_signals }} signals with enough data. {{ d.drift.pattern_text }}{% endif %}</p>
<p>{{ d.drift.self_report }}</p>

<h2>Signals</h2>
<table><tr><th>Signal</th><th>Last 7 days</th><th>Usual</th><th>What it shows</th></tr>
{% for s in d.signals %}<tr><td>{{ s.label }}<br><small>{{ s.unit }}</small></td>
{% if s.status == 'assessed' %}<td>{{ '%.2f'|format(s.recent_median) }}</td>
<td>{{ '%.2f'|format(s.baseline_median) }}</td>
<td>{{ s.summary }}<br><small>{{ s.confidence }}</small>
{% if s.direction != 'usual' %}<br><small>Other explanations to consider: {{ s.alternatives|join('; ') }}.</small>{% endif %}</td>
{% else %}<td colspan="2" class="muted">not assessed</td><td>{{ s.summary }}</td>{% endif %}</tr>
{% endfor %}</table>

<h2>Check-ins, last 28 days</h2>
{% if d.checkins %}<table><tr><th>Date</th><th>Mood</th><th>Energy</th><th>Sleep (h)</th><th>Activity (min)</th></tr>
{% for c in d.checkins %}<tr><td>{{ c.date }}</td><td>{{ c.mood if c.mood is not none else '–' }}</td>
<td>{{ c.energy if c.energy is not none else '–' }}</td><td>{{ c.sleep_hours if c.sleep_hours is not none else '–' }}</td>
<td>{{ c.activity_minutes if c.activity_minutes is not none else '–' }}</td></tr>{% endfor %}</table>
<p class="muted">{{ d.checkin_days }} of 28 days recorded. Days without an entry are missing, not zero.
Private notes are not included.</p>
{% else %}<p class="muted">No check-ins recorded in this period.</p>{% endif %}

<h2>What moved together</h2>
<p class="muted">{{ d.correlation_note }}</p>
<ul>{% for c in d.correlations %}<li>{{ c.label }}:
{% if c.rho is none %}{{ c.reason }}{% else %}rank correlation {{ '%.2f'|format(c.rho) }}
(95% range {{ '%.2f'|format(c.low) }} to {{ '%.2f'|format(c.high) }}, {{ c.n }} days){% endif %}</li>{% endfor %}</ul>

<h2>Method and limits</h2>
<p>Each signal's last 7 days are compared with the preceding 56 days using medians, after
removing weekly rhythm where history allows. A signal is assessed only with at least 21
baseline days and 4 recent days. A shift must be large, unlikely to be ordinary variation
after correcting for the number of signals checked, and present two days running. Text of
posts is never stored; tone comes from a fixed English word list and cannot read context.</p>
</body></html>""")


def build(idn: Identity) -> dict:
    data = services.dashboard(idn)
    today = idn.today()
    recent = services.load_checkins(idn, today - timedelta(days=27), today)
    data["checkins"] = [
        {"date": d.isoformat(), **{k: v for k, v in c.items() if k != "note"}}
        for d, c in recent.items()
    ]
    data["checkin_days"] = len(recent)
    for key in ("timeline", "heatmap", "alert"):
        data.pop(key, None)
    for c in data["correlations"]:
        c.pop("points", None)
    return data


def render_html(data: dict) -> str:
    return _TEMPLATE.render(d=data)
