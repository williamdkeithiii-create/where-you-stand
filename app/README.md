# Where You Stand — phone app

The app loads the live site and adds what the free website doesn't have:

- **Vote alerts:** a push alert when a rep you follow votes. Sent by the GitHub vote check, every 20 minutes (`scripts/send_vote_alerts.py`) to one Firebase topic per member (`m_<bioguide id>`). No user list is stored anywhere.
- **Tally on your home screen:** a widget with the newest House and Senate votes, read from `data/tally.json`.
- **Works offline:** your reps and the latest votes stay saved for when there is no signal.

## Before you build (one time)

1. Firebase (free): create a project at console.firebase.google.com, then add an iOS app and an Android app, both with ID `com.currenthue.whereyoustand`. Download `GoogleService-Info.plist` (iOS) and `google-services.json` (Android).
2. Firebase → Project settings → Service accounts → Generate new private key. Paste the whole JSON into GitHub → repo Settings → Secrets → Actions → New secret named `FCM_SERVICE_ACCOUNT`. Alerts start on the next vote check (within 20 minutes).
3. Apple: upload your APNs key (Apple Developer → Keys) in Firebase → Cloud Messaging.
4. Accounts: Apple Developer ($99/year), Google Play Console ($25 once).

## Build (on the Mac)

```
cd ~/where-you-stand/app
npm install
npx cap add ios
npx cap add android
cp ~/Downloads/GoogleService-Info.plist ios/App/App/
cp ~/Downloads/google-services.json android/app/
npx cap sync
npx cap open ios
```

In Xcode: Signing & Capabilities → add Push Notifications and Background Modes (Remote notifications). File → New → Target → Widget Extension named `TallyWidget`, then replace its Swift file with `widgets/ios/TallyWidget.swift`.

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

Launch at $2.99. Raise to $4.99 after 2 weeks of 15+ sales a day, or after 500 sales. Go back to $2.99 if daily sales drop more than 40% after the raise.

## When the domain changes

Replace `whereyoustand.app` in `capacitor.config.json`, `www/index.html` and both widget files.
