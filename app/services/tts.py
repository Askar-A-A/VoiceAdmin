"""Our own text-to-speech for non-English prompts (VOICE_LANGUAGE=ru, for testing).

CarrierX's <Say> only has English voices, so in "ru" mode every <Say>text</Say>
in our FlexML is replaced with <Play>URL</Play>, where URL serves an mp3 we
generate with edge-tts (Microsoft's free neural voices).

Each phrase is generated once and cached in .tts_cache/<sha1 of text>.mp3, and
it's generated *before* the FlexML is returned, so when CarrierX fetches the
mp3 it's already there. The /voice/tts/ endpoint only serves files from that
cache, so it can't be used to voice arbitrary text.
"""
import asyncio
import hashlib
import re
import uuid
from pathlib import Path
from xml.sax.saxutils import escape, unescape

from app.core.config import settings

CACHE_DIR = Path(".tts_cache")
_SAY = re.compile(r"<Say>(.*?)</Say>", re.DOTALL)
KEY_PATTERN = re.compile(r"[0-9a-f]{40}")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def _key(text: str) -> str:
    # The voice is part of the key: changing VOICE_TTS_VOICE must not reuse old files.
    return hashlib.sha1(f"{settings.VOICE_TTS_VOICE}|{text}".encode("utf-8")).hexdigest()


def cached_file(key: str) -> Path | None:
    path = CACHE_DIR / f"{key}.mp3"
    return path if KEY_PATTERN.fullmatch(key) and path.is_file() else None


async def _generate(text: str) -> str | None:
    """mp3 for `text` in the cache; returns its key, or None if edge-tts failed."""
    key = _key(text)
    if cached_file(key):
        return key
    import edge_tts  # only needed in non-English mode

    CACHE_DIR.mkdir(exist_ok=True)
    # Unique name: two calls may voice the same sentence at the same moment.
    tmp = CACHE_DIR / f"{key}.{uuid.uuid4().hex}.part"
    try:
        audio = bytearray()
        async for chunk in edge_tts.Communicate(text, settings.VOICE_TTS_VOICE).stream():
            if chunk["type"] == "audio":
                audio.extend(chunk["data"])
        if not audio:
            raise RuntimeError("no audio received")
        tmp.write_bytes(audio)
        # Rename last, so a half-written file is never served. On Windows an antivirus
        # may still hold the new file for a moment, hence the retries.
        for attempt in range(5):
            try:
                tmp.replace(CACHE_DIR / f"{key}.mp3")
                return key
            except PermissionError:
                if cached_file(key):  # the other call finished first
                    return key
                await asyncio.sleep(0.2 * (attempt + 1))
        raise RuntimeError("cache file stayed locked")
    except Exception as e:
        print(f"TTS failed for {text[:40]!r}: {e}")
        return key if cached_file(key) else None
    finally:
        tmp.unlink(missing_ok=True)


def _sentences(text: str) -> list[str]:
    """One mp3 per sentence: menus share most sentences ("A greeting is recorded."),
    so only the ones with changing parts (numbers, dates) ever need generating."""
    # Pieces without letters or digits (a stray ".") have nothing to say.
    return [s for s in _SENTENCE_END.split(text.strip()) if any(ch.isalnum() for ch in s)]


async def say_to_play(xml: str, base_url: str) -> str:
    """Replace every <Say> with <Play>s of our own recording of the same text."""
    sentences = list(dict.fromkeys(s for m in _SAY.findall(xml) for s in _sentences(unescape(m))))
    keys = dict(zip(sentences, await asyncio.gather(*(_generate(s) for s in sentences))))

    def replace(match: re.Match) -> str:
        parts = _sentences(unescape(match.group(1)))
        if not all(keys.get(s) for s in parts):  # generation failed: keep <Say> so the call goes on
            return match.group(0)
        return "".join(f"<Play>{escape(f'{base_url}/voice/tts/{keys[s]}.mp3')}</Play>" for s in parts)

    return _SAY.sub(replace, xml)


async def warm_up() -> None:
    """Voice every fixed sentence of the catalog in advance (run at startup in "ru" mode),
    so a call doesn't wait for edge-tts. Sentences with {placeholders} are done on demand."""
    from app.services.prompts import RU

    sentences = {s for phrase in RU.values() for s in _sentences(phrase) if "{" not in s}
    todo = [s for s in sentences if not cached_file(_key(s))]
    limit = asyncio.Semaphore(4)

    async def one(sentence: str) -> None:
        async with limit:
            await _generate(sentence)

    await asyncio.gather(*(one(s) for s in todo))
    print(f"TTS warm-up: {len(sentences) - len(todo)} cached, {len(todo)} generated.")
