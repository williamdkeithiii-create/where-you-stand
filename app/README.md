# Where You Stand — phone app

The app opens on its own first screen (`www/`), built into the app: type a ZIP and see your House member and two senators with their record grade, party, class year, phone and website, and turn on vote alerts. It works with no signal: a copy of the grades ships inside the app (`www/app-data.json`) and the newest copy (`data/app.json`, rebuilt hourly by `scripts/build_app_home.py`) is saved on the phone. **Full record** and **Open the full Where You Stand** open the live site inside the app, with a **My reps** button to come back.

Free in the app: officials' grades, the issue quiz and help resources. Paid (on the site): voting records, Said vs. Done, campaign money and headlines.

The app also adds:

- **Vote alerts:** a push alert when a rep you follow votes. Sent by the GitHub vote check, every 20 minutes (`scripts/send_vote_alerts.py`) to one Firebase topic per member (`m_<bioguide id>`). No user list is stored anywhere.
- **Tally on your home screen:** a widget with the newest House and Senate votes, read from `data/tally.json`.
- **Works offline:** the first screen (your reps, their grades and the latest votes) stays saved for when there is no signal. The full site needs a connection.

## Before you build (one time)

1. Firebase (free): create a project at console.firebase.google.com, then add an iOS app and an Android app, both with ID `com.currenthue.whereyoustand`. Download `GoogleService-Info.plist` (iOS) and `google-services.json` (Android).
2. Firebase → Project settings → Service accounts → Generate new private key. Paste the whole JSON into GitHub → repo Settings → Secrets → Actions → New secret named `FCM_SERVICE_ACCOUNT`. Alerts start on the next vote check (within 20 minutes).
3. Apple: upload your APNs key (Apple Developer → Keys) in Firebase → Cloud Messaging.
4. Accounts: Apple Developer ($99/year, enrolled on the Current Hue Gmail), Google Play Console ($25 once).

## Build in the cloud (no Mac needed)

GitHub builds and tests the iPhone app on a cloud Mac: `.github/workflows/ios-cloud.yml` (Actions → "iPhone app on a cloud Mac"). Every push to `ios-build` runs it on an iPhone simulator and prints screenshots into the log. To send a build to TestFlight, run it by hand with **release = yes**. That needs these GitHub secrets (Settings → Secrets → Actions):

- `ASC_KEY_ID`, `ASC_ISSUER_ID`, `ASC_KEY_P8_B64`: an App Store Connect API key (App Store Connect → Users and Access → Integrations → Keys); the `.p8` file saved as base64
- `APPLE_TEAM_ID`: the 10-character team ID (Apple Developer → Membership)
- `GOOGLE_SERVICE_INFO_PLIST_B64`: the iOS Firebase file, saved as base64

The test run uses a stand-in Firebase file (`ios-setup/ci/`); a release stops if the real one is missing. The home-screen widget still needs Xcode and moves to version 1.1. Nothing in this repo needs to live only on one computer.

## Build on a Mac (optional)

```
cd ~/where-you-stand/app
npm install
npx cap add ios
npx cap add android
cp ~/Downloads/GoogleService-Info.plist ios/App/App/
bash ios-setup/prep-ios.sh      # Lit Seat icon, launch screen, Info.plist settings, privacy manifest, push hand-off
cp ~/Downloads/google-services.json android/app/
npx cap sync
npx cap open ios
```

In Xcode: Signing & Capabilities → pick the team, add Push Notifications and Background Modes (Remote notifications). If `PrivacyInfo.xcprivacy` isn't listed under App, drag it in (tick the App target). File → New → Target → Widget Extension named `TallyWidget`, then replace its Swift file with `widgets/ios/TallyWidget.swift`.

Android widget:

```
cp widgets/android/TallyWidget.kt android/app/src/main/java/com/currenthue/whereyoustand/
mkdir -p android/app/src/main/res/xml
cp widgets/android/tally_widget.xml android/app/src/main/res/layout/
cp widgets/android/tally_widget_info.xml android/app/src/main/res/xml/
npx cap open android
```

Then paste `widgets/android/manifest-snippet.xml` inside `<application>` in `AndroidManifest.xml`.

## Price

Free to download (picked Dec 9, 2026). The paid parts are unlocked on the website. How the paywall shows inside the app is still open (Apple rule 3.1.1; see the iPhone build plan).

## When the domain changes

Replace `whereyoustand.app` in `capacitor.config.json`, `www/index.html`, `www/app.js` and both widget files.
