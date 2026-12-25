import time
import yt_dlp
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import TranscriptsDisabled, NoTranscriptFound

CHANNEL_URL = "https://www.youtube.com" + "/@jessicamystic1"

print(f"Fetching video IDs from {CHANNEL_URL} via yt-dlp...", flush=True)

ydl_opts = {
    "extract_flat": True,
    "quiet": True,
    "no_warnings": True,
    "ignoreerrors": True,
}

video_ids = []
with yt_dlp.YoutubeDL(ydl_opts) as ydl:
    info = ydl.extract_info(CHANNEL_URL, download=False)
    if info:
        for entry in info.get("entries") or []:
            if not entry:
                continue
            # Handle channel tabs (Videos, Shorts, Live)
            if "entries" in entry:
                tab_title = entry.get("title", "Tab")
                tab_ids = [sub["id"] for sub in entry["entries"] if sub and sub.get("id")]
                print(f"  {tab_title}: found {len(tab_ids)} items", flush=True)
                video_ids.extend(tab_ids)
            elif entry.get("id"):
                video_ids.append(entry["id"])

video_ids = list(dict.fromkeys(video_ids))
print(f"\nFound {len(video_ids)} unique videos total. Checking transcripts...\n", flush=True)

has_transcript = 0
no_transcript = 0
errors = 0

ytt_api = YouTubeTranscriptApi()

for idx, vid in enumerate(video_ids, 1):
    try:
        ytt_api.list(vid)
        has_transcript += 1
    except (TranscriptsDisabled, NoTranscriptFound):
        no_transcript += 1
    except Exception as e:
        errors += 1
        if errors <= 3:
            print(f"Sample error on {vid}: {type(e).__name__} - {e}", flush=True)

    if idx % 25 == 0 or idx == len(video_ids):
        print(
            f"Progress: {idx}/{len(video_ids)} | Yes: {has_transcript} | No: {no_transcript} | Errors: {errors}",
            flush=True
        )

    time.sleep(0.5)

print("\n--- Final Summary ---")
print(f"Total Videos Checked: {len(video_ids)}")
print(f"Videos WITH Transcripts: {has_transcript}")
print(f"Videos WITHOUT Transcripts: {no_transcript}")
print(f"Errors / Rate-limited: {errors}")
