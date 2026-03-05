from __future__ import annotations

from typing import Iterable, List

from analyzer.llm_analyzer import LLMAnalyzer
from collectors.reddit_collector import RedditCollector
from collectors.twitter_collector import TwitterCollector
from database.db import Database
from models.schemas import Discussion


class DiscussionService:
  """
  Orchestrates the pipeline:
    collectors -> LLM analyzer -> database
  """

  def __init__(
    self,
    db: Database,
    llm_analyzer: LLMAnalyzer,
    reddit_collector: RedditCollector | None = None,
    twitter_collector: TwitterCollector | None = None,
  ) -> None:
    self.db = db
    self.llm_analyzer = llm_analyzer
    self.reddit_collector = reddit_collector or RedditCollector()
    self.twitter_collector = twitter_collector or TwitterCollector()

  # ---------------------------------------------------------------------------
  # Keyword management
  # ---------------------------------------------------------------------------

  def add_keyword(self, keyword: str) -> int:
    """
    Add a keyword to the database.
    Returns the keyword id.
    """
    keyword = keyword.strip()
    if not keyword:
      return -1
    return self.db.insert_keyword(keyword)

  def get_all_keywords(self) -> List[str]:
    """
    Retrieve all stored keywords as a list of strings.
    """
    rows = self.db.get_keywords()
    return [kw for (_id, kw) in rows]

  # ---------------------------------------------------------------------------
  # Collection + analysis
  # ---------------------------------------------------------------------------

  def collect_from_sources(self, keywords: List[str], limit_per_source: int = 25) -> List[Discussion]:
    discussions: List[Discussion] = []

    # Always prefer keywords from the database if available
    db_keywords = self.get_all_keywords()
    active_keywords = db_keywords if db_keywords else keywords

    # Reddit
    if self.reddit_collector.is_enabled():
      discussions.extend(
        list(
          self.reddit_collector.collect_discussions(
            keywords=active_keywords, limit=limit_per_source
          )
        )
      )

    # Twitter
    discussions.extend(
      list(
        self.twitter_collector.collect_discussions(
          keywords=active_keywords, limit=limit_per_source
        )
      )
    )

    return discussions

  def analyze_and_store(self, discussions: Iterable[Discussion]) -> None:
    for discussion in discussions:
      relevance_score, is_relevant, suggested_reply, metadata = self.llm_analyzer.analyze(
        discussion
      )

      discussion.relevance_score = relevance_score
      discussion.is_relevant = is_relevant
      discussion.suggested_reply = suggested_reply
      discussion.analysis_metadata = metadata

      self.db.upsert_discussion(discussion)

