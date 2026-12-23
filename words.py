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
LEVELS = ("A1", "A2", "B1", "B2", "C1", "C2")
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
 "level": "CEFR level of the most common meaning: A1, A2, B1, B2, C1 or C2",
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

    card = _card_from_data(word, _ask_claude(SYSTEM_PROMPT, word))
    if card is None:
        raise WordNotFound(word)

    _cache[word] = (time.time(), card)
    if len(_cache) > 100:                      # keep memory small
        oldest = min(_cache, key=lambda w: _cache[w][0])
        del _cache[oldest]
    return copy.deepcopy(card)


def _ask_claude(system_prompt, user_text, timeout=TIMEOUT):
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
                "system": system_prompt,
                "messages": [{"role": "user", "content": user_text}],
            },
            timeout=timeout,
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
        "level": _level(data.get("level")),
        "translation": _text(data.get("translation"), 200) or None,
        "meanings": meanings,
    }


def _text(value, limit=100):
    """Any value -> trimmed string of at most `limit` characters ('' if not a string)."""
    return value.strip()[:limit] if isinstance(value, str) else ""


def _level(value):
    """'b1' -> 'B1'; anything that is not a CEFR level -> None."""
    level = _text(value, 3).upper()
    return level if level in LEVELS else None


# ---- sentences for the translation exercise ----

SENTENCE_COUNT = 5
MAX_ALTERNATIVES = 6
KNOWN_WORDS_LIMIT = 30
SENTENCES_TIMEOUT = 60        # five sentences take longer than one dictionary card

SENTENCES_PROMPT = """You write translation exercises for a Russian-speaking learner of English.
The user message is a JSON object: {"word": target word, "level": its CEFR level or null,
"known_words": words the learner already knows (may be empty)}.

Write exactly 5 sentences. Every sentence must use the target word (any normal form of it,
for example a verb tense or a plural) in a natural, everyday way.
The STRUCTURE of the sentences gets harder from 1 to 5:
1. a short simple statement (5-8 words)
2. a simple sentence with a conjunction (and, but, because, so) or a place/time phrase
3. a question, a negative sentence, or a sentence with a modal verb
4. a sentence with a subordinate clause (when, if, that, who, which) or a conditional
5. a complex sentence: passive voice, perfect tense, reported speech or a relative clause (up to 16 words)

Vocabulary: apart from the target word, use only common words up to CEFR B1.
You may also use at most 2 words per sentence from "known_words", only when they fit naturally
(they can be above B1). Never use other difficult words. Vary subjects and topics between sentences.

For each sentence give:
- "russian": natural everyday Russian. It must lead to ONE obvious English translation, which is
  the "english" sentence: no idioms or slang, and do not leave the subject or the tense unclear.
- "english": the correct translation, with normal capitalization and final punctuation.
- "distractors": 2-3 single English words that are NOT in the sentence and look plausible as
  wrong tiles (a wrong verb form, a similar word). They must not make another correct translation.
- "alternatives": every OTHER correct word order of the "english" sentence: exactly the same words,
  none added, removed or changed, natural English, and the same meaning as the "russian" sentence
  (for example a time phrase moved to the beginning). Do not list an order that changes who does
  what. Use an empty list if there is no other natural order.

Also give "level": the CEFR level (A1-C2) of the most common meaning of the target word.

Reply with ONE JSON object and nothing else (no markdown):
{"level": "B1", "sentences": [{"russian": "...", "english": "...", "distractors": ["...", "..."], "alternatives": ["..."]}]}"""


def generate_examples(word, level, known_words):
    """Ask Claude for 5 sentences (RU + EN, easier -> harder structure) that use `word`.

    Returns {"level": "B1" or None, "sentences": [{"russian", "english", "distractors": [..], "alternatives": [..]}]}.
    Raises LookupUnavailable if the API fails or the answer is not usable.
    """
    request_json = json.dumps(
        {"word": word, "level": level, "known_words": list(known_words)[:KNOWN_WORDS_LIMIT]},
        ensure_ascii=False,
    )
    data = _ask_claude(SENTENCES_PROMPT, request_json, SENTENCES_TIMEOUT)
    sentences = _sentences_from_data(data)
    if len(sentences) < SENTENCE_COUNT:
        log.error("Claude returned only %d usable sentences for %r", len(sentences), word)
        raise LookupUnavailable("too few sentences")
    return {"level": _level(data.get("level")), "sentences": sentences[:SENTENCE_COUNT]}


def _word_list(sentence):
    """Lowercase words without punctuation, used to compare two sentences."""
    return re.findall(r"[a-z0-9]+(?:['-][a-z0-9]+)*", sentence.lower().replace("\u2019", "'"))


def _alternatives(english, raw):
    """Keep only real reorderings: exactly the same words as `english`, in a different order."""
    if not isinstance(raw, list):
        return []
    seen = [_word_list(english)]
    result = []
    for item in raw:
        text = " ".join(_text(item, 300).split())   # one line
        tokens = _word_list(text)
        if sorted(tokens) == sorted(seen[0]) and tokens not in seen:
            seen.append(tokens)
            result.append(text)
    return result[:MAX_ALTERNATIVES]


def _sentences_from_data(data):
    """Check and clean the sentences returned by the model."""
    raw = data.get("sentences") if isinstance(data, dict) else None
    if not isinstance(raw, list):
        return []
    result = []
    for s in raw:
        if not isinstance(s, dict):
            continue
        russian, english = _text(s.get("russian"), 300), _text(s.get("english"), 300)
        if not russian or not english:
            continue
        used = set(re.findall(r"[a-z']+", english.lower()))
        distractors = []
        for d in s.get("distractors") or []:
            d = re.sub(r"[^a-z']", "", _text(d, 30).lower())   # one plain lowercase word
            if d and d not in used and d not in distractors:
                distractors.append(d)
        result.append({"russian": russian, "english": english, "distractors": distractors[:3],
                       "alternatives": _alternatives(english, s.get("alternatives"))})
    return result
