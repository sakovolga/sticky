CREATE TABLE IF NOT EXISTS words (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    word             TEXT NOT NULL,                 -- lowercase, trimmed
    phonetic         TEXT,                          -- transcription, if available
    translation      TEXT,                          -- own translation (e.g. Russian), typed by hand
    level            TEXT,                          -- A1..C2, for the future
    status           TEXT NOT NULL DEFAULT 'new',   -- new / learning / known
    created_at       TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_reviewed_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_words_word ON words(word);

CREATE TABLE IF NOT EXISTS meanings (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    word_id        INTEGER NOT NULL REFERENCES words(id) ON DELETE CASCADE,
    part_of_speech TEXT,
    definition     TEXT NOT NULL,
    example        TEXT,
    synonyms       TEXT                             -- comma-separated for MVP
);
