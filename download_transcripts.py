import json
import os
import time
import yt_dlp
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import TranscriptsDisabled, NoTranscriptFound

CHANNEL_URL = "https://www.youtube.com" + "/@jessicamystic1"
OUTPUT_JSONL = "transcripts.jsonl"
MISSING_LOG = "missing_transcripts.txt"

# 1. Load already downloaded IDs so the script is safely resumable
downloaded_ids = set()
existing_jsonl_bytes = 0
existing_txt_bytes = 0

if os.path.exists(OUTPUT_JSONL):
    existing_jsonl_bytes = os.path.getsize(OUTPUT_JSONL)
    with open(OUTPUT_JSONL, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rec = json.loads(line)
                downloaded_ids.add(rec["video_id"])
                existing_txt_bytes += len(rec["full_text"].encode("utf-8"))
    print(f"Resuming: {len(downloaded_ids)} transcripts already saved ({existing_jsonl_bytes / (1024*1024):.2f} MB).", flush=True)

# 2. Fetch video metadata (ID + Title) via yt-dlp
print(f"Fetching video metadata from {CHANNEL_URL}...", flush=True)
ydl_opts = {
    "extract_flat": True,
    "quiet": True,
    "no_warnings": True,
    "ignoreerrors": True,
}

videos = {}
with yt_dlp.YoutubeDL(ydl_opts) as ydl:
    info = ydl.extract_info(CHANNEL_URL, download=False)
    if info:
        for entry in info.get("entries") or []:
            if not entry:
                continue
            entries_list = entry["entries"] if "entries" in entry else [entry]
            for item in entries_list:
                if item and item.get("id"):
                    vid = item["id"]
                    if vid not in videos:
                        videos[vid] = item.get("title", "Untitled")

print(f"Found {len(videos)} unique videos. Downloading transcripts...\n", flush=True)

ytt_api = YouTubeTranscriptApi()
total_jsonl_bytes = existing_jsonl_bytes
total_txt_bytes = existing_txt_bytes
saved_count = len(downloaded_ids)
missing_videos = []
errors = 0

with open(OUTPUT_JSONL, "a", encoding="utf-8") as out_f:
    for idx, (vid, title) in enumerate(videos.items(), 1):
        if vid in downloaded_ids:
            continue

        video_url = f"https://youtube.com{vid}"

        try:
            # Prefer English (manual or auto-generated)
            fetched = ytt_api.fetch(vid, languages=["en", "en-US", "en-GB"])
            segments = [
                {
                    "start": round(snippet.start, 2),
                    "duration": round(snippet.duration, 2),
                    "text": snippet.text.replace("\n", " ").strip()
                }
                for snippet in fetched
            ]
            full_text = " ".join(s["text"] for s in segments if s["text"])

            record = {
                "video_id": vid,
                "title": title,
                "url": video_url,
                "full_text": full_text,
                "segments": segments
            }

            line_str = json.dumps(record, ensure_ascii=False) + "\n"
            out_f.write(line_str)
            out_f.flush()

            total_jsonl_bytes += len(line_str.encode("utf-8"))
            total_txt_bytes += len(full_text.encode("utf-8"))
            saved_count += 1

        except (TranscriptsDisabled, NoTranscriptFound):
            missing_videos.append(f"{vid} | {title} | {video_url}")
        except Exception as e:
            errors += 1
            if errors <= 5:
                print(f"Error on {vid} ({title}): {type(e).__name__} - {e}", flush=True)

        if idx % 25 == 0 or idx == len(videos):
            print(
                f"Progress: {idx}/{len(videos)} | Saved: {saved_count} | "
                f"Est. TXT Size: {total_txt_bytes / (1024*1024):.2f} MB | "
                f"JSONL Size: {total_jsonl_bytes / (1024*1024):.2f} MB | Errors: {errors}",
                flush=True
            )

        time.sleep(0.5)

if missing_videos:
    with open(MISSING_LOG, "w", encoding="utf-8") as mf:
        mf.write("\n".join(missing_videos) + "\n")

print("\n--- Download & Size Summary ---")
print(f"Total Transcripts Saved: {saved_count}")
print(f"Videos Without Transcripts: {len(missing_videos)} (logged to {MISSING_LOG})")
print(f"Equivalent Raw .TXT Size: {total_txt_bytes:,} bytes ({total_txt_bytes / (1024*1024):.2f} MB)")
print(f"Actual .JSONL File Size:  {total_jsonl_bytes:,} bytes ({total_jsonl_bytes / (1024*1024):.2f} MB)")
print(f"Errors: {errors}")
