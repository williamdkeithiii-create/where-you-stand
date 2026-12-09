#!/bin/bash
# Where You Stand: put the Lit Seat icon, launch screen and iOS settings into the Xcode project.
# Run on the Mac from the app folder, after `npx cap add ios`:   bash ios-setup/prep-ios.sh
# Safe to run again. Changes only files under ios/App/App.
set -euo pipefail
cd "$(dirname "$0")/.."
APP=ios/App/App
[ -d "$APP" ] || { echo "No $APP yet. Run: npx cap add ios"; exit 1; }
SETUP=ios-setup
PB=/usr/libexec/PlistBuddy
PL="$APP/Info.plist"

echo "1/5 App icon (Lit Seat)"
rm -rf "$APP/Assets.xcassets/AppIcon.appiconset"
cp -R "$SETUP/AppIcon.appiconset" "$APP/Assets.xcassets/AppIcon.appiconset"

echo "2/5 Launch screen (dark, Lit Seat mark)"
rm -rf "$APP/Assets.xcassets/Splash.imageset"
cp -R "$SETUP/Splash.imageset" "$APP/Assets.xcassets/Splash.imageset"

echo "3/5 Info.plist settings"
setkey() { "$PB" -c "Delete :$1" "$PL" >/dev/null 2>&1 || true; "$PB" -c "Add :$1 $2 $3" "$PL"; }
setkey CFBundleDisplayName string "Where You Stand"
setkey ITSAppUsesNonExemptEncryption bool false          # standard HTTPS only: no export paperwork
"$PB" -c "Delete :UIBackgroundModes" "$PL" >/dev/null 2>&1 || true
"$PB" -c "Add :UIBackgroundModes array" "$PL"
"$PB" -c "Add :UIBackgroundModes:0 string remote-notification" "$PL"   # vote alerts
setkey UIUserInterfaceStyle string Dark

echo "4/5 Privacy manifest"
cp "$SETUP/PrivacyInfo.xcprivacy" "$APP/PrivacyInfo.xcprivacy"

echo "5/5 Push hand-off in AppDelegate.swift"
AD="$APP/AppDelegate.swift"
if grep -q "capacitorDidRegisterForRemoteNotifications" "$AD"; then
  echo "   already there"
else
  python3 - "$AD" "$SETUP/AppDelegate-push.swift" <<'PY'
import sys
p, add = sys.argv[1], open(sys.argv[2]).read()
s = open(p).read(); i = s.rstrip().rfind('}')
open(p, 'w').write(s[:i] + '\n' + add + s[i:])
PY
fi

[ -f "$APP/GoogleService-Info.plist" ] || echo "Still needed: copy GoogleService-Info.plist (from Firebase) into $APP/"
cat <<'MSG'

Done. Three things stay in Xcode (they need the Apple team):
  - Signing & Capabilities: pick the team, add Push Notifications and Background Modes > Remote notifications
  - Drag App/PrivacyInfo.xcprivacy into the App group (tick "App" target) if it isn't listed
  - File > New > Target > Widget Extension "TallyWidget", then replace its Swift file with widgets/ios/TallyWidget.swift
MSG
