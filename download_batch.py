import html
import json
import os
import random
import re
import time
import urllib.error
import yt_dlp

CHANNEL_URL = "https://youtube.com"
CACHE_FILE = "video_list.json"
OUTPUT_JSONL = "transcripts.jsonl"
MISSING_LOG = "missing_transcripts.txt"
BATCH_SIZE = 20
BATCH_COOLDOWN_SEC = 180

def load_progress():
    downloaded_ids = set()
    total_jsonl_bytes = 0
    total_txt_bytes = 0

    if os.path.exists(OUTPUT_JSONL):
        total_jsonl_bytes = os.path.getsize(OUTPUT_JSONL)
        with open(OUTPUT_JSONL, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                    downloaded_ids.add(rec["video_id"])
                    total_txt_bytes += len(rec.get("full_text", "").encode("utf-8"))
                except json.JSONDecodeError:
                    continue

    missing_ids = set()
    if os.path.exists(MISSING_LOG):
        with open(MISSING_LOG, "r", encoding="utf-8") as mf:
            for line in mf:
                parts = line.strip().split(" | ")
                if parts and parts[0]:
                    missing_ids.add(parts[0])

    return downloaded_ids, missing_ids, total_jsonl_bytes, total_txt_bytes

def load_or_fetch_videos():
    if os.path.exists(CACHE_FILE):
        with open(CACHE_FILE, "r", encoding="utf-8") as cf:
            return json.load(cf)

    print(f"Caching video list from {CHANNEL_URL}...", flush=True)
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
                items = entry["entries"] if "entries" in entry else [entry]
                for item in items:
                    if item and item.get("id") and item["id"] not in videos:
                        videos[item["id"]] = item.get("title", "Untitled")

    with open(CACHE_FILE, "w", encoding="utf-8") as cf:
        json.dump(videos, cf, ensure_ascii=False, indent=2)
    return videos

def pick_english_tracks(subs_dict):
    preferred = ["en", "en-orig", "en-CA", "en-US", "en-GB", "en-AU"]
    for key in preferred:
        if key in subs_dict and subs_dict[key]:
            return key, subs_dict[key]
    for key, tracks in subs_dict.items():
        if key.lower().startswith("en") and tracks:
            return key, tracks
    return None, None

def parse_json3_with_ydl(ydl, sub_url):
    with ydl.urlopen(sub_url) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    segments = []
    for event in data.get("events", []):
        segs = event.get("segs")
        if not segs:
            continue
        text = "".join(s.get("utf8", "") for s in segs).replace("\n", " ").strip()
        if text:
            segments.append({
                "start": round(event.get("tStartMs", 0) / 1000.0, 2),
                "duration": round(event.get("dDurationMs", 0) / 1000.0, 2),
                "text": text,
            })
    return segments

def vtt_ts_to_sec(ts):
    parts = ts.strip().split(":")
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    return int(parts[0]) * 60 + float(parts[1])

def parse_vtt_with_ydl(ydl, sub_url):
    with ydl.urlopen(sub_url) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
    segments = []
    blocks = re.split(r"\r?\n\r?\n", raw)
    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        time_idx = next((i for i, ln in enumerate(lines) if "-->" in ln), None)
        if time_idx is None:
            continue
        m = re.match(r"([\d:.]+)\s*-->\s*([\d:.]+)", lines[time_idx])
        if not m:
            continue
        start_sec = round(vtt_ts_to_sec(m.group(1)), 2)
        end_sec = round(vtt_ts_to_sec(m.group(2)), 2)
        text = " ".join(lines[time_idx + 1 :])
        text = html.unescape(re.sub(r"<[^>]+>", "", text)).strip()
        if text and (not segments or segments[-1]["text"] != text):
            segments.append({
                "start": start_sec,
                "duration": round(max(0.0, end_sec - start_sec), 2),
                "text": text,
            })
    return segments

def main():
    videos = load_or_fetch_videos()
    downloaded_ids, missing_ids, total_jsonl_bytes, total_txt_bytes = load_progress()

    sub_opts = {
        "skip_download": True,
        "ignore_no_formats_error": True,
        "quiet": True,
        "no_warnings": True,
        "extractor_args": {"youtube": {"player_client": ["android"]}},
    }
    if os.path.exists("cookies.txt"):
        sub_opts["cookiefile"] = "cookies.txt"

    batch_num = 0
    while True:
        remaining = [
            (vid, title)
            for vid, title in videos.items()
            if vid not in downloaded_ids and vid not in missing_ids
        ]
        if not remaining:
            print("\nAll videos processed!", flush=True)
            break

        batch_num += 1
        batch = remaining[:BATCH_SIZE]
        print(
            f"\n=== Batch {batch_num} | Saved: {len(downloaded_ids)} | "
            f"Missing: {len(missing_ids)} | Remaining: {len(remaining)} | "
            f"Checking {len(batch)} ===",
            flush=True,
        )

        saved_this_batch = 0
        pending_empty = []
        consecutive_errors = 0
        stop_run = False

        with open(OUTPUT_JSONL, "a", encoding="utf-8") as out_f, yt_dlp.YoutubeDL(sub_opts) as ydl:
            for idx, (vid, title) in enumerate(batch, 1):
                video_url = "https://www.youtube.com/watch?v=" + vid
                try:
                    info = ydl.extract_info(video_url, download=False)
                    subs = (info or {}).get("subtitles") or {}
                    auto_subs = (info or {}).get("automatic_captions") or {}

                    lang_key, chosen = pick_english_tracks(subs)
                    if not chosen:
                        lang_key, chosen = pick_english_tracks(auto_subs)

                    json3 = next((t for t in (chosen or []) if t.get("ext") == "json3"), None)
                    vtt = next((t for t in (chosen or []) if t.get("ext") == "vtt"), None)

                    if not json3 and not vtt:
                        pending_empty.append((vid, title, video_url))
                        avail = list(subs.keys()) + list(auto_subs.keys())
                        print(f"[{idx}/{len(batch)}] EMPTY ({len(pending_empty)} in row): {vid} | keys={avail[:5]}", flush=True)
                        if len(pending_empty) >= 10:
                            print("4 empty caption payloads in a row — likely soft throttle. Stopping without marking them missing.", flush=True)
                            stop_run = True
                            break
                    else:
                        # Flush any isolated genuinely captionless videos before this successful fetch
                        if pending_empty:
                            with open(MISSING_LOG, "a", encoding="utf-8") as mf:
                                for m_vid, m_title, m_url in pending_empty:
                                    mf.write(f"{m_vid} | {m_title} | {m_url}\n")
                                    missing_ids.add(m_vid)
                            pending_empty.clear()

                        if json3:
                            segments = parse_json3_with_ydl(ydl, json3["url"])
                        else:
                            segments = parse_vtt_with_ydl(ydl, vtt["url"])

                        full_text = " ".join(s["text"] for s in segments)
                        record = {
                            "video_id": vid,
                            "title": title,
                            "url": video_url,
                            "upload_date": (info or {}).get("upload_date"),
                            "lang": lang_key,
                            "full_text": full_text,
                            "segments": segments,
                        }
                        line_str = json.dumps(record, ensure_ascii=False) + "\n"
                        out_f.write(line_str)
                        out_f.flush()

                        downloaded_ids.add(vid)
                        total_jsonl_bytes += len(line_str.encode("utf-8"))
                        total_txt_bytes += len(full_text.encode("utf-8"))
                        saved_this_batch += 1
                        print(f"[{idx}/{len(batch)}] SAVED ({lang_key}): {vid} ({len(full_text):,} chars)", flush=True)

                    consecutive_errors = 0
                except urllib.error.HTTPError as e:
                    consecutive_errors += 1
                    print(f"[{idx}/{len(batch)}] HTTP {e.code} on {vid}: {e.reason}", flush=True)
                    if consecutive_errors >= 3:
                        print("3 consecutive HTTP errors — stopping safely.", flush=True)
                        stop_run = True
                        break
                except Exception as e:
                    consecutive_errors += 1
                    print(f"[{idx}/{len(batch)}] ERR on {vid}: {type(e).__name__} - {e}", flush=True)
                    if consecutive_errors >= 3:
                        print("3 consecutive errors — stopping safely.", flush=True)
                        stop_run = True
                        break

                if idx < len(batch):
                    time.sleep(random.uniform(7.0, 11.0))

        print(
            f"--- Batch {batch_num} Done | Saved this batch: {saved_this_batch} | "
            f"Total saved: {len(downloaded_ids)} | "
            f"Est. TXT: {total_txt_bytes / (1024 * 1024):.2f} MB | "
            f"JSONL: {total_jsonl_bytes / (1024 * 1024):.2f} MB ---",
            flush=True,
        )

        if stop_run:
            break

        if len(remaining) > BATCH_SIZE:
            print(f"Cooling down {BATCH_COOLDOWN_SEC}s before next batch...", flush=True)
            time.sleep(BATCH_COOLDOWN_SEC)

if __name__ == "__main__":
    main()
