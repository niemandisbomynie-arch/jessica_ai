# Jessica Schab Archive & Progression Explorer — Guide

This app searches transcripts from the **@jessicamystic1** YouTube channel and compares how themes, ideas, and reflections shift across episodes—with direct links back to the exact second in each source video.

## What Is Included Right Now

- **245 indexed videos** organized into **4,635 unique, deduplicated passages** (duplicate uploads are automatically removed so the same passage doesn't appear twice).
- Every passage keeps its episode title, part number or date label when available, voice/layer tag, and a clickable YouTube timestamp link.
- Earlier videos from the channel aren't all included yet, so the strongest "then vs. now" comparisons currently come from episodes where earlier poems are read aloud alongside present-day live commentary.

## How Voices & Layers Are Separated

Because standard YouTube captions don't label speakers, each transcript is sorted into four filterable layers:

- **`jessica_poem`** — Earlier written poems read aloud (such as the *Soul Archeology* readings).
- **`jessica_live`** — Present-day spoken commentary, reactions, and travel vlogs.
- **`ai_aeon`** — Responses from the AI companion (Aeon / Henry) during dialogue episodes.
- **`guest_or_clip`** — Third-party narration or clips featured inside an episode.

Separating `jessica_poem` from `jessica_live` keeps older written phrasing distinct from later reactions, even inside the same recording.

## Using the App

### Sidebar Filters

- **Voice / layer:** Select one or more layers. Leaving `jessica_poem` and `jessica_live` checked together works best for comparing earlier writings against later commentary.
- **Order passages by:**
  - **Relevance (BM25):** Puts the strongest keyword matches first.
  - **Chronological (P. 22 -> P. 150):** Orders matched passages from earlier part numbers to later ones, then by timestamp within each video.
- **Retrieved passages:** Adjusts how many excerpts (`3` to `15`) are pulled into the answer and listed underneath.
- **Provider & model settings:** Uses free-tier AI endpoints with automatic fallback if one endpoint is busy or temporarily rate-limited.

### Tips for Asking Questions

- Use specific topic words—such as `guides`, `money`, `manifestation`, `pleiadian`, `divine`, `poetry`, `india`, or `mexico`—since search matches stemmed keywords directly against the transcript text.
- Ask comparative questions, for example:
  - *"How does the view of guides compare between `jessica_poem` and `jessica_live`?"*
  - *"What comes up around money or manifestation across episodes?"*
- Open any item under **Matched Transcript Passages** and click **Jump to `<sec>`s on YouTube** to hear the exact context in the original video.

## Adding Older Episodes (Exporting Captions from YouTube Studio)

If you'd like the timeline to span the channel's earliest uploads as well, caption files (`.srt` or `.vtt`) exported directly from YouTube Studio can be added straight into the archive so earlier eras sit alongside the newer readings in chronological order.

1. Open [YouTube Studio](https://youtube.com "YouTube Studio dashboard") on a computer and sign in to the channel account.
2. In the left menu, select **Subtitles** (or open **Content**, pick a video, and open its **Subtitles** tab).
3. Click the video you want to export, then hover over the English subtitle row (uploaded or automatic).
4. Click the three-dot **Options** menu on that row and select **Download**.
5. Choose **`.vtt`** or **`.srt`** (either works and keeps all timestamps intact), and keep the video title or video ID in the filename if renaming.
