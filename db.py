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
    SELECT w.id, w.word, w.status, w.translation,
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


def list_all_words():
    conn = get_connection()
    rows = conn.execute(_WORD_WITH_HINT + " ORDER BY w.word").fetchall()
    conn.close()
    return rows


class DuplicateWord(Exception):
    """The word is already in the dictionary (unique index on words.word)."""


def get_word_card(word):
    """Full saved card for an exact (normalized) word, or None."""
    conn = get_connection()
    w = conn.execute(
        "SELECT id, word, phonetic, translation, level, status FROM words WHERE word = ?", (word,)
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
                "INSERT INTO words (word, phonetic, translation) VALUES (?, ?, ?)",
                (card["word"], card.get("phonetic"), card.get("translation")),
            )
            _insert_meanings(conn, cur.lastrowid, card["meanings"])
    except sqlite3.IntegrityError as exc:
        raise DuplicateWord(card["word"]) from exc
    finally:
        conn.close()


def update_word(word, phonetic, translation, meanings):
    """Replace transcription, translation and ALL meanings of a saved word (one transaction).
    Returns False if the word does not exist."""
    conn = get_connection()
    try:
        with conn:
            row = conn.execute("SELECT id FROM words WHERE word = ?", (word,)).fetchone()
            if row is None:
                return False
            conn.execute("UPDATE words SET phonetic = ?, translation = ? WHERE id = ?",
                         (phonetic, translation, row["id"]))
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
