import json
import os
import random
import time
import yt_dlp
from playwright.sync_api import sync_playwright

CHANNEL_URL = "https://www.youtube.com" + "/@jessicamystic1"
OUTPUT_JSONL = "transcripts.jsonl"
MISSING_LOG = "missing_transcripts.txt"
PROFILE_DIR = "./pw_youtube_profile"

# 1. Load already downloaded IDs to resume seamlessly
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

# 2. Fetch all 637 video IDs and titles
print(f"Fetching video metadata from {CHANNEL_URL}...", flush=True)
flat_opts = {
    "extract_flat": True,
    "quiet": True,
    "no_warnings": True,
    "ignoreerrors": True,
}

videos = {}
with yt_dlp.YoutubeDL(flat_opts) as ydl:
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

remaining = [(vid, title) for vid, title in videos.items() if vid not in downloaded_ids]
print(f"Total videos: {len(videos)} | Remaining to check: {len(remaining)}\n", flush=True)

def parse_timedtext_json(raw_json_str):
    data = json.loads(raw_json_str)
    segments = []
    for event in data.get("events", []):
        segs = event.get("segs")
        if not segs:
            continue
        text = "".join(s.get("utf8", "") for s in segs).replace("\n", " ").strip()
        if text:
            start_sec = round(event.get("tStartMs", 0) / 1000.0, 2)
            dur_sec = round(event.get("dDurationMs", 0) / 1000.0, 2)
            segments.append({"start": start_sec, "duration": dur_sec, "text": text})
    return segments

total_jsonl_bytes = existing_jsonl_bytes
total_txt_bytes = existing_txt_bytes
saved_count = len(downloaded_ids)
missing_videos = []
consecutive_errors = 0

with sync_playwright() as p:
    # Uses system Chrome binary with an isolated profile directory (zero conflict with your open Chrome)
    context = p.chromium.launch_persistent_context(
        user_data_dir=PROFILE_DIR,
        channel="chrome",
        headless=True,
        args=["--mute-audio", "--disable-gpu"]
    )
    page = context.new_page()

    # Block video/audio streams and images so RAM & bandwidth stay tiny
    page.route(
        "**/*",
        lambda route: route.abort()
        if route.request.resource_type in ["media", "image", "font"]
        or "googlevideo.com" in route.request.url
        else route.continue_()
    )

    with open(OUTPUT_JSONL, "a", encoding="utf-8") as out_f:
        for idx, (vid, title) in enumerate(remaining, 1):
            video_url = "https://www.youtube.com/watch?v=" + vid
            captured_json = []

            def handle_response(response):
                if "api/timedtext" in response.url and response.status == 200:
                    try:
                        body = response.text()
                        if body and '"events"' in body:
                            captured_json.append(body)
                    except Exception:
                        pass

            page.on("response", handle_response)

            try:
                page.goto(video_url, wait_until="domcontentloaded", timeout=25000)
                page.wait_for_timeout(2000)

                if not captured_json:
                    cc_btn = page.locator("button.ytp-subtitles-button")
                    if cc_btn.count() > 0 and cc_btn.first.is_visible():
                        cc_btn.first.click()
                        page.wait_for_timeout(2000)

                if captured_json:
                    segments = parse_timedtext_json(captured_json[-1])
                    full_text = " ".join(s["text"] for s in segments)

                    if full_text:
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
                        consecutive_errors = 0
                    else:
                        missing_videos.append(f"{vid} | {title} | {video_url}")
                else:
                    missing_videos.append(f"{vid} | {title} | {video_url}")
                    consecutive_errors = 0

            except Exception as e:
                consecutive_errors += 1
                print(f"Warning on {vid}: {type(e).__name__} - {e}", flush=True)
                if consecutive_errors >= 5:
                    print("\nHit 5 consecutive page errors. Stopping safely so you can resume later!", flush=True)
                    break
            finally:
                page.remove_listener("response", handle_response)

            if idx % 15 == 0 or idx == len(remaining):
                print(
                    f"Checked: {idx}/{len(remaining)} | Total Saved: {saved_count} | "
                    f"Est. TXT: {total_txt_bytes / (1024*1024):.2f} MB | "
                    f"JSONL: {total_jsonl_bytes / (1024*1024):.2f} MB",
                    flush=True
                )

            time.sleep(random.uniform(1.5, 3.0))

    context.close()

if missing_videos:
    with open(MISSING_LOG, "a", encoding="utf-8") as mf:
        mf.write("\n".join(missing_videos) + "\n")

print("\n--- Final Download & Size Summary ---")
print(f"Total Transcripts Saved: {saved_count}")
print(f"Equivalent Raw .TXT Size: {total_txt_bytes:,} bytes ({total_txt_bytes / (1024*1024):.2f} MB)")
print(f"Actual .JSONL File Size:  {total_jsonl_bytes:,} bytes ({total_jsonl_bytes / (1024*1024):.2f} MB)")
