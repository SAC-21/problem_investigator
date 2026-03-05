from __future__ import annotations

import argparse
import logging
import sys
import time

from analyzer.llm_analyzer import LLMAnalyzer
from collectors.reddit_collector import RedditCollector
from collectors.twitter_collector import TwitterCollector
from database.db import Database


logger = logging.getLogger("ai-discussion-monitor")


def configure_logging() -> None:
  logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
  )


def parse_args() -> argparse.Namespace:
  parser = argparse.ArgumentParser(
    description="Collect and analyze online discussions on a schedule."
  )
  parser.add_argument(
    "--interval-seconds",
    type=int,
    default=0,
    help="If >0, run the collection/analysis loop repeatedly with this interval (in seconds).",
  )
  return parser.parse_args()


def run_once() -> None:
  db = Database()
  analyzer = LLMAnalyzer()

  # 1. Load keywords from database (for logging / sanity)
  keyword_rows = db.get_keywords()
  keywords = [kw for (_id, kw) in keyword_rows]
  logger.info("Loaded %s keywords from database.", len(keywords))

  # 2. Run Reddit collector
  reddit = RedditCollector()
  if reddit.is_enabled():
    try:
      logger.info("Running Reddit collector...")
      reddit.collect_and_store(db=db, limit_per_keyword=20)
      logger.info("Reddit collection complete.")
    except Exception as exc:  # noqa: BLE001
      logger.error("Reddit collector failed: %s", exc)
  else:
    logger.info("Reddit collector disabled (missing credentials).")

  # 3. Run Twitter collector
  twitter = TwitterCollector()
  try:
    logger.info("Running Twitter collector...")
    twitter.collect_and_store(db=db, limit_per_keyword=20)
    logger.info("Twitter collection complete.")
  except Exception as exc:  # noqa: BLE001
    logger.error("Twitter collector failed: %s", exc)

  # 4. Run LLM analysis for posts without analysis
  logger.info("Running LLM analysis for unanalyzed posts...")
  rows = db.fetch_posts(platform=None, keyword=None)
  unanalyzed = [row for row in rows if row["relevance_score"] is None]

  logger.info("Found %s posts without analysis.", len(unanalyzed))

  for row in unanalyzed:
    post_id = int(row["id"])
    content = str(row["content"] or "")
    platform = str(row["platform"])
    url = str(row["url"])
    keyword = str(row["keyword"]) if row["keyword"] is not None else None

    if len(content.strip()) < 100:
      logger.info(
        "Skipping post %s (%s) due to short content (<100 chars).", post_id, platform
      )
      continue

    try:
      analyzer.analyze_post_and_update(
        db=db,
        post_id=post_id,
        content=content,
        platform=platform,
        url=url,
        keyword=keyword,
      )
      logger.info("Analyzed post %s (%s).", post_id, platform)
    except Exception as exc:  # noqa: BLE001
      logger.error("Analysis failed for post %s: %s", post_id, exc)

  logger.info("Run complete.")


def main() -> None:
  configure_logging()
  args = parse_args()

  if args.interval_seconds <= 0:
    run_once()
  else:
    logger.info(
      "Starting scheduled execution every %s seconds. Press Ctrl+C to stop.",
      args.interval_seconds,
    )
    try:
      while True:
        run_once()
        logger.info("Sleeping for %s seconds before next run.", args.interval_seconds)
        time.sleep(args.interval_seconds)
    except KeyboardInterrupt:
      logger.info("Stopping scheduled execution.")


if __name__ == "__main__":
  main()

