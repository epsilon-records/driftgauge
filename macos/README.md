# DriftGauge for macOS

A native SwiftUI client for the same versioned API (`/api/v1`) the web app uses: dashboard,
import, daily check-ins, memoir, study journal, meal planner, reports, privacy and deletion.

**Demo status: synthetic data only.** Like the web app, this has had no security review and
no clinical validation. It does not diagnose and is not medical care.

## What is where

| Part | Purpose |
| --- | --- |
| `Sources/DriftGaugeKit` | API client, Keychain storage, encrypted local copies, notification wording. No UI. |
| `Sources/DriftGauge` | The SwiftUI app. |
| `Tests/DriftGaugeKitTests` | Unit tests; they use a stubbed network and synthetic data. |
| `Support/` | `Info.plist`, sandbox entitlements and the script that makes `DriftGauge.app`. |

## Build, test, run

Needs macOS 14 or later and Xcode 15 or later (built and tested here with Xcode 27.3, Swift 6.4).

```sh
cd macos
swift build
swift test
./Support/make-app.sh && open dist/DriftGauge.app
```

Or open `macos/Package.swift` in Xcode and run the `DriftGauge` scheme.

To try it against the Docker demo, start the demo on the same Mac (`docker compose up --build`
in the repository root), leave the server field at `http://127.0.0.1:8080` and choose
**Open the synthetic demo account** (or **Start an empty private demo account**). The demo
needs no account.

On a server with Epsilon ID set up, choose **Continue with Epsilon ID**: the app shows
Epsilon ID's own sign-in screen (Clerk's Swift SDK), and **Account** shows the Epsilon ID
profile for viewing and editing. The public key comes from the server; nothing is built in.

## How it protects data

- **Sign-in:** Epsilon ID only. The app holds no password; the Epsilon ID session is kept by
  Clerk's SDK in the Keychain and DriftGauge only asks it for a short-lived token per
  request. Nothing from check-ins, mood, memoir, study journal or meals is written to the
  Epsilon ID profile or its metadata.
- **Demo token:** kept in the Keychain (`WhenUnlockedThisDeviceOnly`, never synced to
  iCloud). The app stores no cookies.
- **Local copies:** the last dashboard and an unsaved memoir draft are kept so the app opens
  offline. They are encrypted with AES-256-GCM; the key is in the Keychain, file names are
  hashes, and files are readable only by the user. Signing out or deleting the account erases
  them.
- **Notifications:** optional, and worded so they reveal nothing on a lock screen. An alert
  and a summary look identical ("There is something new to read."). A test fails if any
  notification mentions mood, sleep, scores, numbers or similar words.
- **Network:** https only; plain http is accepted only for `localhost`, for the demo.
- **Files you download** (report, memoir, study export, your data) are saved where you choose
  through the system save panel. Nothing is shared or sent automatically.
- **Sandbox:** the entitlements allow outgoing network connections and files the user picks,
  and nothing else.

## Signing and distribution

None of this has been done yet; it needs the owner's Apple Developer account. Never put a
certificate, password or API key in this repository or in CI logs.

### Outside the App Store (Developer ID)

1. In the Apple Developer account, create a **Developer ID Application** certificate and
   install it in the login keychain of the build Mac.
2. Build and sign with the hardened runtime:
   ```sh
   SIGN_IDENTITY="Developer ID Application: NAME (TEAMID)" ./Support/make-app.sh
   ```
3. Store notarisation credentials once, in the keychain (not in a file):
   ```sh
   xcrun notarytool store-credentials driftgauge-notary --apple-id APPLE_ID --team-id TEAMID
   ```
4. Notarise and staple:
   ```sh
   ditto -c -k --keepParent dist/DriftGauge.app dist/DriftGauge.zip
   xcrun notarytool submit dist/DriftGauge.zip --keychain-profile driftgauge-notary --wait
   xcrun stapler staple dist/DriftGauge.app
   spctl --assess --type execute --verbose dist/DriftGauge.app
   ```
5. Distribute the stapled app in a disk image or zip, with its SHA-256 published next to it.

### Mac App Store or TestFlight

Wrap the package in an Xcode app target with the same bundle identifier
(`com.epsilonrecords.driftgauge`), `Info.plist` and entitlements, sign with an **Apple
Distribution** certificate and a Mac App Store provisioning profile, archive and upload from
Xcode's Organizer. A health-related app will need a privacy policy, the App Privacy answers
and, most likely, a reviewer explanation that it does not diagnose.

### Before any real release

- Security review and clinical validation (see `../docs/`): the app stays demo-only until then.
- Pin the production server address in the build and remove the editable server field.
- Add UI tests on a signed build; today's automated tests cover the library, not the screens.

## Known limits

- The automated tests cover `DriftGaugeKit`. The screens are compiled but have not been
  exercised by UI tests.
- The app needs a server; only the last dashboard and a memoir draft are available offline.
- Clinician targets in the meal planner can be read here but are entered in the web app.
