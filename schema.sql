CREATE TABLE IF NOT EXISTS words (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    word             TEXT NOT NULL,                 -- lowercase, trimmed
    phonetic         TEXT,                          -- transcription, if available
    translation      TEXT,                          -- own translation (e.g. Russian), typed by hand
    level            TEXT,                          -- A1..C2, for the future
    status           TEXT NOT NULL DEFAULT 'new',   -- new / learning / known
    created_at       TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_reviewed_at TEXT,
    progress         INTEGER NOT NULL DEFAULT 0,    -- practice progress 0..5 (5 = known)
    next_review_at   TEXT                           -- UTC; when practice is due next, NULL = due now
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

-- Sentences for the translation exercise (generated once by Claude when learning starts).
CREATE TABLE IF NOT EXISTS sentences (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    word_id     INTEGER NOT NULL REFERENCES words(id) ON DELETE CASCADE,
    position    INTEGER NOT NULL,                  -- 1..5, easier -> harder sentence structure
    russian     TEXT NOT NULL,
    english     TEXT NOT NULL,                     -- the reference translation
    distractors TEXT,                              -- extra wrong words for tiles, comma-separated
    alternatives TEXT,                             -- other accepted word orders, one per line
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_sentences_word ON sentences(word_id);
