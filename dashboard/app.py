from __future__ import annotations

from pathlib import Path
from typing import Optional

import streamlit as st

from database.db import Database, DEFAULT_DB_PATH


def get_db(db_path: Optional[str] = None) -> Database:
  return Database(db_path or str(DEFAULT_DB_PATH))


def main() -> None:
  st.set_page_config(
    page_title="AI Discussion Monitor",
    layout="wide",
  )

  st.title("🧠 AI Discussion Monitor – Dashboard")

  db = get_db()

  # ---------------------------------------------------------------------------
  # Sidebar: keyword management + filters
  # ---------------------------------------------------------------------------
  with st.sidebar:
    st.header("Keywords")
    new_keyword = st.text_input("Add keyword", value="", placeholder="e.g. AI agents")
    if st.button("Save keyword"):
      kw = new_keyword.strip()
      if kw:
        db.insert_keyword(kw)
        st.success(f"Keyword '{kw}' saved.")
      else:
        st.warning("Keyword cannot be empty.")

    st.markdown("### Stored keywords")
    keyword_rows = db.get_keywords()
    if keyword_rows:
      st.write(", ".join(kw for (_id, kw) in keyword_rows))
    else:
      st.caption("No keywords saved yet.")

    st.markdown("---")
    st.header("Filters")

    platform_filter = st.selectbox(
      "Platform", options=["all", "reddit", "twitter"], index=0
    )

    min_relevance = st.slider(
      "Minimum relevance score", min_value=1, max_value=5, value=1, step=1
    )

    search_keyword = st.text_input(
      "Search by keyword", value="", placeholder="Filter by stored keyword text"
    )

    st.markdown("---")
    db_path = Path(db.db_path)
    st.caption(f"DB path: `{db_path}`")

  # ---------------------------------------------------------------------------
  # Load posts with filters
  # ---------------------------------------------------------------------------
  platform = None if platform_filter == "all" else platform_filter

  # Fetch raw posts from DB (platform filter pushed down, rest filtered in Python)
  rows = db.fetch_posts(platform=platform, keyword=None)

  # Apply relevance filter and keyword search in-memory
  filtered = []
  search_lower = search_keyword.lower().strip()
  for row in rows:
    score = row["relevance_score"] if row["relevance_score"] is not None else 0
    if score < min_relevance:
      continue

    if search_lower:
      kw_value = (row["keyword"] or "").lower()
      if search_lower not in kw_value:
        continue

    filtered.append(row)

  st.subheader(f"Collected discussions ({len(filtered)})")

  if not filtered:
    st.info(
      "No discussions to display. Run `python main.py` to collect & analyze posts, "
      "and make sure you have keywords configured."
    )
    return

  # ---------------------------------------------------------------------------
  # Overview table
  # ---------------------------------------------------------------------------
  table_rows = []
  for row in filtered:
    content = row["content"] or ""
    preview = content if len(content) <= 120 else content[:117] + "..."
    table_rows.append(
      {
        "ID": row["id"],
        "Platform": row["platform"],
        "Keyword": row["keyword"],
        "Title": row["title"],
        "Content Preview": preview,
        "Summary": row["summary"],
        "Relevance Score": row["relevance_score"],
        "URL": row["url"],
      }
    )

  st.dataframe(table_rows, use_container_width=True)

  # ---------------------------------------------------------------------------
  # Detailed cards with "Copy Reply" button
  # ---------------------------------------------------------------------------
  st.markdown("---")
  st.subheader("Discussion details")

  for row in filtered:
    post_id = row["id"]
    with st.expander(f"[{row['platform']}] {row['title'] or (row['content'][:60] + '...')}"):
      st.markdown(f"**Platform:** {row['platform']}")
      st.markdown(f"**Keyword:** `{row['keyword']}`")
      st.markdown(f"**URL:** [{row['url']}]({row['url']})")
      st.markdown(f"**Relevance Score:** {row['relevance_score'] or 'N/A'}")

      st.markdown("**Title:**")
      st.write(row["title"] or "_No title_")

      st.markdown("**Content:**")
      st.write(row["content"] or "_No text content_")

      st.markdown("**Summary:**")
      st.write(row["summary"] or "_No summary yet_")

      st.markdown("**Suggested Reply:**")
      reply_text = row["suggested_reply"] or ""
      st.write(reply_text or "_No suggested reply yet_")

      if reply_text:
        if st.button("Copy Reply", key=f"copy_reply_{post_id}"):
          # Streamlit cannot copy to clipboard directly; we at least surface the reply clearly.
          st.code(reply_text)
          st.success("Reply ready to copy – select text and copy it.")


if __name__ == "__main__":
  main()

