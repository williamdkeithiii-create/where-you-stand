# Where You Stand paywall (preview, not live)

Free: the 13-question issue quiz. Members: everything else, grades included.
The live site on GitHub Pages is unchanged until this branch is merged and Cloudflare is switched on.

## How it works

- `scripts/build_paywall.py` builds `dist/public`: a page shell with no data, the quiz questions, About (paywall copy), Terms, icons. The site's own scripts go to `dist/public/locked/`.
- `paywall/worker.js` (Cloudflare) serves the shell to everyone and `locked/`, `data/`, `news/`, `newsleg/`, `hr/`, `judges.json`, `lobby.json` only to members. Switch: `PAYWALL = "on"` in `wrangler.toml`.
- Sign-in: Firebase (Apple, Google, email link). Payment: Stripe Checkout. Stripe's webhook marks a member active.
- In the iPhone app, checkout opens in Safari (allowed on the U.S. App Store under guideline 3.1.1(a)). Sign-in uses the native Apple and Google sheets.
- Account deletion is in Account (Apple guideline 5.1.1(v)).

## Check it

```
python3 scripts/build_paywall.py
node paywall/test/worker.test.mjs
```

## Set up (after Will says yes; each account is his to open)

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
