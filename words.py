"""Getting word data from outside sources.

fetch_word_data() is the only place that knows where card data comes from
(now: the Claude API), so the rest of the app does not care.
"""
import copy
import json
import logging
import os
import re
import time

import requests

log = logging.getLogger(__name__)

API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2023-06-01"
MODEL = "claude-haiku-5-5"    # cheapest model, plenty for dictionary cards
TIMEOUT = 30                  # seconds; an LLM is slower than a plain dictionary API
MAX_TOKENS = 4000             # room for the answer even if the model "thinks" first

MAX_WORD_LENGTH = 60
MAX_MEANINGS = 6              # keep stickies compact
MAX_SYNONYMS = 5
WORD_RE = re.compile(r"^[a-z][a-z' -]*$")   # English letters, apostrophe, hyphen, space

# The preview and the later "Add" click must show the SAME card (an LLM may answer
# differently each time), so the last answers are kept in memory for a few minutes.
CACHE_SECONDS = 600
_cache = {}                   # word -> (time, card)

SYSTEM_PROMPT = """You are a dictionary for a Russian-speaking learner of English.
The user message contains one English word or short phrase.
Reply with ONE JSON object and nothing else (no markdown, no comments).

If it is not a real English word or phrase (a typo, a made-up word, another language):
{"found": false}

Otherwise:
{"found": true,
 "phonetic": "/IPA transcription/",
 "translation": "short Russian translation, 1-3 most common options separated by commas",
 "meanings": [
   {"part_of_speech": "noun|verb|adjective|adverb|...",
    "definition": "one short, simple English definition (learner level)",
    "example": "one natural example sentence with the word",
    "synonyms": ["up to 5 synonyms, may be empty"]}
 ]}

Give the 2-5 most common meanings, most frequent first. Never invent meanings."""


class WordNotFound(Exception):
    """The word does not exist (or is not an English word)."""


class LookupUnavailable(Exception):
    """The Claude API is down, slow, misconfigured or returned garbage."""


def fetch_word_data(word):
    """Return a card dict for `word` (already normalized):

    {"word": str, "phonetic": str|None, "translation": str|None,
     "meanings": [{"part_of_speech", "definition", "example", "synonyms": [..]}]}
    """
    if not word or len(word) > MAX_WORD_LENGTH or not WORD_RE.match(word):
        raise WordNotFound(word)

    hit = _cache.get(word)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return copy.deepcopy(hit[1])

    card = _card_from_data(word, _ask_claude(word))
    if card is None:
        raise WordNotFound(word)

    _cache[word] = (time.time(), card)
    if len(_cache) > 100:                      # keep memory small
        oldest = min(_cache, key=lambda w: _cache[w][0])
        del _cache[oldest]
    return copy.deepcopy(card)


def _ask_claude(word):
    """One request to the Claude API. Returns the parsed JSON (a dict)."""
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        log.error("ANTHROPIC_API_KEY is not set")
        raise LookupUnavailable("no API key")

    try:
        resp = requests.post(
            API_URL,
            headers={"x-api-key": key, "anthropic-version": API_VERSION},
            json={
                "model": MODEL,
                "max_tokens": MAX_TOKENS,
                "system": SYSTEM_PROMPT,
                "messages": [{"role": "user", "content": word}],
            },
            timeout=TIMEOUT,
        )
    except requests.RequestException as exc:
        log.error("Claude API request failed: %s", exc)
        raise LookupUnavailable(str(exc)) from exc

    if resp.status_code != 200:
        # 401 = bad key, 429 = rate limit / no credit, 5xx = their side
        log.error("Claude API HTTP %s: %s", resp.status_code, resp.text[:300])
        raise LookupUnavailable("HTTP %s" % resp.status_code)

    try:
        body = resp.json()
        # Keep only the text blocks (the answer may also contain "thinking" blocks).
        text = "".join(b.get("text", "") for b in body["content"] if b.get("type") == "text")
        start, end = text.index("{"), text.rindex("}")
        return json.loads(text[start:end + 1])
    except (ValueError, KeyError, TypeError) as exc:
        log.error("Unreadable Claude answer: %s", resp.text[:300])
        raise LookupUnavailable("bad answer") from exc


def _card_from_data(word, data):
    """Check and clean what the model returned. None = the word was not found."""
    if not isinstance(data, dict) or not data.get("found"):
        return None

    meanings = []
    for m in data.get("meanings") or []:
        if not isinstance(m, dict) or not _text(m.get("definition")):
            continue
        synonyms = [_text(s) for s in (m.get("synonyms") or []) if _text(s)]
        meanings.append({
            "part_of_speech": _text(m.get("part_of_speech"), 50) or None,
            "definition": _text(m["definition"], 1000),
            "example": _text(m.get("example"), 500) or None,
            "synonyms": list(dict.fromkeys(synonyms))[:MAX_SYNONYMS],
        })
    meanings = meanings[:MAX_MEANINGS]
    if not meanings:
        return None

    return {
        "word": word,
        "phonetic": _text(data.get("phonetic"), 100) or None,
        "translation": _text(data.get("translation"), 200) or None,
        "meanings": meanings,
    }


def _text(value, limit=100):
    """Any value -> trimmed string of at most `limit` characters ('' if not a string)."""
    return value.strip()[:limit] if isinstance(value, str) else ""


def generate_examples(word, level, known_words):
    """Next step: Russian sentences for the translation exercise. Not used yet."""
    raise NotImplementedError("Planned for the next step")
