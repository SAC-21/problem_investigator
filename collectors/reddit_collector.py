from __future__ import annotations

import logging
import os
import time
from datetime import datetime, timezone
from typing import Iterable, List

import praw

from database.db import Database
from models.schemas import Discussion, Platform


logger = logging.getLogger(__name__)


class RedditCollector:
  """
  Collects discussions from Reddit using the PRAW API.

  It searches across subreddits using the provided keywords.
  """

  def __init__(self, subreddit: str = "all") -> None:
    self.subreddit = subreddit
    self._client = self._create_client()

  def _create_client(self) -> praw.Reddit | None:
    client_id = os.getenv("REDDIT_CLIENT_ID")
    client_secret = os.getenv("REDDIT_CLIENT_SECRET")
    user_agent = os.getenv("REDDIT_USER_AGENT", "ai-discussion-monitor/0.1")

    if not client_id or not client_secret:
      # In a real app you might want to raise; here we just disable Reddit collection gracefully.
      logger.warning("Reddit credentials missing; RedditCollector is disabled.")
      return None

    return praw.Reddit(
      client_id=client_id,
      client_secret=client_secret,
      user_agent=user_agent,
    )

  def is_enabled(self) -> bool:
    return self._client is not None

  def collect_discussions(self, keywords: List[str], limit: int = 50) -> Iterable[Discussion]:
    """
    Yield Discussion objects for submissions matching any of the keywords.
    """
    if not self._client:
      return []

    query = " OR ".join(keywords)
    subreddit = self._client.subreddit(self.subreddit)

    count = 0
    for submission in subreddit.search(query=query, sort="new", limit=limit):
      created_at = datetime.fromtimestamp(submission.created_utc, tz=timezone.utc)

      yield Discussion(
        id=None,
        platform=Platform.REDDIT,
        external_id=submission.id,
        url=f"https://www.reddit.com{submission.permalink}",
        author=str(submission.author) if submission.author else "unknown",
        title=submission.title or "",
        content=submission.selftext or "",
        created_at=created_at,
        keywords=keywords,
      )

      count += 1
      if count >= limit:
        break

  # ---------------------------------------------------------------------------
  # New API: collect using keywords from the database and store into `posts`
  # ---------------------------------------------------------------------------

  def collect_and_store(self, db: Database, limit_per_keyword: int = 20) -> None:
    """
    Fetch keywords from the database, search Reddit for each, and store
    results in the `posts` table.

    - Platform field is always "reddit".
    - Up to `limit_per_keyword` most recent posts per keyword.
    - Skips posts whose URL is already present in the database.
    """
    if not self._client:
      return

    # 1. Fetch all keywords from DB
    keyword_rows = db.get_keywords()
    keywords = [kw for (_id, kw) in keyword_rows]
    if not keywords:
      logger.info("No keywords stored; skipping Reddit collection.")
      return

    subreddit = self._client.subreddit(self.subreddit)

    for keyword in keywords:
      logger.info("Collecting Reddit posts for keyword '%s'", keyword)
      retries = 3
      backoff = 2.0

      for attempt in range(1, retries + 1):
        try:
          count = 0
          for submission in subreddit.search(query=keyword, sort="new", limit=limit_per_keyword):
            url = f"https://www.reddit.com{submission.permalink}"
            title = submission.title or ""
            content = submission.selftext or ""
            created_at_iso = datetime.fromtimestamp(
              submission.created_utc, tz=timezone.utc
            ).isoformat()

            db.store_post(
              platform="reddit",
              title=title,
              content=content,
              url=url,
              keyword=keyword,
              summary=None,
              suggested_reply=None,
              relevance_score=None,
              created_at=created_at_iso,
            )
            count += 1

          logger.info("Stored %s Reddit posts for keyword '%s'", count, keyword)
          break
        except Exception as exc:  # noqa: BLE001
          logger.warning(
            "Error collecting Reddit posts for keyword '%s' (attempt %s/%s): %s",
            keyword,
            attempt,
            retries,
            exc,
          )
          if attempt == retries:
            logger.error("Giving up on keyword '%s' after %s attempts.", keyword, retries)
          else:
            time.sleep(backoff)
