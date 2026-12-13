"""Insert a few test words. Run: python seed.py  (safe to run several times)."""
import db

TEST_WORDS = {
    "apple": ("noun", "A round fruit with red or green skin."),
    "apply": ("verb", "To make a formal request for something."),
    "apt": ("adjective", "Suitable or likely to do something."),
    "book": ("noun", "A set of printed pages bound together."),
    "bright": ("adjective", "Giving out a lot of light."),
    "brilliant": ("adjective", "Extremely clever or impressive."),
}

db.init_db()
conn = db.get_connection()
for word, (pos, definition) in TEST_WORDS.items():
    cur = conn.execute("INSERT OR IGNORE INTO words (word) VALUES (?)", (word,))
    if cur.rowcount:  # only add the meaning if the word was really new
        conn.execute(
            "INSERT INTO meanings (word_id, part_of_speech, definition) VALUES (?, ?, ?)",
            (cur.lastrowid, pos, definition),
        )
conn.commit()
conn.close()
print("Done. Words in dictionary:", db.count_words())
