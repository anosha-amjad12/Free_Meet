"""FreeMeet Backend — faster-whisper with automatic GPU detection.

Auto-selection rules (inspired by Vibe's approach):
- GPU with ≥10 GB VRAM → large-v3 (best accuracy)
- GPU with ≥5 GB VRAM  → medium
- GPU with ≥3 GB VRAM  → small
- CPU only             → base (fastest CPU-capable)

Override with env var WHISPER_MODEL.
"""
import sys
import os
import logging
from fastapi import FastAPI, WebSocket, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import uvicorn

# Load .env file if present (silently no-op if python-dotenv missing)
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
logger = logging.getLogger("freemeet")


# ── GPU auto-detection ──────────────────────────────────────────
DEVICE = "cpu"
COMPUTE_TYPE = "int8"
DEFAULT_MODEL = "base"
GPU_NAME = None
VRAM_GB = 0.0

try:
    import torch
    if torch.cuda.is_available():
        DEVICE = "cuda"
        COMPUTE_TYPE = "float16"  # fastest + accurate on GPU
        GPU_NAME = torch.cuda.get_device_name(0)
        VRAM_GB = torch.cuda.get_device_properties(0).total_memory / 1e9

        if VRAM_GB >= 10:
            DEFAULT_MODEL = "large-v3"
        elif VRAM_GB >= 5:
            DEFAULT_MODEL = "medium"
        elif VRAM_GB >= 3:
            DEFAULT_MODEL = "small"
        else:
            DEFAULT_MODEL = "base"
        logger.info(f"GPU detected: {GPU_NAME} ({VRAM_GB:.1f} GB VRAM) → model={DEFAULT_MODEL}")
    else:
        # CPU: 'small' is the lowest acceptable accuracy for non-European languages
        # (Korean, Arabic, Hindi, Urdu, etc.). 'base' hallucinates badly on these.
        DEFAULT_MODEL = "small"
        logger.info("No CUDA GPU detected → running on CPU with small model (slower but accurate)")
except ImportError:
    logger.info("torch not available → running on CPU with base model")
except Exception as e:
    logger.warning(f"GPU detection failed: {e} → falling back to CPU")


MODEL_SIZE = os.environ.get("WHISPER_MODEL", DEFAULT_MODEL)
logger.info(f"1. Loading faster-whisper {MODEL_SIZE} on {DEVICE} ({COMPUTE_TYPE})...")

try:
    from faster_whisper import WhisperModel
    model = WhisperModel(MODEL_SIZE, device=DEVICE, compute_type=COMPUTE_TYPE)
    logger.info(f"2. faster-whisper {MODEL_SIZE} loaded successfully")
except Exception as e:
    logger.error(f"FATAL: Failed to load model: {e}")
    # If GPU load failed, try CPU fallback
    if DEVICE == "cuda":
        logger.info("Retrying on CPU with base model...")
        try:
            DEVICE = "cpu"
            COMPUTE_TYPE = "int8"
            MODEL_SIZE = "base"
            model = WhisperModel(MODEL_SIZE, device=DEVICE, compute_type=COMPUTE_TYPE)
            logger.info(f"2. faster-whisper {MODEL_SIZE} loaded on CPU (GPU fallback)")
        except Exception as e2:
            logger.error(f"FATAL: CPU fallback also failed: {e2}")
            sys.exit(1)
    else:
        sys.exit(1)


# ── Speaker separator (only loaded on GPU — too slow on CPU) ──────
speaker_separator = None
if DEVICE == "cuda":
    try:
        from speaker_separator import load_separator
        load_separator()
        from speaker_separator import _model as _sep_model
        if _sep_model is not None:
            speaker_separator = True
            logger.info("Speaker separation enabled (GPU mode)")
    except Exception as e:
        logger.warning(f"Speaker separator unavailable: {e}")


app = FastAPI()

# CORS — in production set CORS_ORIGINS=https://yourdomain.com,chrome-extension://YOUR_EXTENSION_ID
# For local development, "*" works but isn't safe for cloud deployment.
_cors_origins = os.environ.get("CORS_ORIGINS", "*")
_origins = [o.strip() for o in _cors_origins.split(",")] if _cors_origins != "*" else ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
logger.info(f"CORS origins: {_origins}")


@app.get("/health")
def health():
    return {
        "status": "running",
        "model": f"faster-whisper {MODEL_SIZE}",
        "device": DEVICE,
        "compute": COMPUTE_TYPE,
        "gpu": GPU_NAME,
        "vram_gb": round(VRAM_GB, 1) if VRAM_GB else None,
        "speaker_separation": bool(speaker_separator),
    }


# ══════════════════ Stripe billing endpoints ══════════════════
# These only do anything when STRIPE_SECRET_KEY etc. are configured.
# For local self-hosted use, leave them unconfigured — they'll just be no-ops.

import stripe_handler
import license_store


@app.post("/billing/checkout")
async def create_checkout(request: Request):
    """Create a Stripe Checkout Session and return its URL.
    Called by the landing page when a user clicks "Get Pro".
    """
    if not stripe_handler.is_configured():
        raise HTTPException(503, "Stripe is not configured on this server")
    try:
        body = await request.json() if request.headers.get("content-type", "").startswith("application/json") else {}
    except Exception:
        body = {}
    email = body.get("email") if isinstance(body, dict) else None
    try:
        result = stripe_handler.create_checkout_session(customer_email=email)
        return result
    except stripe_handler.ConfigError as e:
        raise HTTPException(503, str(e))
    except Exception as e:
        logger.error(f"Checkout session creation failed: {e}")
        raise HTTPException(500, f"Could not create checkout session: {e}")


@app.post("/billing/webhook")
async def stripe_webhook(request: Request):
    """Receive Stripe webhook events. Verifies signature before processing."""
    if not stripe_handler.is_configured():
        raise HTTPException(503, "Stripe is not configured on this server")
    payload = await request.body()
    signature = request.headers.get("stripe-signature", "")
    try:
        result = stripe_handler.handle_webhook(payload, signature)
        return JSONResponse(result)
    except ValueError as e:
        # invalid signature or malformed payload → 400 (Stripe will retry)
        raise HTTPException(400, str(e))
    except stripe_handler.ConfigError as e:
        raise HTTPException(503, str(e))
    except Exception as e:
        logger.exception("Stripe webhook handler crashed")
        # Return 500 so Stripe retries
        raise HTTPException(500, str(e))


@app.get("/billing/license")
async def get_license_for_session(session_id: str):
    """After successful checkout, the success page calls this with session_id
    to retrieve the generated license key.
    """
    if not stripe_handler.is_configured():
        raise HTTPException(503, "Stripe is not configured on this server")
    try:
        license_key = stripe_handler.get_license_for_session(session_id)
        if not license_key:
            raise HTTPException(404, "License not yet ready — webhook may still be processing. Try again in a few seconds.")
        return {"license_key": license_key}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"License lookup failed: {e}")
        raise HTTPException(500, str(e))


@app.get("/license/verify")
async def verify_license(key: str):
    """Validate a license key. Used by the extension popup."""
    valid, reason = license_store.validate_license(key)
    return {"valid": valid, "reason": reason if not valid else "ok"}


@app.websocket("/ws/transcribe")
async def ws_transcribe(websocket: WebSocket):
    from websocket_handler import handle_websocket
    await handle_websocket(websocket, model)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    host = os.environ.get("HOST", "0.0.0.0")
    logger.info(f"3. Starting server on http://{host}:{port} (device={DEVICE}, model={MODEL_SIZE})")
    uvicorn.run(app, host=host, port=port, log_level="info")
