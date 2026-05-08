"""Translation via argostranslate — covers all 13 target languages → English."""
import logging
from typing import Optional

logger = logging.getLogger("freemeet")

try:
    import argostranslate.package
    import argostranslate.translate
    HAS_ARGOS = True
except ImportError:
    HAS_ARGOS = False
    logger.warning("argostranslate not installed — translation disabled")

# All supported language codes for argostranslate
SUPPORTED_LANGS = [
    "fr", "es", "pt", "de", "ru", "tr", "ja", "ko", "zh",
    "ar", "hi", "ur", "bn", "pa", "it", "nl", "pl", "sv",
    "fi", "el", "cs", "ro", "th", "vi", "id", "uk", "he",
]

_installed_pairs: set[tuple[str, str]] = set()
_init_done = False


def _ensure_package(from_code: str, to_code: str) -> bool:
    """Download and install translation package if not already installed."""
    if not HAS_ARGOS:
        return False

    pair = (from_code, to_code)
    if pair in _installed_pairs:
        return True

    # Check if already installed
    installed = argostranslate.translate.get_installed_languages()
    from_lang = next((l for l in installed if l.code == from_code), None)
    if from_lang:
        to_lang = next((l for l in installed if l.code == to_code), None)
        if to_lang and from_lang.get_translation(to_lang):
            _installed_pairs.add(pair)
            return True

    # Download and install
    try:
        logger.info(f"Downloading translation package: {from_code} -> {to_code}")
        argostranslate.package.update_package_index()
        available = argostranslate.package.get_available_packages()
        pkg = next(
            (p for p in available if p.from_code == from_code and p.to_code == to_code),
            None,
        )
        if pkg is None:
            logger.warning(f"No translation package available: {from_code} -> {to_code}")
            return False

        argostranslate.package.install_from_path(pkg.download())
        _installed_pairs.add(pair)
        logger.info(f"Translation package installed: {from_code} -> {to_code}")
        return True
    except Exception as e:
        logger.error(f"Failed to install translation package {from_code}->{to_code}: {e}")
        return False


def translate_to_english(text: str, from_lang: str) -> Optional[str]:
    """Translate text from any language to English.

    Returns English translation, or None if translation is unavailable.
    Auto-downloads the required language package on first use.
    """
    if not HAS_ARGOS:
        return None

    if not text or not text.strip():
        return None

    if from_lang == "en":
        return text

    if not _ensure_package(from_lang, "en"):
        return None

    try:
        translated = argostranslate.translate.translate(text.strip(), from_lang, "en")
        if not translated or translated.strip() == text.strip():
            return None

        # Sanity check: detect garbled/looping output (argos bug)
        clean = translated.strip()
        if _is_garbled(clean):
            logger.warning(f"Argos produced garbled output for {from_lang}→en, discarding")
            return None

        return clean
    except Exception as e:
        logger.error(f"Translation error ({from_lang}→en): {e}")
        return None


def _is_garbled(text: str) -> bool:
    """Detect garbled/looping argos output like 'mainstremainstre...'"""
    if not text or len(text) < 10:
        return False
    # Check for repeating patterns (same 3+ char substring repeated 5+ times)
    for plen in range(3, min(20, len(text) // 3)):
        pattern = text[:plen].lower()
        count = text.lower().count(pattern)
        if count >= 5:
            return True
    # Check if output is mostly the same word repeated
    words = text.split()
    if len(words) >= 4:
        unique = set(w.lower() for w in words)
        if len(unique) <= 2:
            return True
    return False


def is_available(from_lang: str) -> bool:
    """Check if translation from this language to English is possible."""
    if not HAS_ARGOS:
        return False
    return _ensure_package(from_lang, "en")
