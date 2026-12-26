# Privacy design and data map

## Principles

1. **The person's own data only.** Imports accept a person's own export of their own
   posts. Reposts, boosts, quoted lines, mentions and links are removed before analysis.
   There is no feature to look up, follow or analyse anyone else.
2. **Minimise.** The text of a post is turned into a handful of numbers and discarded in
   the same request. It is never written to the database or a log.
3. **Separate consent per purpose.** Nothing is stored until its purpose is switched on.
   Switching it off erases what it stored, immediately.
4. **The person is in control.** Full export, per-feature erase and account deletion are
   self-service. Reports and study exports are downloaded by the person and never sent.
5. **No profiling for others.** No advertising, no analytics trackers, no model training,
   no automatic sharing, no automated decisions about the person.

## What is stored

| Data | Purpose (consent) | Stored as | Leaves when |
| --- | --- | --- | --- |
| Epsilon ID user id | Finding the person's rows | Keyed hash only; the id itself is not stored | Account deleted |
| Name, email, password, profile picture | Sign-in | Not held by DriftGauge. Kept by Epsilon ID (Clerk) | Managed in Epsilon ID |
| Post features: time, length, tone score, emphasis, engagement counts | `activity_import` | Time in clear, the rest encrypted | Consent withdrawn, import deleted, account deleted |
| Post text | none | **Not stored** | — |
| Check-ins: mood, energy, sleep, activity, note | `checkins` | Date in clear, the rest encrypted | Consent withdrawn, entry deleted, account deleted |
| Alerts and weekly summaries | derived | Encrypted | With the data they derive from |
| Memoir chapters and revisions | `memoir` | Encrypted | Erased by the writer, consent withdrawn, account deleted |
| Study plan and entries | `study_journal` | Date in clear, the rest encrypted | Erased, consent withdrawn, account deleted |
| Menus, preferences, allergies, grocery lists | `meal_planning` | Date in clear, the rest encrypted | Erased, consent withdrawn, account deleted |
| Consent history | Accountability | In clear (purpose and times only) | Account deleted |
| Audit trail of actions on the data | Accountability | In clear (action names and counts only) | Account deleted |
| Erasure receipt | Proof that erasure ran | Random id, time, row count. No identifier | Kept |

Dates are kept in clear so the database can select a time range. Everything that says
something about the person on that date is encrypted.

## Rights under the GDPR, and where they are met

| Right | How |
| --- | --- |
| Access and portability (Art. 15, 20) | Privacy → Download my data: one JSON file with everything |
| Erasure (Art. 17) | Privacy → Delete my account; or erase a single feature |
| Withdraw consent (Art. 7) | Privacy → Turn off and erase, per purpose |
| Rectification (Art. 16) | Every entry is editable by the person |
| Restriction and objection (Art. 18, 21) | Alerts and weekly summaries can be switched off |
| No solely automated decisions (Art. 22) | None are made; signals are information for the person only |

Mood, sleep and study data are health data (Art. 9). The lawful basis is explicit consent,
recorded per purpose with the policy version. A data protection impact assessment is
required before any real person's data is processed; `threat-model.md` is an input to it.

## Not yet done

- A written privacy notice and a completed impact assessment.
- A processor agreement and region choice for hosting.
- Removal of erased accounts from backups is by expiry (30 days), not active.
- Connectors to platform APIs. Only file exports are supported; OAuth connectors must
  request the narrowest scope that reads the person's own posts and nothing else.
