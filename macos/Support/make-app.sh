#!/bin/sh
# Builds DriftGauge.app from the Swift package. Run on a Mac, from the macos/ folder.
#   ./Support/make-app.sh                      unsigned build for local use
#   SIGN_IDENTITY="Developer ID Application: NAME (TEAMID)" ./Support/make-app.sh
set -eu
cd "$(dirname "$0")/.."
swift build -c release --arch arm64 --arch x86_64
BIN="$(swift build -c release --arch arm64 --arch x86_64 --show-bin-path)/DriftGauge"
APP="dist/DriftGauge.app"
rm -rf dist && mkdir -p "$APP/Contents/MacOS"
cp "$BIN" "$APP/Contents/MacOS/DriftGauge"
cp Support/Info.plist "$APP/Contents/Info.plist"
if [ -n "${SIGN_IDENTITY:-}" ]; then
  codesign --force --options runtime --timestamp \
    --entitlements Support/DriftGauge.entitlements --sign "$SIGN_IDENTITY" "$APP"
  codesign --verify --strict --verbose=2 "$APP"
else
  # Ad-hoc signature: runs on this Mac only.
  codesign --force --sign - "$APP"
fi
echo "Built $APP"
