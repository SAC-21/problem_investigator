from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Iterable, List

try:  # snscrape is not fully compatible with Python 3.12; import may fail.
  import snscrape.modules.twitter as sntwitter
  SNSCRAPE_AVAILABLE = True
except Exception:  # noqa: BLE001
  sntwitter = None  # type: ignore[assignment]
  SNSCRAPE_AVAILABLE = False

from database.db import Database
from models.schemas import Discussion, Platform


logger = logging.getLogger(__name__)


class TwitterCollector:
  """
  Collects discussions from Twitter/X using snscrape (no API key required).
  """

  def __init__(self, days_back: int = 7) -> None:
    self.days_back = days_back

  def collect_discussions(self, keywords: List[str], limit: int = 50) -> Iterable[Discussion]:
    """
    Yield Discussion objects for tweets matching any of the keywords.
    """
    if not SNSCRAPE_AVAILABLE or not keywords:
      return []

    since_date = (datetime.now(timezone.utc) - timedelta(days=self.days_back)).date()
    query_parts = [f'"{kw}"' for kw in keywords]
    query = " OR ".join(query_parts) + f" since:{since_date.isoformat()}"

    scraper = sntwitter.TwitterSearchScraper(query)

    count = 0
    for tweet in scraper.get_items():
      yield Discussion(
        id=None,
        platform=Platform.TWITTER,
        external_id=str(tweet.id),
        url=f"https://twitter.com/{tweet.user.username}/status/{tweet.id}",
        author=tweet.user.username,
        title="",
        content=tweet.content or "",
        created_at=tweet.date if isinstance(tweet.date, datetime) else datetime.now(timezone.utc),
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
    Fetch keywords from the database, search Twitter/X for each, and store
    results in the `posts` table.

    - Platform field is always "twitter".
    - Up to `limit_per_keyword` most recent tweets per keyword.
    - Skips tweets whose URL is already present in the database.
    """
    if not SNSCRAPE_AVAILABLE:
      logger.info("snscrape is not available; skipping Twitter collection.")
      return

    # 1. Fetch keywords from DB
    keyword_rows = db.get_keywords()
    keywords = [kw for (_id, kw) in keyword_rows]
    if not keywords:
      logger.info("No keywords stored; skipping Twitter collection.")
      return

    for keyword in keywords:
      logger.info("Collecting tweets for keyword '%s'", keyword)
      retries = 3
      backoff = 2.0

      for attempt in range(1, retries + 1):
        try:
          since_date = (datetime.now(timezone.utc) - timedelta(days=self.days_back)).date()
          query = f'"{keyword}" since:{since_date.isoformat()}'
          scraper = sntwitter.TwitterSearchScraper(query)

          count = 0
          for tweet in scraper.get_items():
            url = f"https://twitter.com/{tweet.user.username}/status/{tweet.id}"
            content = tweet.content or ""
            created_at = (
              tweet.date if isinstance(tweet.date, datetime) else datetime.now(timezone.utc)
            ).isoformat()

            db.store_post(
              platform="twitter",
              title="",
              content=content,
              url=url,
              keyword=keyword,
              summary=None,
              suggested_reply=None,
              relevance_score=None,
              created_at=created_at,
            )

            count += 1
            if count >= limit_per_keyword:
              break

          logger.info("Stored %s tweets for keyword '%s'", count, keyword)
          break
        except Exception as exc:  # noqa: BLE001
          logger.warning(
            "Error collecting tweets for keyword '%s' (attempt %s/%s): %s",
            keyword,
            attempt,
            retries,
            exc,
          )
          if attempt == retries:
            logger.error("Giving up on keyword '%s' after %s attempts.", keyword, retries)
          else:
            import time

            time.sleep(backoff)


