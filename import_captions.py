import html
import json
import os
import re
from pathlib import Path

CAPTIONS_DIR = Path("exported_captions")
VIDEO_LIST_FILE = Path("video_list.json")
OUTPUT_JSONL = Path("transcripts.jsonl")

TIMECODE_RE = re.compile(
    r"(?:(\d{1,2}):)?(\d{2}):(\d{2})[.,](\d{3})\s*-->\s*(?:(\d{1,2}):)?(\d{2}):(\d{2})[.,](\d{3})"
)
YT_ID_RE = re.compile(r"(?:^|[^A-Za-z0-9_-])([A-Za-z0-9_-]{11})(?:$|[^A-Za-z0-9_-])")
TAG_RE = re.compile(r"<[^>]+>")


def to_seconds(hours: str | None, mins: str, secs: str, millis: str) -> float:
    h = int(hours) if hours else 0
    return round(h * 3600 + int(mins) * 60 + int(secs) + int(millis) / 1000.0, 2)


def normalize_title(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def load_video_lookup() -> tuple[dict[str, str], dict[str, tuple[str, str]]]:
    if not VIDEO_LIST_FILE.exists():
        return {}, {}
    with VIDEO_LIST_FILE.open("r", encoding="utf-8") as f:
        by_id = json.load(f)
    by_norm_title = {normalize_title(title): (vid, title) for vid, title in by_id.items()}
    return by_id, by_norm_title


def load_existing_ids() -> set[str]:
    existing = set()
    if not OUTPUT_JSONL.exists():
        return existing
    with OUTPUT_JSONL.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                existing.add(json.loads(line)["video_id"])
            except (json.JSONDecodeError, KeyError):
                continue
    return existing


def parse_caption_file(path: Path) -> list[dict]:
    raw = path.read_text(encoding="utf-8-sig", errors="replace")
    blocks = re.split(r"\r?\n\r?\n", raw)
    segments = []

    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines or lines[0].startswith(("WEBVTT", "NOTE", "STYLE", "Kind:", "Language:")):
            continue

        tc_idx = next((i for i, ln in enumerate(lines) if TIMECODE_RE.search(ln)), None)
        if tc_idx is None:
            continue

        m = TIMECODE_RE.search(lines[tc_idx])
        start_sec = to_seconds(m.group(1), m.group(2), m.group(3), m.group(4))
        end_sec = to_seconds(m.group(5), m.group(6), m.group(7), m.group(8))

        cue_text = " ".join(lines[tc_idx + 1 :])
        cue_text = html.unescape(TAG_RE.sub("", cue_text))
        cue_text = re.sub(r"\s+", " ", cue_text).strip()

        if cue_text:
            if segments:
                prev_text = segments[-1]["text"]
                if cue_text == prev_text:
                    continue
                if cue_text.startswith(prev_text):
                    trimmed = cue_text[len(prev_text):].strip()
                    if not trimmed:
                        continue
                    cue_text = trimmed
            segments.append(
                {
                    "start": start_sec,
                    "duration": round(max(0.0, end_sec - start_sec), 2),
                    "text": cue_text,
                }
            )
    return segments


def resolve_video_meta(
    stem: str,
    by_id: dict[str, str],
    by_norm_title: dict[str, tuple[str, str]],
) -> tuple[str, str]:
    clean_stem = re.sub(r"[._-](?:en|en-[A-Za-z]{2,4})$", "", stem, flags=re.IGNORECASE)

    for match in YT_ID_RE.finditer(clean_stem):
        candidate = match.group(1)
        if candidate in by_id:
            return candidate, by_id[candidate]

    norm = normalize_title(clean_stem)
    if norm in by_norm_title:
        return by_norm_title[norm]

    fallback_id = "local_" + re.sub(r"[^a-z0-9]+", "_", norm)[:24].strip("_")
    return fallback_id, clean_stem.replace("_", " ").strip() or stem


def main() -> None:
    CAPTIONS_DIR.mkdir(exist_ok=True)
    files = sorted(
        p for p in CAPTIONS_DIR.iterdir() if p.is_file() and p.suffix.lower() in {".srt", ".vtt"}
    )
    if not files:
        print(f"No .srt or .vtt files found in {CAPTIONS_DIR}/.")
        return

    by_id, by_norm_title = load_video_lookup()
    existing_ids = load_existing_ids()
    imported = 0
    skipped = 0

    with OUTPUT_JSONL.open("a", encoding="utf-8") as out_f:
        for file_path in files:
            vid, title = resolve_video_meta(file_path.stem, by_id, by_norm_title)
            if vid in existing_ids:
                print(f"SKIP (already in transcripts.jsonl): {file_path.name} -> {vid}")
                skipped += 1
                continue

            segments = parse_caption_file(file_path)
            full_text = " ".join(s["text"] for s in segments)
            if not full_text:
                print(f"SKIP (empty captions): {file_path.name}")
                skipped += 1
                continue

            url = (
                f"https://www.youtube.com/watch?v={vid}"
                if not vid.startswith("local_")
                else ""
            )
            record = {
                "video_id": vid,
                "title": title,
                "url": url,
                "lang": "en",
                "full_text": full_text,
                "segments": segments,
            }
            out_f.write(json.dumps(record, ensure_ascii=False) + "\n")
            existing_ids.add(vid)
            imported += 1
            print(f"IMPORTED: {file_path.name} -> {vid} ({len(segments)} segments)")

    print(f"\nDone: {imported} imported, {skipped} skipped.")


if __name__ == "__main__":
    main()
