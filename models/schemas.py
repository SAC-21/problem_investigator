from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple


class Platform(str, Enum):
  REDDIT = "reddit"
  TWITTER = "twitter"


@dataclass
class Discussion:
  """
  Normalized representation of a single online discussion item
  (Reddit post, tweet, etc.).
  """

  id: Optional[int]
  platform: Platform
  external_id: str
  url: str
  author: str
  title: str
  content: str
  created_at: datetime
  keywords: List[str] = field(default_factory=list)

  # LLM analysis fields
  relevance_score: Optional[float] = None
  is_relevant: Optional[bool] = None
  suggested_reply: Optional[str] = None
  analysis_metadata: Optional[Dict[str, Any]] = None

  def to_db_tuple(self) -> Tuple[Any, ...]:
    """Return a tuple in the order expected by the DB layer."""
    import json

    return (
      self.platform.value,
      self.external_id,
      self.url,
      self.author,
      self.title,
      self.content,
      self.created_at.isoformat(),
      ",".join(self.keywords),
      self.relevance_score,
      int(self.is_relevant) if self.is_relevant is not None else None,
      self.suggested_reply,
      json.dumps(self.analysis_metadata or {}),
    )

  @classmethod
  def from_db_row(cls, row: Tuple[Any, ...]) -> "Discussion":
    """
    Map a SQLite row to a Discussion.
    Expected row order must match SELECT in db.py.
    """
    import json

    (
      id_,
      platform,
      external_id,
      url,
      author,
      title,
      content,
      created_at,
      keywords,
      relevance_score,
      is_relevant,
      suggested_reply,
      analysis_metadata,
    ) = row

    return cls(
      id=id_,
      platform=Platform(platform),
      external_id=external_id,
      url=url,
      author=author or "",
      title=title or "",
      content=content or "",
      created_at=datetime.fromisoformat(created_at),
      keywords=[k for k in (keywords or "").split(",") if k],
      relevance_score=float(relevance_score) if relevance_score is not None else None,
      is_relevant=bool(is_relevant) if is_relevant is not None else None,
      suggested_reply=suggested_reply,
      analysis_metadata=json.loads(analysis_metadata) if analysis_metadata else {},
    )

