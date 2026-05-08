"""License key storage and validation.

Simple file-based store for self-hosted deployments. For production you'd
swap this for a real database (Postgres, Redis, etc.) — but for a side
project / early launch, a JSON file works fine.

License records:
{
  "license_key": "FM-XXXXXXXX-XXXXXXXX-XXXXXXXX",
  "stripe_customer_id": "cus_xxx",
  "stripe_subscription_id": "sub_xxx",
  "email": "user@example.com",
  "status": "active" | "canceled" | "past_due",
  "created_at": "2026-04-25T12:00:00Z",
  "expires_at": "2026-05-25T12:00:00Z" | null
}
"""
import json
import logging
import os
import secrets
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

logger = logging.getLogger("freemeet")

# Where the store lives. Override with FREEMEET_LICENSE_STORE env var.
STORE_PATH = Path(os.environ.get(
    "FREEMEET_LICENSE_STORE",
    Path(__file__).parent / "licenses.json"
))

_lock = threading.Lock()


def _load() -> dict:
    """Load the license dict from disk. Returns {} if missing/invalid."""
    if not STORE_PATH.exists():
        return {}
    try:
        with open(STORE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        logger.warning(f"License store unreadable, starting fresh: {e}")
        return {}


def _save(data: dict) -> None:
    """Atomically save the license dict to disk."""
    STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = STORE_PATH.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    tmp.replace(STORE_PATH)


def generate_key() -> str:
    """Generate a human-readable license key like FM-A1B2C3D4-E5F6G7H8-I9J0K1L2."""
    chars = "ABCDEFGHIJKLMNPQRSTUVWXYZ23456789"  # exclude ambiguous chars (0/O, 1/I/L)
    parts = []
    for _ in range(3):
        parts.append("".join(secrets.choice(chars) for _ in range(8)))
    return "FM-" + "-".join(parts)


def create_license(
    email: str,
    stripe_customer_id: str = "",
    stripe_subscription_id: str = "",
    expires_at: Optional[str] = None,
) -> str:
    """Create and persist a new license key. Returns the key."""
    with _lock:
        data = _load()
        # If a customer already has a license, reuse it (idempotent on webhook retries)
        if stripe_customer_id:
            for key, info in data.items():
                if info.get("stripe_customer_id") == stripe_customer_id:
                    logger.info(f"Reusing existing license for customer {stripe_customer_id}")
                    info["status"] = "active"
                    info["stripe_subscription_id"] = stripe_subscription_id or info.get("stripe_subscription_id", "")
                    if expires_at:
                        info["expires_at"] = expires_at
                    _save(data)
                    return key

        key = generate_key()
        data[key] = {
            "license_key": key,
            "email": email,
            "stripe_customer_id": stripe_customer_id,
            "stripe_subscription_id": stripe_subscription_id,
            "status": "active",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "expires_at": expires_at,
        }
        _save(data)
        logger.info(f"License created for {email}: {key[:11]}...")
        return key


def validate_license(key: str) -> tuple[bool, str]:
    """Returns (is_valid, reason). reason is empty if valid."""
    if not key or not isinstance(key, str):
        return False, "missing license key"

    key = key.strip().upper()

    with _lock:
        data = _load()

    info = data.get(key)
    if not info:
        return False, "license key not found"

    if info.get("status") != "active":
        return False, f"license is {info.get('status', 'inactive')}"

    expires = info.get("expires_at")
    if expires:
        try:
            exp_dt = datetime.fromisoformat(expires.replace("Z", "+00:00"))
            if exp_dt < datetime.now(timezone.utc):
                return False, "license expired"
        except ValueError:
            pass  # If we can't parse, fail open (don't block paying users)

    return True, ""


def revoke_license(stripe_subscription_id: str) -> bool:
    """Mark a license as canceled. Called from Stripe webhook on cancellation."""
    with _lock:
        data = _load()
        for key, info in data.items():
            if info.get("stripe_subscription_id") == stripe_subscription_id:
                info["status"] = "canceled"
                _save(data)
                logger.info(f"License revoked: {key[:11]}...")
                return True
    return False


def update_subscription_status(stripe_subscription_id: str, status: str) -> bool:
    """Update license status (e.g., from active to past_due)."""
    with _lock:
        data = _load()
        for key, info in data.items():
            if info.get("stripe_subscription_id") == stripe_subscription_id:
                info["status"] = status
                _save(data)
                logger.info(f"License {key[:11]}... status updated to {status}")
                return True
    return False
