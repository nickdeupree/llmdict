"""SQLite database module for LLMDict."""

import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "llmdict.db")


def get_connection() -> sqlite3.Connection:
    """Return a connection to the SQLite database."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db() -> None:
    """Create tables if they don't already exist."""
    conn = get_connection()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS words (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            word        TEXT    NOT NULL UNIQUE COLLATE NOCASE,
            definition  TEXT    NOT NULL,
            created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.commit()
    conn.close()


# ── CRUD helpers ────────────────────────────────────────────────────────────

def add_word(word: str, definition: str) -> int:
    """Insert a word and return its id. Raises sqlite3.IntegrityError on duplicate."""
    conn = get_connection()
    cur = conn.execute(
        "INSERT INTO words (word, definition) VALUES (?, ?)",
        (word.strip(), definition.strip()),
    )
    conn.commit()
    word_id = cur.lastrowid
    conn.close()
    return word_id


def update_word(word_id: int, word: str, definition: str) -> None:
    """Update an existing word entry."""
    conn = get_connection()
    conn.execute(
        "UPDATE words SET word = ?, definition = ? WHERE id = ?",
        (word.strip(), definition.strip(), word_id),
    )
    conn.commit()
    conn.close()


def delete_word(word_id: int) -> None:
    """Delete a word by id."""
    conn = get_connection()
    conn.execute("DELETE FROM words WHERE id = ?", (word_id,))
    conn.commit()
    conn.close()


def get_all_words() -> list[dict]:
    """Return all words ordered alphabetically."""
    conn = get_connection()
    rows = conn.execute(
        "SELECT id, word, definition, created_at FROM words ORDER BY word COLLATE NOCASE"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def search_words(query: str) -> list[dict]:
    """Search words by prefix match."""
    conn = get_connection()
    rows = conn.execute(
        "SELECT id, word, definition, created_at FROM words "
        "WHERE word LIKE ? ORDER BY word COLLATE NOCASE",
        (f"{query}%",),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def search_words_contains(query: str) -> list[dict]:
    """Search words where the word OR definition contains the query (substring)."""
    conn = get_connection()
    like = f"%{query}%"
    rows = conn.execute(
        "SELECT id, word, definition, created_at FROM words "
        "WHERE word LIKE ? OR definition LIKE ? ORDER BY word COLLATE NOCASE",
        (like, like),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]
