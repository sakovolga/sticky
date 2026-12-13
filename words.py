"""Getting word data from outside sources.

fetch_word_data() is the only place that knows about dictionary APIs,
so it can be replaced by an LLM later without touching the rest of the app.
"""
from urllib.parse import quote

import requests

DICTIONARY_URL = "https://api.dictionaryapi.dev/api/v2/entries/en/"
DATAMUSE_URL = "https://api.datamuse.com/words"

TIMEOUT = 8                   # seconds to wait for the dictionary
MAX_WORD_LENGTH = 60
MAX_MEANINGS = 6              # keep stickies compact
MAX_DEFINITIONS_PER_POS = 2   # per part of speech
MAX_SYNONYMS = 5


class WordNotFound(Exception):
    """The word does not exist in the external dictionary."""


class LookupUnavailable(Exception):
    """The external dictionary is down, slow or returned garbage."""


def fetch_word_data(word):
    """Return a card dict for `word` (already normalized):

    {"word": str, "phonetic": str|None,
     "meanings": [{"part_of_speech", "definition", "example", "synonyms": [..]}]}
    """
    if not word or len(word) > MAX_WORD_LENGTH:
        raise WordNotFound(word)

    try:
        resp = requests.get(DICTIONARY_URL + quote(word, safe=""), timeout=TIMEOUT)
    except requests.RequestException as exc:
        raise LookupUnavailable(str(exc)) from exc

    if resp.status_code == 404:
        raise WordNotFound(word)
    if resp.status_code != 200:
        raise LookupUnavailable("HTTP %s" % resp.status_code)

    try:
        entries = resp.json()
    except ValueError as exc:
        raise LookupUnavailable("invalid JSON") from exc

    card = _parse_entries(word, entries)
    if card is None:
        raise WordNotFound(word)

    # Free Dictionary often has no synonyms; ask Datamuse once for the whole word.
    if not any(m["synonyms"] for m in card["meanings"]):
        card["meanings"][0]["synonyms"] = _fetch_synonyms(word)
    return card


def _parse_entries(word, entries):
    if not isinstance(entries, list):
        return None

    phonetic = None
    meanings = []
    for entry in entries:
        if phonetic is None:
            phonetic = entry.get("phonetic") or next(
                (p["text"] for p in entry.get("phonetics", []) if p.get("text")), None
            )
        for m in entry.get("meanings", []):
            pos = m.get("partOfSpeech")
            pos_synonyms = m.get("synonyms") or []
            for i, d in enumerate(m.get("definitions", [])[:MAX_DEFINITIONS_PER_POS]):
                if not d.get("definition"):
                    continue
                synonyms = list(d.get("synonyms") or [])
                if i == 0:  # synonyms of the whole part of speech go to its first definition
                    synonyms += pos_synonyms
                meanings.append({
                    "part_of_speech": pos,
                    "definition": d["definition"],
                    "example": d.get("example"),
                    "synonyms": _unique(synonyms)[:MAX_SYNONYMS],
                })

    meanings = meanings[:MAX_MEANINGS]
    if not meanings:
        return None
    return {"word": word, "phonetic": phonetic, "meanings": meanings}


def _fetch_synonyms(word):
    """Optional extra: if Datamuse fails, the card is simply saved without synonyms."""
    try:
        resp = requests.get(
            DATAMUSE_URL, params={"rel_syn": word, "max": MAX_SYNONYMS}, timeout=5
        )
        resp.raise_for_status()
        return [item["word"] for item in resp.json()][:MAX_SYNONYMS]
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return []


def _unique(items):
    seen, result = set(), []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def generate_examples(word, level, known_words):
    """Future: ask the Claude API for example sentences (levels A1-C2). Not used in MVP."""
    raise NotImplementedError("Planned for a later version")
