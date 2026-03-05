# ai-discussion-monitor

Discover online discussions about your topics on Reddit and Twitter/X, score their relevance powered by an LLM.

---

## 1. What the project does

`ai-discussion-monitor`:

- **Collects discussions** from:
  - Reddit (via `praw`)
  - Twitter/X (via `snscrape`)
- **Uses user-provided keywords**, stored in database (`discussions.db`)
- **Analyzes each post** with an OpenAI‑compatible model to:
  - Assign a **relevance score** (1–5)
  - Generate a short **summary**
  - Generate a **suggested reply** that adds value, asks a question, and does not promote a product
- **Displays everything in a Streamlit dashboard**, where you can:
  - Add and view keywords
  - Filter discussions by platform, relevance, and keyword
  - Inspect summaries and copy suggested replies

Target Python version: **Python 3.11**

---

## 2. How to install dependencies

1. **Create and activate a virtual environment (recommended):**

```bash
cd ai-discussion-monitor
python3.11 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
```

2. **Install Python dependencies:**

```bash
pip install -r requirements.txt
```

3. **Set environment variables** (via shell or a `.env` file):

Required:

- `OPENAI_API_KEY` – for LLM analysis and reply generation

Recommended for Reddit:

- `REDDIT_CLIENT_ID`
- `REDDIT_CLIENT_SECRET`
- `REDDIT_USER_AGENT` (e.g. `ai-discussion-monitor/0.1 by yourname`)

If Reddit credentials are missing, the Reddit collector will simply be skipped.

---

## 3. How to run the collectors

Collectors are orchestrated by `main.py`. It:

- Loads keywords from the database
- Runs the Reddit collector
- Runs the Twitter collector
- Runs LLM analysis for posts that do not yet have analysis

Run:

```bash
python main.py
```

What this does:

1. For each stored keyword, fetches up to 20 recent Reddit posts and 20 recent tweets  
2. Stores them in the `posts` table of `discussions.db`  
3. For any post without `summary` / `suggested_reply` / `relevance_score`, calls the LLM and updates those fields  

Errors in one collector (e.g. Reddit) will not crash the rest of the pipeline.

---

## 4. How to run the dashboard

Start the Streamlit app:

```bash
streamlit run dashboard/app.py
```

Then open the URL shown in the terminal (usually `http://localhost:8501`).

From the dashboard you can:

- Add and view **keywords**
- See all collected **discussions** (from both Reddit and Twitter/X)
- Filter by:
  - Platform (`all`, `reddit`, `twitter`)
  - Minimum relevance score (1–5)
  - Keyword text (stored keyword field)
- Inspect each discussion’s:
  - Platform
  - Title
  - Content
  - URL
  - Summary
  - Relevance score
  - Suggested reply (with a **Copy Reply** button to quickly copy text)

---

## 5. How to add keywords

Keywords are stored in the `keywords` table in `discussions.db` and used by both collectors.

The easiest way to add them is via the **dashboard**:

1. Run:

   ```bash
   streamlit run dashboard/app.py
   ```

2. In the sidebar:
   - Type your keyword into the **“Add keyword”** field (e.g. `AI agents`, `self-hosted AI`, `automation`)
   - Click **“Save keyword”**

3. The saved keywords will appear under **“Stored keywords”** and will be used the next time you run:

   ```bash
   python main.py
   ```

You can also insert keywords programmatically using the `Database.insert_keyword` method if needed.

---

## 6. Example workflow

1. **Install and configure**

   ```bash
   cd ai-discussion-monitor
   python3.11 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   export OPENAI_API_KEY="sk-..."                # and Reddit vars if you have them
   ```

2. **Add initial keywords via the dashboard**

   ```bash
   streamlit run dashboard/app.py
   ```

   - In the sidebar, add keywords like:
     - `AI agents`
     - `self-hosted AI`
     - `automation`
   - Confirm they appear in **Stored keywords**.

3. **Collect and analyze discussions**

   In a terminal (with your virtualenv active):

   ```bash
   python main.py
   ```

   This will:

   - Fetch recent Reddit posts and tweets matching your stored keywords
   - Store them in the `posts` table (`discussions.db`)
   - Run LLM analysis to populate `summary`, `suggested_reply`, and `relevance_score`

4. **Review and use suggested replies**

   Go back to the Streamlit dashboard (or start it if not running):

   ```bash
   streamlit run dashboard/app.py
   ```

   - Use filters to narrow by platform and relevance score
   - Open any discussion in the **Discussion details** section
   - Read the summary and suggested reply
   - Click **Copy Reply** to quickly copy the reply and paste it into Reddit or Twitter/X

Repeat steps **2–4** as often as you like to refine your keywords and keep your monitoring up to date.

