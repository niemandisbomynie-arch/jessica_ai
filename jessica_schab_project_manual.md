# Jessica Schab Transcript & Timeline Explorer — Project Manual

## 1. Project Overview & File Map

Everything lives inside `C:\Users\Henri\Desktop\@jessicamystic1` and runs with low CPU and RAM usage by streaming JSON Lines and searching via SQLite's built-in **FTS5** full-text engine instead of local neural embedding models.

| File | Role | Safe to Delete / Rebuild? |
| :--- | :--- | :--- |
| `count_transcripts.py` | Initial channel scan (`637` total videos: `608` with captions, `29` without). | Yes (diagnostic only). |
| `download_batch.py` | Resumable, rate-limited HTTP transcript fetcher using `yt-dlp`. | Keep for future downloads. |
| `video_list.json` | Cached map of all `637` channel video IDs and titles. | Yes (regenerated automatically). |
| `transcripts.jsonl` | Master archive of downloaded transcripts (`245` saved so far, `20.73 MB`). | **No — back this up.** |
| `missing_transcripts.txt` | Log of video IDs skipped because no captions were returned. | Yes (reset anytime to retry). |
| `split_layers.py` | Splits raw transcripts into timestamped speaker/content layers. | Keep (code). |
| `layered_chunks.jsonl` | Output of `split_layers.py` with YouTube `&t=<sec>s` deep links. | Yes (rebuilt from `transcripts.jsonl`). |
| `build_index.py` | Deduplicates chunks and builds the SQLite FTS5 search database. | Keep (code). |
| `jessica_index.db` | Searchable index (`4,635` unique chunks, `15.70 MB`). | Yes (rebuilt in ~2 seconds). |
| `app.py` | Streamlit UI with free-only allowlist routing across NVIDIA NIM, AMD, and OpenRouter. | **Keep private** (contains inline keys). |

---

## 2. Daily Usage Guide (Streamlit App)

### Starting and Stopping

- **Start the app** from Git Bash inside `~/Desktop/@jessicamystic1`:
  ```bash
  python -m streamlit run app.py
  ```
- **Open locally:** `http://localhost:8501` (or `http://192.168.8.10:8501` from another device on the same Wi-Fi network).
- **Stop the app:** Press `Ctrl + C` in the Git Bash window.

### Sidebar Controls

- **Primary provider:** Choose `NVIDIA NIM`, `AMD`, or `OpenRouter` as the first endpoint called.
- **Auto-fallback across free providers:** When enabled, if the primary provider errors or hits a rate limit, `app.py` automatically tries the remaining providers in order.
- **Free Model allowlist:** Every request passes through `assert_free_model(provider, model)` before any network call is sent. Only allowlisted models (and OpenRouter IDs equal to `openrouter/free` or ending in `:free`) are permitted.
- **Voice / layer filter:**
  - `jessica_poem`: Earlier written poems read aloud (e.g., *Soul Archeology*).
  - `jessica_live`: Present-day spoken commentary, reactions, and travel vlogs.
  - `ai_aeon`: Spoken/read AI companion responses (Aeon / Henry).
  - `guest_or_clip`: Third-party narration or clips (e.g., Magenta Pixie).
- **Order passages by:**
  - `Relevance (BM25)`: Ranks strongest keyword matches first.
  - `Chronological (P. 22 -> P. 150)`: Orders matched passages from earlier part numbers to later ones, then by timestamp within each video.
- **Retrieved passages:** Controls how many matching chunks (`3` to `15`) are passed to the model and displayed below the answer.

### Writing Good Progression Queries

- Keep both `jessica_poem` and `jessica_live` selected when comparing her earlier writings against her present-day reactions.
- Use concrete topic nouns (`guides`, `money`, `manifestation`, `pleiadian`, `divine`, `poetry`, `india`, `mexico`) because SQLite FTS5 matches stemmed keywords (`porter unicode61`) rather than vague paraphrases.
- Expand any card under **Matched Transcript Passages** and click **Jump to `<sec>`s on YouTube** to verify the exact moment in the source video.

---

## 3. Adding More Transcripts & Rebuilding the Index

Whenever you add new transcripts to `transcripts.jsonl` (either from later `download_batch.py` runs or from caption files exported directly by the channel owner):

1. **Fetch another batch** (optional, runs in batches of `20` with cooldown pauses and zero browser CPU load):
   ```bash
   python -u download_batch.py
   ```
2. **Re-split into the 4 voice/content layers:**
   ```bash
   python -u split_layers.py
   ```
3. **Rebuild the deduplicated SQLite FTS5 index:**
   ```bash
   python -u build_index.py
   ```
4. **Refresh the browser tab** at `http://localhost:8501` — `search_chunks()` opens `jessica_index.db` fresh on every query, so new chunks appear immediately without restarting Streamlit.

---

## 4. Privacy, Backups & Git Hygiene

- **Keep `app.py` out of public repositories:** Because your current `app.py` stores API key strings inline, do not push `app.py` to a public GitHub repo.
- **Recommended `.gitignore`** if you back up the folder with Git:
  ```text
  app.py
  cookies.txt
  .env
  jessica_index.db
  __pycache__/
  *.pyc
  ```
- **Most important file to back up:** Copy `transcripts.jsonl` (and `video_list.json`) to an external drive or private cloud folder — every other artifact (`layered_chunks.jsonl` and `jessica_index.db`) can be regenerated from it in seconds.

---

## 5. Quick Troubleshooting

| Symptom | Cause | Fix |
| :--- | :--- | :--- |
| `HTTP Error 429` or repeated `EMPTY` lines in `download_batch.py` | Temporary YouTube rate limit on anonymous caption fetches. | Pause scraping for later, use a different network, or ask the channel owner for YouTube Studio caption exports. |
| Provider call fails with a connection or 404 error | A provider base URL in `FREE_PROVIDERS` is missing its API path suffix (e.g., `/v1`, `/api/v1`, or `/radeon/api/v1`), or a free model ID was retired by the provider. | Keep **Auto-fallback** enabled or update that provider's `base_url` / model entry in `FREE_PROVIDERS`. |
| `No matching passages found` | Query words were filtered out or excluded by the active layer filter. | Enable additional layers in **Voice / layer** and include 2–4 specific content words. |
| `Missing jessica_index.db` | Streamlit was launched from outside `~/Desktop/@jessicamystic1` or before indexing. | `cd ~/Desktop/@jessicamystic1`, run `python -u build_index.py`, then start Streamlit. |
