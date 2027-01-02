"""Practice: spaced repetition (Leitner boxes) and building one tile exercise.

Progress 0..5 per word. The sentence shown is number (progress + 1), easiest first.
Right answer: progress +1 and the next review is scheduled further away.
Wrong answer: progress -1 (not below 0) and the word comes back at the end of the session.
At 5/5 the word becomes 'known'.
"""
import random

import db

MAX_PROGRESS = 5
# progress reached -> days until the next review
INTERVAL_DAYS = {1: 1, 2: 3, 3: 7, 4: 14}
PUNCTUATION = '.,!?;:"“”()'   # stripped from the tiles, so commas and the final dot do not matter


def _is_i_form(token):
    return token == "I" or token.startswith("I'") or token.startswith("I’")


def _tokens(sentence):
    """'Yesterday, I went home.' -> ['yesterday', 'I', 'went', 'home']
    (the first word is lowercased so a capital letter does not give it away)."""
    tokens = [t.strip(PUNCTUATION) for t in sentence.split()]
    tokens = [t for t in tokens if t]
    if tokens and not _is_i_form(tokens[0]):
        tokens[0] = tokens[0].lower()
    return tokens


def next_exercise():
    """The next exercise as a dict, or None when nothing is due."""
    row = db.next_due_word()
    if row is None:
        return None
    sentences = db.get_sentences(row["word"])
    wanted = row["progress"] + 1
    sentence = next((s for s in sentences if s["position"] == wanted), sentences[-1])

    answer = _tokens(sentence["english"])
    lowered = {t.lower() for t in answer}
    distractors = [d for d in sentence["distractors"] if d.lower() not in lowered]
    tiles = answer + distractors
    shuffled = tiles[:]
    for _ in range(10):                       # make sure the tiles are not already in order
        random.shuffle(shuffled)
        if shuffled != tiles:
            break
    return {
        "word": row["word"],
        "progress": row["progress"],
        "level": row["level"],
        "russian": sentence["russian"],
        # accepted sentences as text, and the same sentences as lists of words (same order)
        "sentences": [sentence["english"]] + sentence["alternatives"],
        "answers": [answer] + [_tokens(a) for a in sentence["alternatives"]],
        "tiles": shuffled,
    }


def record_answer(word, correct):
    """Apply one answer. Returns {"progress", "status"} or None if the word is not in learning."""
    state = db.get_review_state(word)
    if state is None or state["status"] != "learning":
        return None
    if correct:
        progress = min(MAX_PROGRESS, state["progress"] + 1)
    else:
        progress = max(0, state["progress"] - 1)

    if progress >= MAX_PROGRESS:
        status, days = "known", None
    else:
        status = "learning"
        days = INTERVAL_DAYS[progress] if correct else 0
    db.save_review(word, progress, status, days)
    return {"progress": progress, "status": status}


def wait_text(seconds):
    """Seconds -> 'in 5 min' / 'in 3 h' / 'in 2 days'."""
    if seconds < 3600:
        return "in %d min" % max(1, round(seconds / 60))
    if seconds < 48 * 3600:
        return "in %d h" % round(seconds / 3600)
    return "in %d days" % round(seconds / 86400)


def summary():
    """Shown when nothing is due."""
    wait = db.seconds_until_next_review()
    return {
        "learning_count": db.count_by_status("learning"),
        "next_wait": wait_text(wait) if wait is not None else None,
    }
