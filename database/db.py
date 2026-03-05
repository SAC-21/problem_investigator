from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path
from typing import Any, Iterable, List, Optional, Tuple

from models.schemas import Discussion


# New database file name as requested
DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "discussions.db"


class Database:
  """
  Thin wrapper around sqlite3.

  NOTE: This file now implements:
    - `keywords` table
    - `posts` table
  and still keeps the previous `discussions` table + helpers so existing
  code continues to work.
  """

  def __init__(self, db_path: Optional[str] = None) -> None:
    self.db_path = Path(db_path) if db_path else DEFAULT_DB_PATH
    self._ensure_db_dir()
    self._conn = sqlite3.connect(self.db_path)
    self._conn.row_factory = sqlite3.Row
    self._create_tables()

  def _ensure_db_dir(self) -> None:
    self.db_path.parent.mkdir(parents=True, exist_ok=True)

  def _create_tables(self) -> None:
    """
    Initialize all required tables if they don't exist.
    """
    cur = self._conn.cursor()

    # New schema: keywords
    cur.execute(
      """
      CREATE TABLE IF NOT EXISTS keywords (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        keyword TEXT NOT NULL UNIQUE
      );
      """
    )

    # New schema: posts
    cur.execute(
      """
      CREATE TABLE IF NOT EXISTS posts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        platform TEXT NOT NULL,
        title TEXT,
        content TEXT,
        url TEXT NOT NULL,
        url_hash TEXT UNIQUE,
        keyword TEXT,
        summary TEXT,
        suggested_reply TEXT,
        relevance_score REAL,
        created_at TEXT NOT NULL
      );
      """
    )

    # Legacy schema: discussions (kept for compatibility with existing code)
    cur.execute(
      """
      CREATE TABLE IF NOT EXISTS discussions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        platform TEXT NOT NULL,
        external_id TEXT NOT NULL,
        url TEXT NOT NULL,
        author TEXT,
        title TEXT,
        content TEXT,
        created_at TEXT NOT NULL,
        keywords TEXT,
        relevance_score REAL,
        is_relevant INTEGER,
        suggested_reply TEXT,
        analysis_metadata TEXT,
        UNIQUE(platform, external_id)
      );
      """
    )

    self._conn.commit()

  # ---------------------------------------------------------------------------
  # Keywords API
  # ---------------------------------------------------------------------------

  def insert_keyword(self, keyword: str) -> int:
    """
    Insert a keyword and return its id.
    If it already exists, returns the existing id.
    """
    cur = self._conn.cursor()
    cur.execute(
      """
      INSERT OR IGNORE INTO keywords (keyword)
      VALUES (?)
      """,
      (keyword,),
    )
    self._conn.commit()

    cur.execute("SELECT id FROM keywords WHERE keyword = ?", (keyword,))
    row = cur.fetchone()
    return int(row["id"]) if row else -1

  def get_keywords(self) -> List[Tuple[int, str]]:
    """
    Retrieve all keywords as (id, keyword) tuples.
    """
    cur = self._conn.cursor()
    cur.execute("SELECT id, keyword FROM keywords ORDER BY keyword ASC")
    rows = cur.fetchall()
    return [(int(row["id"]), str(row["keyword"])) for row in rows]

  # ---------------------------------------------------------------------------
  # Posts API
  # ---------------------------------------------------------------------------

  def store_post(
    self,
    platform: str,
    title: str,
    content: str,
    url: str,
    keyword: str,
    summary: Optional[str],
    suggested_reply: Optional[str],
    relevance_score: Optional[float],
    created_at: str,
  ) -> int:
    """
    Store a post and return its id.
    Deduplicates by URL hash to avoid inserting the same post twice.
    """
    cur = self._conn.cursor()
    url_hash = hashlib.sha256(url.encode("utf-8")).hexdigest()

    cur.execute(
      """
      INSERT OR IGNORE INTO posts (
        platform, title, content, url, url_hash, keyword,
        summary, suggested_reply, relevance_score, created_at
      )
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
      """,
      (
        platform,
        title,
        content,
        url,
        url_hash,
        keyword,
        summary,
        suggested_reply,
        relevance_score,
        created_at,
      ),
    )
    self._conn.commit()

    # Fetch id for this url_hash (whether newly inserted or existing)
    cur.execute("SELECT id FROM posts WHERE url_hash = ?", (url_hash,))
    row = cur.fetchone()
    return int(row["id"]) if row else -1

  def fetch_posts(
    self,
    platform: Optional[str] = None,
    keyword: Optional[str] = None,
  ) -> List[sqlite3.Row]:
    """
    Fetch posts, optionally filtered by platform and/or keyword.
    Returns a list of sqlite3.Row for flexibility.
    """
    query = "SELECT * FROM posts WHERE 1=1"
    params: List[Any] = []

    if platform:
      query += " AND platform = ?"
      params.append(platform)

    if keyword:
      query += " AND keyword = ?"
      params.append(keyword)

    query += " ORDER BY datetime(created_at) DESC"

    cur = self._conn.cursor()
    cur.execute(query, params)
    return list(cur.fetchall())

  def update_analysis_fields(
    self,
    post_id: int,
    summary: Optional[str],
    suggested_reply: Optional[str],
    relevance_score: Optional[float],
  ) -> None:
    """
    Update only the analysis-related fields for a given post.
    """
    cur = self._conn.cursor()
    cur.execute(
      """
      UPDATE posts
      SET summary = ?, suggested_reply = ?, relevance_score = ?
      WHERE id = ?
      """,
      (summary, suggested_reply, relevance_score, post_id),
    )
    self._conn.commit()

  # ---------------------------------------------------------------------------
  # Legacy discussions API (kept for existing code paths)
  # ---------------------------------------------------------------------------

  def upsert_discussion(self, discussion: Discussion) -> None:
    cur = self._conn.cursor()
    cur.execute(
      """
      INSERT INTO discussions (
        platform, external_id, url, author, title, content,
        created_at, keywords, relevance_score, is_relevant,
        suggested_reply, analysis_metadata
      )
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
      ON CONFLICT(platform, external_id) DO UPDATE SET
        url=excluded.url,
        author=excluded.author,
        title=excluded.title,
        content=excluded.content,
        created_at=excluded.created_at,
        keywords=excluded.keywords,
        relevance_score=excluded.relevance_score,
        is_relevant=excluded.is_relevant,
        suggested_reply=excluded.suggested_reply,
        analysis_metadata=excluded.analysis_metadata;
      """,
      discussion.to_db_tuple(),
    )
    self._conn.commit()

  def bulk_upsert(self, discussions: Iterable[Discussion]) -> None:
    for d in discussions:
      self.upsert_discussion(d)

  def fetch_all(
    self,
    platform: Optional[str] = None,
    keyword_filter: Optional[str] = None,
    only_relevant: bool = False,
  ) -> List[Discussion]:
    query = "SELECT * FROM discussions WHERE 1=1"
    params: List[Any] = []

    if platform:
      query += " AND platform = ?"
      params.append(platform)

    if keyword_filter:
      query += " AND keywords LIKE ?"
      params.append(f"%{keyword_filter}%")

    if only_relevant:
      query += " AND is_relevant = 1"

    query += " ORDER BY datetime(created_at) DESC"

    cur = self._conn.cursor()
    cur.execute(query, params)
    rows = cur.fetchall()
    return [Discussion.from_db_row(tuple(row)) for row in rows]

  def fetch_by_id(self, discussion_id: int) -> Optional[Discussion]:
    cur = self._conn.cursor()
    cur.execute("SELECT * FROM discussions WHERE id = ?", (discussion_id,))
    row = cur.fetchone()
    return Discussion.from_db_row(tuple(row)) if row else None

  def close(self) -> None:
    self._conn.close()

