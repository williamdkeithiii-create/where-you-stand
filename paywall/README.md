# Where You Stand paywall (preview, not live)

Members ($7.99 a month or $59.99 a year): how officials voted, Said vs. Done details, campaign money, news, alerts and everything else.
Free without an account: grades for every official (`/grades`), the issue quiz with the personal grade, and the help pages (hotlines, help after prison, local help by ZIP). The `/grades` page reads a grades-only data file built by `scripts/build_grades.mjs`; votes, Said vs. Done details, money and news stay locked.
The live site on GitHub Pages is unchanged until this branch is merged and a host is switched on.

## How it works

- `scripts/build_paywall.py` builds `dist/public`: a page shell with no data, the quiz questions, About (paywall copy), Terms, icons. The site's own scripts go to `dist/public/locked/`.
- The member check (`paywall/firebase/functions/core.js`) runs on either host: Cloudflare (`paywall/worker.js`, domain already there, on hold until Will says yes) or Firebase (`paywall/firebase/`). It serves the shell to everyone and `locked/`, `data/`, `news/`, `newsleg/`, `hr/`, `judges.json`, `lobby.json` only to members. Switch: `PAYWALL = "on"` in `wrangler.toml`.
- Sign-in: Firebase (Apple, Google, email link). Payment: Stripe Checkout. Stripe's webhook marks a member active.
- In the iPhone app, checkout opens in Safari (allowed on the U.S. App Store under guideline 3.1.1(a)). Sign-in uses the native Apple and Google sheets.
- Account deletion is in Account (Apple guideline 5.1.1(v)).

## Check it

```
python3 scripts/build_paywall.py
node paywall/test/worker.test.mjs
node paywall/test/firebase.test.mjs   # after: cd paywall/firebase/functions && npm install
```

## Set up (after Will says yes; each account is his to open)

Target: set up by Mon Dec 14, 2026, for membership on at the Jan 3 launch (Will's pick, Dec 9). Nothing is opened, accepted or paid without his yes.

| Step | Who | Cost | Card on file |
|---|---|---|---|
| Firebase project "Where You Stand" | Will, done Dec 9 (for alerts) | free | no |
| Turn on sign-in (Apple, Google, email link) in that project | Will | free up to 50,000 monthly users | no |
| Create the Firestore database (member records) | Will | free tier | no |
| Upgrade the project to pay as you go (Blaze), needed for the member-check function and private file storage | Will | about $0 at launch traffic (2 million function calls a month free); set a budget alert | yes |
| Open Stripe with the Current Hue Gmail (business details, SSN or EIN, payout bank account) | Will | no monthly fee | no |
| Add the membership product and its two prices in Stripe, turn on the customer portal | Will | 2.9% + 30 cents per card charge, plus 0.7% on subscriptions | no |
| Paste the Stripe secret key and webhook secret into the host's secrets (never into chat or email) | Will | free | no |

Per sale, Stripe keeps about $0.59 of $7.99 and about $2.46 of $59.99.
Cloudflare instead of Firebase hosting needs no card (Workers free plan) but is on hold.

Firebase: Authentication > Sign-in method > turn on Apple, Google, Email link. Authorized domains: add whereyoustand.app. Copy the web config into `paywall/site/config.js`.

Stripe: one product "Where You Stand membership" with two prices (monthly, yearly). Webhook endpoint `https://whereyoustand.app/api/stripe-webhook` with events `checkout.session.completed`, `customer.subscription.updated`, `customer.subscription.deleted`. Turn on the customer portal.

Cloudflare (from the repo folder on the Mac):

```
cd paywall
npx wrangler login
npx wrangler kv namespace create ENT
npx wrangler secret put SESSION_SECRET
npx wrangler secret put STRIPE_SECRET_KEY
npx wrangler secret put STRIPE_WEBHOOK_SECRET
cd .. && python3 scripts/build_paywall.py && cd paywall
npx wrangler deploy
```

That deploys to a `workers.dev` preview address. The domain moves only when whereyoustand.app is added under the worker's Domains and GitHub Pages is turned off.

## iPhone app additions

```
cd app
npm install @capacitor-firebase/authentication @capacitor/browser
npx cap sync
```

In Xcode: Signing & Capabilities > add Sign in with Apple.

## Firebase hosting option (needs Firebase's pay-as-you-go plan for the function; Will's yes)

Hosting serves the free site; members-only paths are left out of Hosting and served by the `gate` function from Cloud Storage. Member records are in Firestore. Firebase passes only a cookie named `__session` to functions, so the session cookie uses that name on both hosts.

```
cd paywall/firebase
npx firebase-tools login
npx firebase-tools use <project-id>        # also put it in .firebaserc
npx firebase-tools functions:secrets:set SESSION_SECRET
npx firebase-tools functions:secrets:set STRIPE_SECRET_KEY
npx firebase-tools functions:secrets:set STRIPE_WEBHOOK_SECRET
cd ../.. && python3 scripts/build_paywall.py
gcloud storage rsync -r dist/public/locked gs://<bucket>/locked
gcloud storage rsync -r dist/public/data gs://<bucket>/data
gcloud storage rsync -r dist/public/news gs://<bucket>/news
gcloud storage rsync -r dist/public/newsleg gs://<bucket>/newsleg
gcloud storage rsync -r dist/public/hr gs://<bucket>/hr
gcloud storage cp dist/public/judges.json dist/public/lobby.json gs://<bucket>/
cd paywall/firebase && npx firebase-tools deploy
```

That gives a `<project>.web.app` preview address. The hourly data update would also need to copy new files to the bucket.
