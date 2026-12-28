# Professional clinical validation plan

Status: **proposal for review by qualified clinicians. Nothing here has been carried out.**
DriftGauge has not been clinically validated and must not be presented as if it had.

## What DriftGauge claims, and what it does not

It claims only this: *"These measurements of yours are different from your own earlier
measurements, by this much, with this much uncertainty."*

It does not claim to detect, predict or rule out any condition or mood state. The
"elevated", "lower" and "stable" labels describe the direction in which several signals
moved together. They are context, shown as tentative, next to the person's own check-ins.

Validation therefore has to answer four questions, in this order.

## 1. Is the statistics honest? (analytical validity)

No clinicians needed. Can start now, on synthetic and consented data.

- **False alarm rate.** On series with no real change, how often does a "notable shift"
  appear? Measure per person-month, on synthetic series with realistic day-to-day
  correlation, and on real stable periods. Target: fewer than one false notable shift per
  person per six months. The code's own test covers independent noise only; correlated
  noise is the known weak point of the permutation test.
- **Sensitivity.** Inject shifts of known size and length. Report the smallest shift found
  in 80% of cases, and the delay in days.
- **Missing data.** Repeat with 20%, 40% and 60% of days removed, at random and in blocks.
  The tool should fall back to "not enough data", not to false signals.
- **Calibration.** Do the stated ranges contain the true value as often as they say?
- **Tone measure.** The word-list tone score is crude and English-only. Compare it with
  human ratings of a person's own posts. Decide whether it should stay.

Exit: a written report with the numbers above, and thresholds adjusted to meet the target.

## 2. Do the signals mean anything? (clinical validity)

Needs a clinical lead, ethics approval and consenting participants.

- **Design.** Prospective observational study, 6 to 12 months. Adults who already
  self-monitor mood, recruited through a clinical partner. DriftGauge runs silently: its
  output is recorded but not shown, so it cannot influence what it is compared with.
- **Reference.** Regular validated self-report scales chosen by the clinical lead, plus
  clinician assessment at set intervals. Assessors do not see DriftGauge output.
- **Analysis, fixed in advance.** Per person: agreement between notable shifts and change
  on the reference scales; proportion of shifts with no corresponding change; proportion
  of reference changes with no shift; lead or lag in days. Report with ranges, by
  subgroup, and report every participant for whom it did not work.
- **Proxies.** Test specifically whether "rapid-fire posting", "late-night posting" and
  "emphasis" relate to anything at all. If not, remove them.

Exit: the clinical lead decides which signals, if any, are fit to show, and with what words.

## 3. Does showing it help or harm? (usefulness and safety)

Only if stage 2 supports it.

- **Harms to look for.** Anxiety or preoccupation from alerts; false reassurance from a
  "stable" reading; changing medication or sleep on the tool's say-so; using it to
  monitor or pressure someone; reading the meal planner or study journal as treatment advice.
- **Design.** Staged pilot with a clinician contact for every participant, an agreed
  safety plan, and a stopping rule. Interviews as well as numbers.
- **Wording.** Test every sentence the tool can show with people with lived experience
  and with clinicians. The current wording rules are engineering's attempt, not theirs.

## 4. What is it, legally? (regulatory)

- Decide with regulatory counsel whether the intended purpose makes DriftGauge medical
  device software in each market. The answer depends on the claims made; the current
  claims are written to be descriptive, but intent and marketing count.
- The KMT study journal is a diary. If it ever compares phases or comments on a diet, it
  becomes something else. Keep it descriptive, and have this checked.
- Health data needs a completed impact assessment and a lawful basis per purpose.

## Study journal specifically

The N-of-1 journal shows phases side by side with missing days and ranges. It must not be
read as evidence that a diet did or did not work: phases differ in season, expectation and
many other things, and a single person's before-and-after proves nothing on its own. A
clinician should review the default questions, the list of other factors, and how adverse
experiences are recorded and escalated, before any real use.

## Who is needed

- A clinical lead (consultant psychiatrist or clinical psychologist) to own stages 2 and 3.
- A biostatistician to review stage 1 and fix the stage 2 analysis plan in advance.
- People with lived experience, paid, in design and wording review.
- An ethics committee and a data protection officer.
- Regulatory counsel.

## Until then

The product keeps to synthetic data in the demo, states in the interface and in every
report that it is not validated and does not diagnose, and makes no health claim anywhere.
