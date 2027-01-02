"""All database access lives here, so the storage can be swapped later."""
import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# Absolute path: works the same locally and on PythonAnywhere.
DB_PATH = os.path.join(BASE_DIR, "sticky.db")
SCHEMA_PATH = os.path.join(BASE_DIR, "schema.sql")


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row            # access columns by name
    conn.execute("PRAGMA foreign_keys = ON")  # needed for ON DELETE CASCADE
    return conn


def init_db():
    """Create tables if they do not exist yet."""
    with open(SCHEMA_PATH, encoding="utf-8") as f:
        schema = f.read()
    conn = get_connection()
    conn.executescript(schema)
    _migrate(conn)
    conn.commit()
    conn.close()


def _migrate(conn):
    """Add columns that appeared after the first version to an EXISTING database
    (CREATE TABLE IF NOT EXISTS does not change tables that already exist)."""
    columns = [row["name"] for row in conn.execute("PRAGMA table_info(words)")]
    if "translation" not in columns:
        conn.execute("ALTER TABLE words ADD COLUMN translation TEXT")
    if "progress" not in columns:
        conn.execute("ALTER TABLE words ADD COLUMN progress INTEGER NOT NULL DEFAULT 0")
    if "next_review_at" not in columns:
        conn.execute("ALTER TABLE words ADD COLUMN next_review_at TEXT")
    columns = [row["name"] for row in conn.execute("PRAGMA table_info(sentences)")]
    if "alternatives" not in columns:
        conn.execute("ALTER TABLE sentences ADD COLUMN alternatives TEXT")


def count_words():
    conn = get_connection()
    row = conn.execute("SELECT COUNT(*) AS n FROM words").fetchone()
    conn.close()
    return row["n"]


def _escape_like(text):
    """Make % and _ in user input match literally in a LIKE query."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# First saved definition is shown as a short hint next to the word.
_WORD_WITH_HINT = """
    SELECT w.id, w.word, w.status, w.level, w.translation, w.progress,
           (SELECT m.definition FROM meanings m
            WHERE m.word_id = w.id ORDER BY m.id LIMIT 1) AS definition
    FROM words w
"""


def find_words_by_prefix(prefix, limit=20):
    """Words that start with `prefix` (already normalized), alphabetical."""
    conn = get_connection()
    rows = conn.execute(
        _WORD_WITH_HINT + " WHERE w.word LIKE ? ESCAPE '\\' ORDER BY w.word LIMIT ?",
        (_escape_like(prefix) + "%", limit),
    ).fetchall()
    conn.close()
    return rows


def list_all_words(status=None):
    """All words alphabetically; with `status` only the words that have this status."""
    conn = get_connection()
    if status:
        rows = conn.execute(
            _WORD_WITH_HINT + " WHERE w.status = ? ORDER BY w.word", (status,)
        ).fetchall()
    else:
        rows = conn.execute(_WORD_WITH_HINT + " ORDER BY w.word").fetchall()
    conn.close()
    return rows


class DuplicateWord(Exception):
    """The word is already in the dictionary (unique index on words.word)."""


def get_word_card(word):
    """Full saved card for an exact (normalized) word, or None."""
    conn = get_connection()
    w = conn.execute(
        "SELECT id, word, phonetic, translation, level, status, progress FROM words WHERE word = ?", (word,)
    ).fetchone()
    if w is None:
        conn.close()
        return None
    rows = conn.execute(
        "SELECT part_of_speech, definition, example, synonyms "
        "FROM meanings WHERE word_id = ? ORDER BY id",
        (w["id"],),
    ).fetchall()
    conn.close()
    return {
        "word": w["word"],
        "phonetic": w["phonetic"],
        "translation": w["translation"],
        "level": w["level"],
        "status": w["status"],
        "progress": w["progress"],
        "meanings": [
            {
                "part_of_speech": r["part_of_speech"],
                "definition": r["definition"],
                "example": r["example"],
                "synonyms": [s.strip() for s in (r["synonyms"] or "").split(",") if s.strip()],
            }
            for r in rows
        ],
    }


def _insert_meanings(conn, word_id, meanings):
    for m in meanings:
        conn.execute(
            "INSERT INTO meanings (word_id, part_of_speech, definition, example, synonyms) "
            "VALUES (?, ?, ?, ?, ?)",
            (word_id, m["part_of_speech"], m["definition"], m["example"], ", ".join(m["synonyms"])),
        )


def add_word(card):
    """Save a card (word + meanings) in one transaction. Raises DuplicateWord."""
    conn = get_connection()
    try:
        with conn:  # commits on success, rolls back on error
            cur = conn.execute(
                "INSERT INTO words (word, phonetic, translation, level) VALUES (?, ?, ?, ?)",
                (card["word"], card.get("phonetic"), card.get("translation"), card.get("level")),
            )
            _insert_meanings(conn, cur.lastrowid, card["meanings"])
    except sqlite3.IntegrityError as exc:
        raise DuplicateWord(card["word"]) from exc
    finally:
        conn.close()


def update_word(word, phonetic, translation, meanings, level=None):
    """Replace transcription, translation, level and ALL meanings of a saved word (one transaction).
    Returns False if the word does not exist."""
    conn = get_connection()
    try:
        with conn:
            row = conn.execute("SELECT id FROM words WHERE word = ?", (word,)).fetchone()
            if row is None:
                return False
            conn.execute("UPDATE words SET phonetic = ?, translation = ?, level = ? WHERE id = ?",
                         (phonetic, translation, level, row["id"]))
            conn.execute("DELETE FROM meanings WHERE word_id = ?", (row["id"],))
            _insert_meanings(conn, row["id"], meanings)
        return True
    finally:
        conn.close()


def delete_word(word):
    """Delete a word; its meanings go away too (ON DELETE CASCADE). Returns True if deleted."""
    conn = get_connection()
    try:
        with conn:
            cur = conn.execute("DELETE FROM words WHERE word = ?", (word,))
        return cur.rowcount > 0
    finally:
        conn.close()


# ---- learning: status, level, sentences ----

def set_status(word, status):
    """Set words.status ('new' / 'learning' / 'known'). The practice progress is kept;
    the word becomes due right away. Returns True if the word exists."""
    conn = get_connection()
    try:
        with conn:
            cur = conn.execute(
                "UPDATE words SET status = ?, next_review_at = NULL WHERE word = ?",
                (status, word),
            )
        return cur.rowcount > 0
    finally:
        conn.close()


def reset_progress(word):
    """Progress back to 0/5 and due right away. A 'known' word returns to 'learning'
    (or to 'new' if it has no sentences to practise)."""
    conn = get_connection()
    try:
        with conn:
            conn.execute(
                "UPDATE words SET progress = 0, next_review_at = NULL, status = CASE "
                "WHEN status != 'known' THEN status "
                "WHEN EXISTS (SELECT 1 FROM sentences s WHERE s.word_id = words.id) THEN 'learning' "
                "ELSE 'new' END WHERE word = ?",
                (word,),
            )
    finally:
        conn.close()


def set_level(word, level):
    conn = get_connection()
    try:
        with conn:
            conn.execute("UPDATE words SET level = ? WHERE word = ?", (level, word))
    finally:
        conn.close()


def known_words(limit=30):
    """A random sample of words with status 'known' (they may be used in sentences)."""
    conn = get_connection()
    rows = conn.execute(
        "SELECT word FROM words WHERE status = 'known' ORDER BY RANDOM() LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [r["word"] for r in rows]


def save_sentences(word, sentences):
    """Replace the saved sentences of a word (one transaction). Returns False if no such word."""
    conn = get_connection()
    try:
        with conn:
            row = conn.execute("SELECT id FROM words WHERE word = ?", (word,)).fetchone()
            if row is None:
                return False
            conn.execute("DELETE FROM sentences WHERE word_id = ?", (row["id"],))
            for position, s in enumerate(sentences, start=1):
                conn.execute(
                    "INSERT INTO sentences (word_id, position, russian, english, distractors, alternatives) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (row["id"], position, s["russian"], s["english"], ", ".join(s["distractors"]),
                     "\n".join(s.get("alternatives", []))),
                )
        return True
    finally:
        conn.close()


def get_sentences(word):
    """Saved sentences of a word, easiest first. Empty list if there are none."""
    conn = get_connection()
    rows = conn.execute(
        "SELECT s.position, s.russian, s.english, s.distractors, s.alternatives "
        "FROM sentences s JOIN words w ON w.id = s.word_id "
        "WHERE w.word = ? ORDER BY s.position",
        (word,),
    ).fetchall()
    conn.close()
    return [
        {
            "position": r["position"],
            "russian": r["russian"],
            "english": r["english"],
            "distractors": [d.strip() for d in (r["distractors"] or "").split(",") if d.strip()],
            "alternatives": (r["alternatives"] or "").splitlines(),
        }
        for r in rows
    ]


# ---- practice (spaced repetition) ----
# A learning word is "due" when it has no next_review_at yet or that time has passed.
# Times are UTC strings made by SQLite itself, so they compare correctly as text.

_DUE = """
    w.status = 'learning'
    AND (w.next_review_at IS NULL OR w.next_review_at <= datetime('now'))
    AND EXISTS (SELECT 1 FROM sentences s WHERE s.word_id = w.id)
"""


def count_due():
    conn = get_connection()
    row = conn.execute("SELECT COUNT(*) AS n FROM words w WHERE " + _DUE).fetchone()
    conn.close()
    return row["n"]


def next_due_word():
    """One due word (word, progress) or None. Random order, but a word that was answered
    wrong in the last 30 minutes goes after all the others (it comes back at the end)."""
    conn = get_connection()
    row = conn.execute(
        "SELECT w.word, w.progress, w.level FROM words w WHERE " + _DUE +
        " ORDER BY (w.last_reviewed_at IS NOT NULL AND w.last_reviewed_at > datetime('now', '-30 minutes')),"
        " RANDOM() LIMIT 1"
    ).fetchone()
    conn.close()
    return row


def seconds_until_next_review():
    """Seconds until the nearest future review of a learning word, or None if nothing is scheduled."""
    conn = get_connection()
    row = conn.execute(
        "SELECT CAST(strftime('%s', MIN(next_review_at)) AS INTEGER) - CAST(strftime('%s', 'now') AS INTEGER) AS wait "
        "FROM words WHERE status = 'learning' AND next_review_at > datetime('now')"
    ).fetchone()
    conn.close()
    return row["wait"]


def count_by_status(status):
    conn = get_connection()
    row = conn.execute("SELECT COUNT(*) AS n FROM words WHERE status = ?", (status,)).fetchone()
    conn.close()
    return row["n"]


def get_review_state(word):
    """(status, progress) of a word as a Row, or None."""
    conn = get_connection()
    row = conn.execute("SELECT status, progress FROM words WHERE word = ?", (word,)).fetchone()
    conn.close()
    return row


def save_review(word, progress, status, days):
    """Store the result of one practice answer. `days` = days until the next review
    (0 = again right away); None = no next review. In SQLite datetime('now', NULL) is NULL."""
    modifier = None if days is None else "+%d days" % days
    conn = get_connection()
    try:
        with conn:
            conn.execute(
                "UPDATE words SET progress = ?, status = ?, last_reviewed_at = datetime('now'), "
                "next_review_at = datetime('now', ?) WHERE word = ?",
                (progress, status, modifier, word),
            )
    finally:
        conn.close()
