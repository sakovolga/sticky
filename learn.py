"""Learning flow: put a word into learning (generating its sentences) or take it out."""
import db
import words


def start_learning(word):
    """Status -> 'learning'. Sentences are generated only if the word has none yet,
    so stopping and starting again costs nothing.

    Returns {"ok": bool, "status": current word status or None, "error": None|"unavailable"|"not_in_dictionary"}.
    """
    card = db.get_word_card(word)
    if card is None:
        return {"ok": False, "status": None, "error": "not_in_dictionary"}
    if card["status"] == "learning":   # already learning: keep the progress
        return {"ok": True, "status": "learning", "error": None}

    if not db.get_sentences(word):
        try:
            result = words.generate_examples(word, card["level"], db.known_words())
        except words.LookupUnavailable:
            return {"ok": False, "status": card["status"], "error": "unavailable"}
        db.save_sentences(word, result["sentences"])
        if not card["level"] and result["level"]:   # old words have no level yet
            db.set_level(word, result["level"])

    db.set_status(word, "learning")
    return {"ok": True, "status": "learning", "error": None}


def stop_learning(word):
    """Status 'learning' -> 'new'. The saved sentences stay."""
    card = db.get_word_card(word)
    if card is None:
        return {"ok": False, "status": None, "error": "not_in_dictionary"}
    if card["status"] == "learning":
        db.set_status(word, "new")
        return {"ok": True, "status": "new", "error": None}
    return {"ok": True, "status": card["status"], "error": None}
