# Threat model

Scope: the web app, the API, the database and the macOS client, as built in this
repository. Status: first pass by engineering, **awaiting independent security review**.

## What we protect

1. Health-related personal data: check-ins, study journal, meals, memoir, derived signals.
2. The fact that a person uses DriftGauge at all.
3. The integrity of what a person is shown. A false "notable shift" can frighten; a
   suppressed one can falsely reassure.

## Who might attack, and how

| # | Threat | What stops it | Left over |
| --- | --- | --- | --- |
| 1 | One user reads another's data through the API | Every personal table has forced row-level security keyed to the signed-in person. The API role owns nothing and cannot bypass it. Tested at the database and through the API | `users` and `sessions` are not under row-level security, so that sign-in can look an account up. No endpoint lists them |
| 2 | Database copied (backup theft, SQL injection, insider with read access) | Personal columns are AES-256-GCM under per-user keys, wrapped by a master key kept outside the database. Ciphertext is bound to its user and column | Dates, row counts and consent history are in clear, so activity patterns over time are visible |
| 3 | Master key stolen together with the database | Nothing. All data is readable | Keep the key in a secret manager with access logging, separate from backups. Rotation tool not yet written |
| 4 | Operator or developer reads data | Logs hold route templates only. No admin interface, no impersonation. Reading data needs both database access and the master key | Whoever holds both can read everything. Needs access control and logging at the operator |
| 5 | Session theft | HttpOnly, Secure, SameSite=Strict cookie; token stored only as a hash; 12-hour life; native client keeps it in the Keychain | No device list or "sign out everywhere". No second factor |
| 6 | Cross-site request forgery | SameSite=Strict, and every change needs a custom header a cross-site page cannot send. No CORS | — |
| 7 | Cross-site scripting | Svelte escapes output; content security policy allows only the app's own scripts; report template auto-escapes | Inline styles are allowed |
| 8 | Forged, stolen or replayed sign-in | Sign-in is Epsilon ID (Clerk) only; no password is held here. Each request's session token is checked for signature (RS256, instance keys), issuer, lifetime, not-before, session state and, for browsers, the page origin. Tokens live about a minute. Tests cover each refusal | A token stolen from a running device works until it expires; password strength, second factor and guessing limits are Epsilon ID settings |
| 9 | Hostile import file | 20 MB and 50,000 item limits; parsed as data only; text is never rendered back | A large file still costs CPU. No per-user quota yet |
| 10 | Someone imports another person's export to watch them | Third-party content is dropped; the product has no way to add a second person | It cannot be proven that an uploaded export belongs to the uploader. API connectors with the person's own sign-in would close this |
| 11 | Coercion: a partner, employer or insurer demands the report | Reports are created only by the person and never sent | A social risk software cannot remove. The interface says sharing is voluntary |
| 12 | Misleading output read as a diagnosis | Wording rules enforced by tests; uncertainty and other explanations beside every signal; minimum data thresholds; false discovery control | Not clinically validated. See the validation plan |
| 13 | Data kept after the person asked for erasure | Deletion removes every row and the wrapped key in one transaction; tested per table | Backups keep it until they expire |
| 14 | Optional AI feature leaks data to a provider | Off by default; needs an operator switch and a separate consent; no provider is wired in | When built: send derived numbers only, never text, under a no-training agreement |
| 15 | Dependency or image compromise | Locked dependencies; minimal images; containers run as non-root | No automated vulnerability scanning or image signing yet |
| 16 | Default or committed credentials reused in a real deployment | The repository holds no passwords or keys; a commit hook scans for them. The demo generates random database credentials and its encryption key on first start. Production settings have no defaults and fail without values | Whoever runs production must still store and rotate the real values properly |
| 17 | Demo entry abused on a real deployment | `POST /api/v1/auth/demo` answers "not found" unless demo mode is on, and demo session tokens are refused outside demo mode. Demo accounts are synthetic, have no credential and are capped in number | In demo mode anyone who can reach the server can open the shared synthetic account, so demo mode must stay on localhost or behind access control |
| 18 | Wellbeing data leaks into the identity provider | The service has no Clerk secret key and never calls Clerk's management API, so it cannot write profile fields or metadata; it sends Clerk nothing but the request for public signing keys. A test fails if such code is added. The clients only read a session token | The clients could be changed to write metadata; review any change that touches the identity module |
| 19 | The identity provider learns or reveals who uses DriftGauge | Only a keyed hash of the Epsilon ID user id is stored, so the database alone does not name anyone | Clerk sees that a person signed in to DriftGauge and when; it holds their email. This is inherent in shared sign-in |

## Before real data

In priority order:

1. Independent security review and penetration test, with particular attention to rows 1 to 4.
2. Master key in a managed key service, with rotation and a tested recovery.
3. Confirm second factor and session-revocation settings on the Epsilon ID application.
4. Shared rate limiting, per account and per network address.
5. Dependency and image scanning in CI.
6. Data protection impact assessment.
