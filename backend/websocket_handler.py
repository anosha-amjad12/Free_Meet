"""WebSocket handler — receive audio bytes → ffmpeg → Whisper → respond.

Architecture:
- Global WHISPER_LOCK ensures only ONE Whisper call runs at a time (prevents CPU thrashing)
- Global ACTIVE_CONNECTION_ID tracks the latest client — old zombie handlers bail out
- Single-pass translate for non-English with forced language for speed + accuracy
- Voice fingerprinting assigns Speaker 1/2/3 labels + detects overlap
"""
import tempfile
import subprocess
import os
import asyncio
import logging
import time
import voice_fingerprint
from fastapi import WebSocket, WebSocketDisconnect

logger = logging.getLogger("freemeet")

# ── Global state: prevents concurrent Whisper calls across connections ────
WHISPER_LOCK = asyncio.Lock()
ACTIVE_CONNECTION_ID: int = 0  # Incremented on each new connection

# ── Find ffmpeg ──────────────────────────────────────────────────
FFMPEG = None
for p in [
    r"C:\Users\Home\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.1-full_build\bin\ffmpeg.exe",
    "ffmpeg",
]:
    try:
        subprocess.run([p, "-version"], capture_output=True, timeout=5)
        FFMPEG = p
        break
    except Exception:
        continue

if FFMPEG:
    logger.info(f"ffmpeg found: {FFMPEG}")
else:
    logger.error("FATAL: ffmpeg NOT found — audio conversion will fail")


def check_audio_energy(wav_path: str, threshold: float = 0.001) -> bool:
    """Check if WAV file has meaningful audio energy (not silence).
    Returns True if audio has speech-level energy, False if near-silent.
    This skips Whisper entirely for silent chunks — saves 5-10s per chunk.
    """
    try:
        import numpy as np
        import wave
        with wave.open(wav_path, 'rb') as wf:
            frames = wf.readframes(wf.getnframes())
            samples = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
            rms = np.sqrt(np.mean(samples ** 2))
            logger.info(f"   Audio RMS: {rms:.4f} (threshold: {threshold})")
            return rms > threshold
    except Exception as e:
        logger.warning(f"   Energy check failed: {e}, proceeding anyway")
        return True  # If check fails, let Whisper decide


def convert_to_wav(input_path: str, wav_path: str) -> bool:
    """Convert any audio to 16kHz mono WAV for Whisper."""
    if not FFMPEG:
        return False
    try:
        r = subprocess.run(
            [FFMPEG, "-y", "-i", input_path,
             "-ar", "16000", "-ac", "1", "-sample_fmt", "s16", "-f", "wav", wav_path],
            capture_output=True, timeout=15,
        )
        if r.returncode != 0:
            logger.error(f"   ffmpeg FAILED: {r.stderr.decode(errors='replace')[:200]}")
            return False
        return os.path.getsize(wav_path) > 44
    except Exception as e:
        logger.error(f"   ffmpeg exception: {e}")
        return False


async def safe_send(ws: WebSocket, data: dict) -> bool:
    """Send JSON, return False if connection is dead."""
    try:
        await ws.send_json(data)
        return True
    except (RuntimeError, Exception):
        return False


async def handle_websocket(websocket: WebSocket, model) -> None:
    global ACTIVE_CONNECTION_ID

    await websocket.accept()

    # Assign this connection an ID and mark it as the active one
    ACTIVE_CONNECTION_ID += 1
    my_id = ACTIVE_CONNECTION_ID
    logger.info(f"[conn-{my_id}] Connected (previous connections are now stale)")

    # Reset speaker registry for this new meeting
    voice_fingerprint.reset_registry()

    chunk_count = 0
    preferred_language = None           # single forced language (legacy)
    meeting_languages = None            # set of codes for this meeting (new)
    speaker_languages = {}              # {speaker_id(str): lang_code} — per-speaker overrides
    last_sent_text = ""                 # Deduplication: skip if same as previous

    # License validation (only enforced if REQUIRE_LICENSE=1 env var is set)
    require_license = os.environ.get("REQUIRE_LICENSE", "").lower() in ("1", "true", "yes")
    license_validated = not require_license  # auto-pass if not required

    def is_stale() -> bool:
        """Check if a newer connection has replaced us."""
        return ACTIVE_CONNECTION_ID != my_id

    async def receive_one():
        """Receive one WebSocket message. Handles both config and audio.
        Config returns a dict with optional 'language' and/or 'codes' fields.
        """
        raw = await websocket.receive()
        if "text" in raw:
            import json
            try:
                msg = json.loads(raw["text"])
                if msg.get("type") == "config":
                    return ("config", {
                        "language": msg.get("language"),
                        "codes": msg.get("codes"),
                    })
            except (json.JSONDecodeError, KeyError):
                pass
            return ("text", None)
        data = raw.get("bytes", b"")
        if data and len(data) >= 100:
            return ("audio", data)
        return ("skip", None)

    async def drain_latest_audio(initial_data: bytes) -> bytes:
        """After receiving one audio chunk, drain any MORE pending chunks.
        Return only the LATEST one. This prevents queue buildup when
        Whisper processing is slower than chunk arrival (multi-speaker bursts).
        """
        latest = initial_data
        dropped = 0
        while True:
            try:
                # Try to get more audio with zero wait — if nothing, break
                kind, payload = await asyncio.wait_for(receive_one(), timeout=0.01)
            except asyncio.TimeoutError:
                break
            except Exception:
                break
            if kind == "audio":
                latest = payload
                dropped += 1
            elif kind == "config":
                nonlocal preferred_language
                preferred_language = payload
                logger.info(f"[conn-{my_id}] Config (mid-drain): language = {payload}")
        if dropped > 0:
            logger.info(f"[conn-{my_id}] Dropped {dropped} stale chunks, kept latest")
        return latest

    try:
        while True:
            # If a newer connection exists, stop processing immediately
            if is_stale():
                logger.info(f"[conn-{my_id}] Stale — newer connection exists, closing")
                break

            kind, payload = await receive_one()

            if kind == "config":
                cfg = payload or {}
                # 'codes' is an array of language codes the user expects in this meeting
                codes = cfg.get("codes")
                if codes and isinstance(codes, list) and len(codes) > 0:
                    meeting_languages = {c for c in codes if c}
                else:
                    meeting_languages = None
                # 'language' is the legacy single-language hint
                preferred_language = cfg.get("language")
                # 'speakers' is {speaker_id(str): language_code} — per-speaker overrides
                sp = cfg.get("speakers")
                if isinstance(sp, dict):
                    speaker_languages = {str(k): v for k, v in sp.items() if v}

                # License key validation (only enforced when REQUIRE_LICENSE is set)
                license_key = cfg.get("license_key")
                if require_license:
                    try:
                        import license_store
                        valid, reason = license_store.validate_license(license_key or "")
                        license_validated = valid
                        if not valid:
                            logger.warning(f"[conn-{my_id}] License invalid: {reason}")
                            await safe_send(websocket, {
                                "status": "license_error",
                                "reason": reason or "license required",
                            })
                            await websocket.close(code=4001, reason="invalid license")
                            return
                        logger.info(f"[conn-{my_id}] License validated")
                    except Exception as e:
                        logger.error(f"[conn-{my_id}] License check crashed: {e}")
                        await safe_send(websocket, {"status": "license_error", "reason": str(e)})
                        await websocket.close(code=4001, reason="license check failed")
                        return

                logger.info(f"[conn-{my_id}] Config: meeting_langs={meeting_languages}, lang={preferred_language}, speakers={speaker_languages}, license_required={require_license}")
                await safe_send(websocket, {"status": "config_ok",
                                            "codes": list(meeting_languages) if meeting_languages else None,
                                            "language": preferred_language,
                                            "license_validated": license_validated})
                continue
            elif kind != "audio":
                continue

            # Block audio processing if a license is required but not yet validated
            if not license_validated:
                logger.warning(f"[conn-{my_id}] Audio received before license validation — dropping")
                await safe_send(websocket, {"status": "license_error", "reason": "send config with valid license_key first"})
                continue

            # Process chunks sequentially (no dropping — user's speech must not be lost)
            data = payload

            # Bail out if stale BEFORE doing any work
            if is_stale():
                logger.info(f"[conn-{my_id}] Stale, dropping chunk")
                continue

            chunk_count += 1
            cnum = chunk_count

            input_path = None
            wav_path = None
            try:
                # Save raw audio
                with tempfile.NamedTemporaryFile(suffix=".webm", delete=False) as f:
                    f.write(data)
                    input_path = f.name

                # Convert to WAV
                wav_path = input_path.replace(".webm", ".wav")
                ok = await asyncio.to_thread(convert_to_wav, input_path, wav_path)
                if not ok:
                    continue

                if is_stale():
                    continue

                # ── Energy pre-filter: skip silent chunks instantly ──
                has_energy = await asyncio.to_thread(check_audio_energy, wav_path)
                if not has_energy:
                    logger.info(f"[conn-{my_id}] #{cnum} Silent (skipped Whisper)")
                    await safe_send(websocket, {"status": "no_speech"})
                    continue

                if is_stale():
                    continue

                # ── Voice fingerprint: identify speaker + detect overlap ──
                fp_result = await asyncio.to_thread(voice_fingerprint.analyze_chunk, wav_path)
                chunk_speaker_id = fp_result.get("speaker_id")
                chunk_is_overlap = fp_result.get("is_overlap", False)
                logger.info(f"[conn-{my_id}] #{cnum} Speaker={chunk_speaker_id} overlap={chunk_is_overlap}")

                # ── GLOBAL LOCK: only ONE Whisper call at a time ──
                async with WHISPER_LOCK:
                    if is_stale():
                        logger.info(f"[conn-{my_id}] Stale after acquiring lock, skipping")
                        continue

                    t0 = time.time()
                    # Priority order: speaker-specific override > single meeting lang > meeting set (auto)
                    effective_lang = preferred_language
                    if chunk_speaker_id is not None and str(chunk_speaker_id) in speaker_languages:
                        effective_lang = speaker_languages[str(chunk_speaker_id)]
                        logger.info(f"[conn-{my_id}] #{cnum} Using speaker override: {effective_lang}")
                    elif meeting_languages and len(meeting_languages) == 1:
                        effective_lang = next(iter(meeting_languages))
                    logger.info(f"[conn-{my_id}] #{cnum} Whisper ({effective_lang or 'auto'}, allowed={meeting_languages})...")
                    result = await asyncio.to_thread(
                        translate_to_english, model, wav_path, effective_lang, meeting_languages
                    )
                    elapsed = time.time() - t0

                if is_stale():
                    continue

                if result is None:
                    logger.info(f"[conn-{my_id}] #{cnum} No speech ({elapsed:.1f}s)")
                    await safe_send(websocket, {"status": "no_speech"})
                    continue

                # Attach speaker info to the response
                if chunk_speaker_id is not None:
                    result["speaker_id"] = chunk_speaker_id
                if chunk_is_overlap:
                    result["is_overlap"] = True

                # ── Deduplication: skip if same text as last sent ──
                current_text = result.get("text", "").strip().lower()
                if current_text and current_text == last_sent_text:
                    logger.info(f"[conn-{my_id}] #{cnum} DEDUP skipped: \"{result['text'][:40]}\"")
                    continue
                last_sent_text = current_text

                logger.info(f"[conn-{my_id}] #{cnum} ✓ [{result['language']}] "
                            f"\"{result['text'][:60]}\" ({elapsed:.1f}s)")
                await safe_send(websocket, result)

            except Exception as chunk_err:
                logger.error(f"[conn-{my_id}] #{cnum} ERROR: {chunk_err}")
            finally:
                for p in [input_path, wav_path]:
                    if p and os.path.exists(p):
                        try:
                            os.unlink(p)
                        except Exception:
                            pass

    except WebSocketDisconnect:
        logger.info(f"[conn-{my_id}] Disconnected")
    except Exception as e:
        logger.error(f"[conn-{my_id}] Error: {e}")


# Whitelist of 13 target languages + English — constrains auto-detect
# to prevent misdetection as Norwegian/Javanese/Welsh/etc.
SUPPORTED_LANGS = {"en", "fr", "es", "pt", "de", "ru", "tr", "ja", "ko", "zh",
                   "ar", "hi", "ur", "bn", "pa"}


LANGUAGE_NAMES = {
    "ur": "Urdu", "hi": "Hindi", "en": "English", "fr": "French",
    "es": "Spanish", "pt": "Portuguese", "ar": "Arabic", "de": "German",
    "it": "Italian", "ja": "Japanese", "ko": "Korean", "zh": "Chinese",
    "ru": "Russian", "tr": "Turkish", "pa": "Punjabi", "bn": "Bengali",
    "ta": "Tamil", "te": "Telugu", "fa": "Persian", "nl": "Dutch",
    "pl": "Polish", "sv": "Swedish", "no": "Norwegian", "da": "Danish",
    "fi": "Finnish", "el": "Greek", "cs": "Czech", "ro": "Romanian",
    "th": "Thai", "vi": "Vietnamese", "id": "Indonesian", "ms": "Malay",
    "uk": "Ukrainian", "he": "Hebrew", "sw": "Swahili",
}


# Whisper hallucination SUBSTRINGS — if any appears in the output, it's fake.
# These are YouTube-style phrases Whisper generates on silence/noise.
HALLUCINATION_SUBSTRINGS = [
    # English YouTube hallucinations
    "thank you for watching",
    "thanks for watching",
    "thank you for your support",
    "thank you for your attention",
    "thanks for your support",
    "subscribe to our channel",
    "please subscribe",
    "like and subscribe",
    "see you in the next video",
    "see you next time",
    "thanks for listening",
    "thank you for listening",
    "don't forget to subscribe",
    "hit the like button",
    "leave a comment",
    "share this video",
    "bell icon",
    "notification bell",
    "in the next episode",
    "stay tuned",
    "follow us on",
    "check out our",
    "link in the description",
    "sponsored by",
    "watching this video",
    "i hope you enjoyed",
    "if you enjoyed",
    "please leave a like",
    "new video every",
    "don't forget to like",
    # French hallucinations
    "sous-titres",
    "amara.org",
    "merci pour votre soutien",
    "merci d'avoir regard",
    "abonnez-vous",
    "n'oubliez pas de",
    # Spanish hallucinations
    "gracias por ver",
    "suscribete",
    "no olvides",
    # Portuguese hallucinations
    "obrigado por assistir",
    "inscreva-se",
    # German hallucinations
    "danke f\u00fcrs zuschauen",
    "abonnieren",
    # Subtitle/caption markers (all languages)
    "subtitles by",
    "subtitles created",
    "translated by",
    "captions by",
    "transcribed by",
    # Religious/generic Whisper hallucinations
    "the holy quran says",
    "holy quran says",
    "allah miyaa",
    "konikaruyaa",
    "peace be upon him",
    "bismillah",
    "oh my god oh my god",
    # Music/noise hallucinations
    "music playing",
    "[music]",
    "(music)",
    "♪",
    "[applause]",
    "(applause)",
    "[laughter]",
    "(laughter)",
]


def is_hallucination(text: str) -> bool:
    """Detect common Whisper hallucination phrases using substring matching."""
    clean = text.strip().lower().rstrip(".")

    # Reject text that's only punctuation/dots/symbols (e.g. "· · · · · ·")
    alpha_count = sum(1 for c in clean if c.isalpha())
    if alpha_count < 3:
        logger.info(f"   Hallucination (only punctuation): \"{clean[:40]}\"")
        return True

    # Substring match — catches "Thank you for watching this video" etc.
    for phrase in HALLUCINATION_SUBSTRINGS:
        if phrase in clean:
            return True

    # Very short generic outputs (1-3 words) are almost always hallucinations
    # Real speech produces longer, meaningful sentences
    SHORT_HALLUCINATIONS = {
        "goodbye", "bye bye", "thank you", "thanks", "bye", "yes", "no",
        "okay", "help", "what is it", "i'm sorry", "sorry", "yachting",
        "hello", "hi", "oh", "ah", "hmm", "huh", "wow", "stop",
        "please", "what", "why", "how", "really", "right", "sure",
        "i see", "go ahead", "come on", "let's go", "oh my god",
        "oh no", "no way", "of course", "i know", "i don't know",
        "i can't", "i will", "i am", "it is", "that's it",
        "can you say", "you know", "i think", "i mean",
    }
    if clean in SHORT_HALLUCINATIONS:
        return True

    # Any text 3 words or fewer is likely hallucination (real speech is longer)
    words = clean.split()
    if len(words) <= 3:
        logger.info(f"   Hallucination (too short, {len(words)} words): \"{clean}\"")
        return True

    # Import at top so Counter is always available below
    from collections import Counter

    # Repeated phrases: if any sentence appears 2+ times
    sentences = [s.strip() for s in clean.replace("?", ".").replace("!", ".").split(".") if s.strip()]
    if len(sentences) >= 2:
        counts = Counter(s.lower() for s in sentences)
        if counts.most_common(1)[0][1] >= 2:
            logger.info(f"   Hallucination (repeated sentence): \"{clean[:60]}\"")
            return True

    # Intra-text repetition: same 3+ word phrase appears twice in the output
    # Catches: "the main show, it's the main show"
    words_for_phrase = clean.split()
    if len(words_for_phrase) >= 6:
        for i in range(len(words_for_phrase) - 5):
            phrase = " ".join(words_for_phrase[i:i+3])
            rest = " ".join(words_for_phrase[i+3:])
            if phrase in rest and len(phrase) > 8:
                logger.info(f"   Hallucination (repeated phrase '{phrase}')")
                return True

    # Repeated word patterns (same word 4+ times in output)
    if len(words) >= 6:
        word_counts = Counter(w.lower() for w in words)
        most_common_word, count = word_counts.most_common(1)[0]
        if count >= 4 and most_common_word not in {"the", "a", "is", "and", "to", "of", "in", "i"}:
            logger.info(f"   Hallucination (word repeated {count}x): \"{most_common_word}\"")
            return True

    # Garbled/nonsense detection: "directory was built by TRT", "betiming"
    GARBLED_MARKERS = ["directory was built", "betiming", "trt to voice", "this video was"]
    for marker in GARBLED_MARKERS:
        if marker in clean:
            return True

    return False


def filter_low_confidence_segments(segments) -> str:
    """Collect segments, filtering out low-confidence ones individually."""
    texts = []
    for seg in segments:
        # Balanced: skip only very low-confidence segments (real speech is usually > -2.0)
        if seg.avg_logprob < -2.0:
            logger.info(f"   SKIP segment (low conf {seg.avg_logprob:.2f}): \"{seg.text.strip()[:40]}\"")
            continue
        # Balanced: skip only high no-speech probability
        if hasattr(seg, 'no_speech_prob') and seg.no_speech_prob > 0.65:
            logger.info(f"   SKIP segment (no_speech {seg.no_speech_prob:.2f}): \"{seg.text.strip()[:40]}\"")
            continue
        texts.append(seg.text.strip())
    return " ".join(texts).strip()


def translate_to_english(model, audio_file: str, preferred_language: str = None, allowed_langs: set = None) -> dict | None:
    """Whisper transcribes → argostranslate translates to English.

    Architecture:
    - Whisper ONLY does transcription (task="transcribe") — it's reliable at this
    - argostranslate handles the actual translation — dedicated translation model
    - This avoids Whisper's broken task="translate" which often copies source text

    Single Whisper pass = fast (~5-8s on small model)
    argostranslate = near-instant text translation
    """
    from translator import translate_to_english as argos_translate

    try:
        lang = preferred_language
        is_english = lang == "en"

        # Simplified pipeline: Whisper does BOTH transcribe + translate in one pass
        # For non-English: task="translate" outputs English directly
        # For English: task="transcribe" outputs the English text
        # This is faster and more reliable than the argos approach.

        # If forced language is English, just transcribe
        if is_english:
            whisper_kwargs = dict(
                task="transcribe", language="en",
                beam_size=2, condition_on_previous_text=False,
                no_speech_threshold=0.85, log_prob_threshold=-2.0,
                compression_ratio_threshold=2.4,
            )
        # If forced non-English language, translate directly
        elif lang:
            whisper_kwargs = dict(
                task="translate", language=lang,
                beam_size=2, condition_on_previous_text=False,
                no_speech_threshold=0.85, log_prob_threshold=-2.0,
                compression_ratio_threshold=2.4,
            )
        # Auto-detect: transcribe first to determine language
        else:
            whisper_kwargs = dict(
                task="transcribe",
                beam_size=2, condition_on_previous_text=False,
                no_speech_threshold=0.85, log_prob_threshold=-2.0,
                compression_ratio_threshold=2.4,
            )

        segs, info = model.transcribe(audio_file, **whisper_kwargs)
        result_text = filter_low_confidence_segments(segs)
        detected_lang = lang or info.language or "en"
        lang_prob = getattr(info, "language_probability", 1.0) or 1.0

        logger.info(f"   [{detected_lang}] ({lang_prob:.0%}): \"{result_text[:80]}\"")

        # ── Auto-detect language whitelist ──
        # Use the meeting-specific allowed_langs if set, otherwise fall back to all supported.
        active_whitelist = allowed_langs if allowed_langs else SUPPORTED_LANGS
        if not lang and detected_lang not in active_whitelist:
            all_probs = getattr(info, "all_language_probs", None) or []
            if isinstance(all_probs, dict):
                all_probs = list(all_probs.items())

            # Find top-scoring language that IS in our whitelist
            whitelisted = [(lg, p) for lg, p in all_probs if lg in active_whitelist]
            if not whitelisted:
                logger.info(f"   FILTERED: no supported language (got {detected_lang})")
                return None

            best_lang, best_prob = max(whitelisted, key=lambda x: x[1])

            # Trust the user's whitelist: if they explicitly narrowed to a small set,
            # we accept low probabilities (audio energy filter already screened silence).
            # Otherwise require a meaningful probability.
            min_prob = 0.02 if len(active_whitelist) <= 5 else 0.15
            if best_prob < min_prob:
                logger.info(f"   FILTERED: best whitelisted lang {best_lang} has only {best_prob:.1%} (min {min_prob:.0%})")
                return None

            logger.info(f"   Whitelist override: {detected_lang} → {best_lang} ({best_prob:.0%})")
            detected_lang = best_lang

            # Re-run Whisper with the forced whitelisted language for better results
            if best_lang == "en":
                rerun_kwargs = dict(task="transcribe", language="en",
                    beam_size=2, condition_on_previous_text=False,
                    no_speech_threshold=0.85, log_prob_threshold=-2.0,
                    compression_ratio_threshold=2.4)
            else:
                rerun_kwargs = dict(task="translate", language=best_lang,
                    beam_size=2, condition_on_previous_text=False,
                    no_speech_threshold=0.85, log_prob_threshold=-2.0,
                    compression_ratio_threshold=2.4)

            segs2, _ = model.transcribe(audio_file, **rerun_kwargs)
            rerun_text = filter_low_confidence_segments(segs2)
            if rerun_text:
                result_text = rerun_text
                logger.info(f"   Re-run [{best_lang}]: \"{rerun_text[:80]}\"")

            # After whitelist override, behave as if we'd forced this language
            # so we skip the auto-detect translate pass below
            lang = best_lang
            is_english = best_lang == "en"

        # If transcribe pass produced hallucination, bail out
        if result_text and is_hallucination(result_text):
            logger.info(f"   FILTERED hallucination: \"{result_text[:60]}\"")
            return None

        # Case 1: Text is English (forced or detected) → return as-is (need text!)
        if detected_lang == "en":
            if not result_text:
                return None
            return {
                "language": "en",
                "language_name": "English",
                "text": result_text,
                "original_text": None,
            }

        # Case 2: Forced non-English language → Whisper already translated to English
        if lang:
            if not result_text:
                return None
            return {
                "language": lang,
                "language_name": LANGUAGE_NAMES.get(lang, lang.upper()),
                "text": result_text,
                "original_text": None,
            }

        # Case 3: Auto-detect found non-English → run translate pass
        # (Even if pass 1 had no text, translate pass might succeed — don't skip!)
        original_text = result_text  # may be empty
        logger.info(f"   Running translate pass for auto-detected {detected_lang}...")
        t_segs, _ = model.transcribe(
            audio_file, task="translate", language=detected_lang,
            beam_size=2, condition_on_previous_text=False,
            no_speech_threshold=0.85, log_prob_threshold=-2.0,
        )
        translated = filter_low_confidence_segments(t_segs)

        if not translated:
            # Both passes empty → genuinely no speech
            if not original_text:
                return None
            logger.info(f"   Translate pass produced empty, showing original")
            return {
                "language": detected_lang,
                "language_name": LANGUAGE_NAMES.get(detected_lang, detected_lang.upper()),
                "text": original_text,
                "original_text": None,
            }

        # If translation is same as original, Whisper just copied the source —
        # still return the text so user sees SOMETHING (better than nothing)
        if original_text and translated.strip().lower() == original_text.strip().lower():
            logger.info(f"   Translation same as source, returning original text")
            return {
                "language": detected_lang,
                "language_name": LANGUAGE_NAMES.get(detected_lang, detected_lang.upper()),
                "text": original_text,
                "original_text": None,
            }

        if is_hallucination(translated):
            logger.info(f"   FILTERED hallucination: \"{translated[:60]}\"")
            return None

        return {
            "language": detected_lang,
            "language_name": LANGUAGE_NAMES.get(detected_lang, detected_lang.upper()),
            "text": translated,
            "original_text": original_text,
        }
    except Exception as e:
        logger.error(f"   Transcription error: {e}", exc_info=True)
        return None
