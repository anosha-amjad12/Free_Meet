# Setting up Stripe for FreeMeet Pro

This guide walks you through enabling paid subscriptions for FreeMeet via Stripe Checkout.

## Architecture overview

```
Landing page → POST /billing/checkout → Stripe Checkout
                                         ↓
                                    User pays
                                         ↓
            Stripe webhook → POST /billing/webhook → license_store
                                                       ↓
                          Success page ← /billing/license ← key generated
                                                       ↓
                              User pastes key in extension popup
                                                       ↓
                              Extension sends key with WebSocket config
                                                       ↓
                              Backend validates → audio is processed
```

## Prerequisites

- Backend deployed with HTTPS (required for Stripe webhooks). See [`DEPLOY.md`](DEPLOY.md).
- Landing page deployed (Netlify, Vercel, etc.) and pointing at your backend URL.
- A Stripe account ([dashboard.stripe.com](https://dashboard.stripe.com)) — free to create.

---

## Step 1 — Create a product in Stripe

1. In Stripe Dashboard, switch to **Test mode** (toggle top-right).
2. Go to **Product catalog → Add product**.
3. Fill in:
   - **Name:** `FreeMeet Pro`
   - **Description:** `Real-time multilingual transcription for Google Meet (cloud-hosted)`
   - **Pricing:** Recurring · `$9.00 USD / month` (or whatever you want)
4. Click **Save product**.
5. After creation, copy the **Price ID** (looks like `price_1Q...`). You'll need this.

---

## Step 2 — Get your API keys

1. Stripe Dashboard → **Developers → API keys**
2. Copy:
   - **Secret key** (starts with `sk_test_...` in test mode, `sk_live_...` in live mode)
   - **Publishable key** is not needed — we use the server-side flow only

---

## Step 3 — Configure backend environment variables

Create a `.env` file in `backend/` (or set these in your cloud host's env settings):

```bash
# Required
STRIPE_SECRET_KEY=sk_test_51Q...
STRIPE_PRICE_ID=price_1Q...
STRIPE_WEBHOOK_SECRET=whsec_...   # We'll get this in Step 5

# URL where your landing page is hosted (used for Checkout success/cancel redirects)
LANDING_BASE_URL=https://yourdomain.com

# Enable license validation on the WebSocket
REQUIRE_LICENSE=1

# Optional: free trial period (days)
STRIPE_TRIAL_DAYS=7
```

**Note:** For local testing you can set `LANDING_BASE_URL=http://localhost:5173` (or whatever port you use to serve the landing page).

---

## Step 4 — Test the checkout flow locally

1. Start the backend:
   ```bash
   cd backend
   source venv/Scripts/activate    # Windows: venv\Scripts\activate
   python server.py
   ```
2. Serve the landing page on a separate port:
   ```bash
   cd landing-page
   python -m http.server 5173
   ```
3. Open http://localhost:5173 → click **Subscribe** on the Pro pricing card.
4. You should be redirected to Stripe Checkout.
5. Use the test card: `4242 4242 4242 4242`, any future expiry, any 3-digit CVC.
6. Click **Pay** — you'll redirect to `success.html`.
7. The page calls `/billing/license` to fetch the license key.

**At this point, the license key won't appear** because the webhook hasn't been set up. Without it, the backend never knows the payment succeeded. Continue to Step 5.

---

## Step 5 — Configure the Stripe webhook

The webhook is what tells your backend "payment succeeded → generate a license key."

### Local testing with Stripe CLI

1. Install Stripe CLI: https://docs.stripe.com/stripe-cli
2. Run:
   ```bash
   stripe login
   stripe listen --forward-to http://localhost:8000/billing/webhook
   ```
3. The CLI will print a `whsec_...` secret. Copy it into your `.env` as `STRIPE_WEBHOOK_SECRET`.
4. Restart the backend.
5. Trigger a test event:
   ```bash
   stripe trigger checkout.session.completed
   ```
6. Backend logs should show `Stripe webhook: checkout.session.completed` and `License created`.

### Production webhook setup

1. Stripe Dashboard → **Developers → Webhooks → Add endpoint**
2. Endpoint URL: `https://api.yourdomain.com/billing/webhook`
3. Events to listen for:
   - `checkout.session.completed`
   - `customer.subscription.deleted`
   - `customer.subscription.updated`
   - `invoice.payment_failed`
4. Click **Add endpoint** → copy the **Signing secret** (`whsec_...`) → set as `STRIPE_WEBHOOK_SECRET` env var on your cloud host.

---

## Step 6 — End-to-end test in test mode

1. From your deployed landing page, click **Subscribe**.
2. Pay with `4242 4242 4242 4242`.
3. Land on `success.html` — license key should appear within ~2 seconds.
4. Copy the key.
5. Click the FreeMeet Chrome extension icon → **License Key** field → paste → click **Verify**.
6. Should say "✓ License is valid".
7. Open Google Meet → start recording → audio is transcribed.

If `REQUIRE_LICENSE=1` is set:
- Connections without a valid license get rejected (WebSocket close code 4001).
- The extension shows "license required" in the sidebar.

---

## Step 7 — Going live

1. In Stripe Dashboard, toggle to **Live mode**.
2. Recreate the same product (Stripe keeps test/live data separate).
3. Update env vars on your cloud host:
   - `STRIPE_SECRET_KEY=sk_live_...`
   - `STRIPE_PRICE_ID=price_...` (the new live one)
   - `STRIPE_WEBHOOK_SECRET=whsec_...` (from a new live webhook endpoint)
4. Redeploy the backend.
5. Place a real test payment with your own card to verify, then refund yourself.

---

## Hooking up email delivery (optional)

By default, license keys are NOT emailed — they only appear on the success page. To email them automatically:

1. Sign up for [SendGrid](https://sendgrid.com) (free tier: 100 emails/day) or [Postmark](https://postmarkapp.com).
2. Add your API key to `.env`:
   ```bash
   SENDGRID_API_KEY=SG....
   ```
3. Edit `backend/stripe_handler.py` → `_send_license_email()` function. The Sendgrid example is commented out at the bottom — uncomment and adapt.

---

## Refunds and cancellations

- **Customer cancels:** Stripe sends `customer.subscription.deleted` → backend marks license as `canceled`.
- **Payment fails:** Stripe sends `invoice.payment_failed` → backend marks license as `past_due`.
- **You issue a refund:** Through the Stripe Dashboard. Optionally call `license_store.revoke_license(sub_id)` to immediately invalidate the key.

---

## Common issues

### "Stripe is not configured on this server"
Your env vars aren't loaded. Check that `STRIPE_SECRET_KEY` and `STRIPE_PRICE_ID` are visible to the running backend process. Restart after setting them.

### Success page shows "License not yet ready" forever
The webhook didn't reach your backend. Check:
- Is `STRIPE_WEBHOOK_SECRET` correct?
- Is the webhook endpoint URL reachable (test with `curl -X POST https://api.yourdomain.com/billing/webhook`)?
- Stripe Dashboard → Webhooks → click your endpoint → see if events show "Failed."

### Test card is declined
Use exactly `4242 4242 4242 4242`. Other test cards are listed at https://docs.stripe.com/testing.

### Checkout button does nothing on landing page
Open browser DevTools console — look for fetch errors. The most likely cause:
- CORS not configured on backend (set `CORS_ORIGINS` env var to include your landing domain).
- Backend URL constant in `index.html` still pointing at `localhost`. Override with `<script>window.FREEMEET_BACKEND_URL = 'https://api.yourdomain.com';</script>` before the main `<script>` block.

---

## What still needs human work

You still need to:

- [ ] Verify your Stripe business identity (Dashboard → Activate account) — required for live mode payouts.
- [ ] Configure tax collection (Stripe Tax or manual) if applicable in your jurisdiction.
- [ ] Add proper Privacy Policy and Terms of Service for paid customers (templates in `landing-page/privacy.html` and `terms.html`).
- [ ] Decide how to handle license key delivery for users who lose theirs (a "Resend my key" form on the website).
- [ ] Set up a real database for license storage if you scale beyond a single backend instance — the file-based `license_store.py` works for single-instance only.

---

## Why a license key model (vs. accounts)?

- **No signup friction:** users pay → get key → paste → use. No password to forget.
- **No personal data stored on our servers:** only Stripe customer IDs and email addresses.
- **Works offline:** the key validates locally on the backend, no constant cloud check.
- **Easy to share/transfer** (you can decide whether to allow this).

The downside: customers can lose their key. Solution: re-send it via email if they email support with their Stripe receipt.
