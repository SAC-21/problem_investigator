from __future__ import annotations

import logging
import os
import time
from typing import Any, Dict, Tuple

from openai import OpenAI

from database.db import Database
from models.schemas import Discussion


logger = logging.getLogger(__name__)


class LLMAnalyzer:
  """
  Uses an OpenAI-compatible client to:
    - Analyze discussions / posts
    - Score relevance
    - Summarize the content
    - Generate a helpful, non-promotional reply suggestion
  """

  def __init__(self, model: str = "gpt-4.1-mini") -> None:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
      raise RuntimeError("OPENAI_API_KEY is not set.")
    self.client = OpenAI(api_key=api_key)
    self.model = model

  # ---------------------------------------------------------------------------
  # Legacy API (kept to avoid breaking existing Discussion-based pipeline)
  # ---------------------------------------------------------------------------

  def analyze(self, discussion: Discussion) -> Tuple[float, bool, str, Dict[str, Any]]:
    """
    Returns: (relevance_score, is_relevant, suggested_reply, extra_metadata)

    NOTE: This method is kept for backward compatibility and still returns
    a 0–1 relevance score and a boolean flag.
    """
    system_prompt = (
      "You are an assistant helping a founder monitor online discussions.\n"
      "Given a single discussion (Reddit post or tweet) and the target keywords, you will:\n"
      "1) Decide how relevant this discussion is on a 0-1 scale (0 = not relevant, 1 = highly relevant).\n"
      "2) Mark it as relevant or not.\n"
      "3) Generate a short reply that is:\n"
      "   - genuinely helpful\n"
      "   - specific to the discussion\n"
      "   - non-promotional (no sales language or links)\n"
      "Return your answer strictly as JSON with fields: relevance_score (float), "
      "is_relevant (bool), suggested_reply (string), reasoning (string)."
    )

    user_content = (
      "TARGET KEYWORDS:\n"
      f"{', '.join(discussion.keywords)}\n\n"
      "DISCUSSION PLATFORM: "
      f"{discussion.platform.value}\n"
      f"AUTHOR: {discussion.author}\n"
      f"TITLE: {discussion.title}\n"
      f"CONTENT:\n{discussion.content}\n"
      f"URL: {discussion.url}\n"
    )

    completion = self.client.chat.completions.create(
      model=self.model,
      messages=[
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_content},
      ],
      response_format={"type": "json_object"},
      temperature=0.4,
    )

    raw_content = completion.choices[0].message.content or "{}"
    import json

    try:
      data = json.loads(raw_content)
    except json.JSONDecodeError:
      data = {
        "relevance_score": 0.0,
        "is_relevant": False,
        "suggested_reply": "",
        "reasoning": "Failed to parse model JSON.",
      }

    relevance_score = float(data.get("relevance_score", 0.0))
    is_relevant = bool(data.get("is_relevant", False))
    suggested_reply = str(data.get("suggested_reply", "")).strip()

    return relevance_score, is_relevant, suggested_reply, data

  # ---------------------------------------------------------------------------
  # New API for posts table
  # ---------------------------------------------------------------------------

  def analyze_post_content(
    self,
    content: str,
    *,
    platform: str,
    url: str,
    keyword: str | None = None,
  ) -> Tuple[float, str, str, Dict[str, Any]]:
    """
    Analyze a post's text and return:
      - relevance_score: float (1–5)
      - summary: short natural-language summary
      - suggested_reply: non-promotional reply
      - raw_metadata: full JSON from the model
    """
    system_prompt = (
      "You are helping someone monitor online discussions on Reddit and Twitter.\n"
      "For the given post, you must:\n"
      "1) Assign a RELEVANCE SCORE from 1 to 5 (1 = not relevant, 5 = highly relevant).\n"
      "2) Write a short SUMMARY of the discussion (1–3 sentences).\n"
      "3) Write a SUGGESTED REPLY that:\n"
      "   - adds value to the conversation\n"
      "   - asks at least one genuine question\n"
      "   - does NOT promote any product or service\n"
      "   - sounds natural for the given platform (Reddit or Twitter/X)\n"
      "Return your answer strictly as JSON with fields:\n"
      "  relevance_score (integer 1–5),\n"
      '  summary (string),\n'
      '  suggested_reply (string),\n'
      '  reasoning (string).\n'
      "Do not include any extra keys."
    )

    platform_label = platform.lower()
    user_content = (
      f"PLATFORM: {platform_label}\n"
      f"KEYWORD CONTEXT: {keyword or '(none)'}\n"
      f"URL: {url}\n\n"
      f"POST CONTENT:\n{content}\n"
    )

    # Simple retry loop for transient API errors
    retries = 3
    backoff = 2.0
    for attempt in range(1, retries + 1):
      try:
        completion = self.client.chat.completions.create(
          model=self.model,
          messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
          ],
          response_format={"type": "json_object"},
          temperature=0.5,
        )
        break
      except Exception as exc:  # noqa: BLE001
        logger.warning(
          "LLM API error analyzing post (attempt %s/%s): %s", attempt, retries, exc
        )
        if attempt == retries:
          raise
        time.sleep(backoff)

    raw_content = completion.choices[0].message.content or "{}"
    import json

    try:
      data = json.loads(raw_content)
    except json.JSONDecodeError:
      data = {
        "relevance_score": 1,
        "summary": "",
        "suggested_reply": "",
        "reasoning": "Failed to parse model JSON.",
      }

    # Ensure score is within 1–5
    raw_score = data.get("relevance_score", 1)
    try:
      score = float(raw_score)
    except (TypeError, ValueError):
      score = 1.0
    score = max(1.0, min(5.0, score))

    summary = str(data.get("summary", "")).strip()
    suggested_reply = str(data.get("suggested_reply", "")).strip()

    return score, summary, suggested_reply, data

  def analyze_post_and_update(
    self,
    db: Database,
    post_id: int,
    *,
    content: str,
    platform: str,
    url: str,
    keyword: str | None = None,
  ) -> Tuple[float, str, str]:
    """
    High-level helper:
      - runs analysis on the given post content
      - updates the `posts` table with summary, suggested_reply, relevance_score
      - returns the three main values
    """
    score, summary, reply, _meta = self.analyze_post_content(
      content=content,
      platform=platform,
      url=url,
      keyword=keyword,
    )

    db.update_analysis_fields(
      post_id=post_id,
      summary=summary,
      suggested_reply=reply,
      relevance_score=score,
    )

    return score, summary, reply
