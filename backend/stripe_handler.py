"""Stripe integration: Checkout sessions + webhook handler.

Required env vars:
- STRIPE_SECRET_KEY      e.g. sk_test_... or sk_live_...
- STRIPE_PRICE_ID        the Price ID for your subscription product (price_...)
- STRIPE_WEBHOOK_SECRET  whsec_... (set after creating webhook endpoint)
- LANDING_BASE_URL       e.g. https://freemeet.com (for success/cancel redirects)

Optional:
- STRIPE_TRIAL_DAYS      number of trial days (default: 0)

Without these env vars the module loads but raises ConfigError when called.
"""
import logging
import os
from typing import Optional

logger = logging.getLogger("freemeet")

try:
    import stripe
    HAS_STRIPE = True
except ImportError:
    HAS_STRIPE = False
    logger.warning("stripe package not installed — Stripe integration disabled")

import license_store


class ConfigError(Exception):
    """Raised when required Stripe env vars are missing."""


def _client():
    """Return a configured stripe module or raise ConfigError."""
    if not HAS_STRIPE:
        raise ConfigError("stripe package not installed (pip install stripe)")
    api_key = os.environ.get("STRIPE_SECRET_KEY")
    if not api_key:
        raise ConfigError("STRIPE_SECRET_KEY env var is not set")
    stripe.api_key = api_key
    return stripe


def is_configured() -> bool:
    """True if Stripe env vars are present and the package is installed."""
    return (
        HAS_STRIPE
        and bool(os.environ.get("STRIPE_SECRET_KEY"))
        and bool(os.environ.get("STRIPE_PRICE_ID"))
    )


def create_checkout_session(customer_email: Optional[str] = None) -> dict:
    """Create a Stripe Checkout Session for a subscription.

    Returns: {"url": "https://checkout.stripe.com/...", "session_id": "cs_..."}
    """
    sc = _client()
    price_id = os.environ.get("STRIPE_PRICE_ID")
    if not price_id:
        raise ConfigError("STRIPE_PRICE_ID env var is not set")

    base = os.environ.get("LANDING_BASE_URL", "http://localhost:5173").rstrip("/")
    trial_days = int(os.environ.get("STRIPE_TRIAL_DAYS", "0"))

    params = {
        "mode": "subscription",
        "line_items": [{"price": price_id, "quantity": 1}],
        "success_url": f"{base}/success.html?session_id={{CHECKOUT_SESSION_ID}}",
        "cancel_url": f"{base}/cancel.html",
        "allow_promotion_codes": True,
        "billing_address_collection": "auto",
    }
    if customer_email:
        params["customer_email"] = customer_email
    if trial_days > 0:
        params["subscription_data"] = {"trial_period_days": trial_days}

    session = sc.checkout.Session.create(**params)
    logger.info(f"Stripe checkout session created: {session.id}")
    return {"url": session.url, "session_id": session.id}


def handle_webhook(payload: bytes, signature: str) -> dict:
    """Verify and process a Stripe webhook event.

    Returns: {"received": True, "event": "<event.type>"} on success.
    Raises ValueError if signature invalid or payload malformed.
    """
    sc = _client()
    secret = os.environ.get("STRIPE_WEBHOOK_SECRET")
    if not secret:
        raise ConfigError("STRIPE_WEBHOOK_SECRET env var is not set")

    try:
        event = sc.Webhook.construct_event(payload, signature, secret)
    except ValueError as e:
        raise ValueError(f"invalid payload: {e}")
    except sc.error.SignatureVerificationError as e:
        raise ValueError(f"invalid signature: {e}")

    event_type = event["type"]
    obj = event["data"]["object"]
    logger.info(f"Stripe webhook: {event_type}")

    # Handle the events we care about
    if event_type == "checkout.session.completed":
        # Payment successful, subscription created → generate license key
        email = obj.get("customer_email") or obj.get("customer_details", {}).get("email", "")
        customer_id = obj.get("customer", "")
        subscription_id = obj.get("subscription", "")

        license_key = license_store.create_license(
            email=email,
            stripe_customer_id=customer_id,
            stripe_subscription_id=subscription_id,
        )

        # Email the license to the customer
        try:
            _send_license_email(email, license_key)
        except Exception as e:
            logger.error(f"Failed to email license to {email}: {e}")

        # Also store the license on the Stripe Customer for retrieval on success page
        try:
            sc.Customer.modify(customer_id, metadata={"freemeet_license": license_key})
        except Exception as e:
            logger.warning(f"Could not attach license to Stripe customer: {e}")

    elif event_type == "customer.subscription.deleted":
        license_store.revoke_license(obj.get("id", ""))

    elif event_type == "customer.subscription.updated":
        status = obj.get("status", "active")
        license_store.update_subscription_status(obj.get("id", ""), status)

    elif event_type == "invoice.payment_failed":
        # Mark license as past_due so user knows to update payment method
        sub_id = obj.get("subscription", "")
        if sub_id:
            license_store.update_subscription_status(sub_id, "past_due")

    return {"received": True, "event": event_type}


def get_license_for_session(session_id: str) -> Optional[str]:
    """After payment, look up the license key for a given checkout session.
    Used by the success page to show the license to the customer.
    """
    sc = _client()
    try:
        session = sc.checkout.Session.retrieve(session_id)
        customer_id = session.get("customer")
        if not customer_id:
            return None
        customer = sc.Customer.retrieve(customer_id)
        return (customer.get("metadata") or {}).get("freemeet_license")
    except Exception as e:
        logger.error(f"Could not retrieve license for session {session_id}: {e}")
        return None


def _send_license_email(email: str, license_key: str) -> None:
    """Stub for emailing license keys. Hook up SendGrid/Postmark/SES here.

    For now this just logs. The customer can also retrieve their key from
    the success page after checkout.
    """
    logger.info(f"[email-stub] Would send license {license_key[:11]}... to {email}")
    # Example SendGrid integration (uncomment and add SENDGRID_API_KEY):
    #
    # import sendgrid
    # from sendgrid.helpers.mail import Mail
    # sg = sendgrid.SendGridAPIClient(api_key=os.environ.get("SENDGRID_API_KEY"))
    # message = Mail(
    #     from_email="noreply@freemeet.com",
    #     to_emails=email,
    #     subject="Your FreeMeet Pro license key",
    #     html_content=f"""
    #         <p>Thanks for subscribing to FreeMeet Pro!</p>
    #         <p>Your license key:</p>
    #         <p><b style="font-family:monospace; font-size:18px">{license_key}</b></p>
    #         <p>Paste it into the FreeMeet extension popup to activate Pro features.</p>
    #     """,
    # )
    # sg.send(message)
