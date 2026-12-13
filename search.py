"""Search logic: local dictionary first, external dictionaries second."""
import db
import words


def normalize_word(raw):
    """Words are stored and searched as lowercase without surrounding spaces."""
    return (raw or "").strip().lower()


def search_local(raw_query, limit=20):
    """Live search. Returns the normalized query, the exact saved card (if any)
    and other words that start with the query."""
    q = normalize_word(raw_query)
    if not q:
        return {"query": "", "saved": None, "matches": []}
    saved = db.get_word_card(q)
    matches = [w for w in db.find_words_by_prefix(q, limit) if w["word"] != q]
    return {"query": q, "saved": saved, "matches": matches}


def lookup(raw_query):
    """Explicit lookup of one word. Saved word -> no external request."""
    word = normalize_word(raw_query)
    if not word:
        return {"status": "empty"}
    saved = db.get_word_card(word)
    if saved:
        return {"status": "saved", "card": saved}
    try:
        card = words.fetch_word_data(word)
    except words.WordNotFound:
        return {"status": "not_found", "word": word}
    except words.LookupUnavailable:
        return {"status": "unavailable", "word": word}
    return {"status": "preview", "card": card}


def add_to_dictionary(raw_word, translation=None):
    """Fetch the card and save it (with an optional hand-typed translation).
    Never saves the same word twice."""
    word = normalize_word(raw_word)
    if not word:
        return {"status": "empty"}
    saved = db.get_word_card(word)
    if saved:
        return {"status": "duplicate", "card": saved}
    try:
        card = words.fetch_word_data(word)
    except words.WordNotFound:
        return {"status": "not_found", "word": word}
    except words.LookupUnavailable:
        return {"status": "unavailable", "word": word}
    typed = (translation or "").strip()
    if typed:                                  # a hand-typed translation wins over Claude's
        card["translation"] = typed
    try:
        db.add_word(card)
    except db.DuplicateWord:
        return {"status": "duplicate", "card": db.get_word_card(word)}
    return {"status": "added", "card": card, "total": db.count_words()}
