import hashlib
import json
import os
import re
import sqlite3

INPUT_JSONL = "layered_chunks.jsonl"
DB_PATH = "jessica_index.db"

PART_RE = re.compile(r"\bP\.\s*(\d+)\b", re.IGNORECASE)
MONTH_YEAR_RE = re.compile(
    r"\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(20\d{2})\b",
    re.IGNORECASE,
)

def extract_sort_metadata(title: str, upload_date: str | None) -> tuple[int, str]:
    part_match = PART_RE.search(title)
    part_num = int(part_match.group(1)) if part_match else -1

    if upload_date:
        era_label = str(upload_date)
    else:
        my_match = MONTH_YEAR_RE.search(title)
        if my_match:
            era_label = f"{my_match.group(1).title()} {my_match.group(2)}"
        elif part_num > 0:
            era_label = f"Soul Archeology P. {part_num}"
        else:
            era_label = "Undated"
    return part_num, era_label

def main() -> None:
    if not os.path.exists(INPUT_JSONL):
        raise FileNotFoundError(f"Missing {INPUT_JSONL}")

    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        """
        CREATE VIRTUAL TABLE chunks_fts USING fts5(
            video_id UNINDEXED,
            title,
            layer UNINDEXED,
            part_num UNINDEXED,
            era_label UNINDEXED,
            start_sec UNINDEXED,
            end_sec UNINDEXED,
            url UNINDEXED,
            text,
            tokenize='porter unicode61'
        )
        """
    )

    seen_hashes = set()
    kept = 0
    skipped_dupes = 0

    with open(INPUT_JSONL, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            layer = rec.get("layer", "jessica_live")
            text = (rec.get("text") or "").strip()
            if not text:
                continue

            cleaned = re.sub(r"\s+", " ", text.lower())
            norm_key = f"{rec['video_id']}::{layer}::{cleaned}"
            digest = hashlib.sha1(norm_key.encode("utf-8")).hexdigest()
            if digest in seen_hashes:
                skipped_dupes += 1
                continue
            seen_hashes.add(digest)

            title = rec.get("title", "Untitled")
            part_num, era_label = extract_sort_metadata(title, rec.get("upload_date"))

            cur.execute(
                """
                INSERT INTO chunks_fts (
                    video_id, title, layer, part_num, era_label, start_sec, end_sec, url, text
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rec["video_id"],
                    title,
                    layer,
                    part_num,
                    era_label,
                    float(rec.get("start", 0.0)),
                    float(rec.get("end", 0.0)),
                    rec.get("url", ""),
                    text,
                ),
            )
            kept += 1

    conn.commit()
    conn.close()
    size_mb = os.path.getsize(DB_PATH) / (1024 * 1024)
    print(f"Indexed {kept} unique chunks (skipped {skipped_dupes} duplicates) -> {DB_PATH} ({size_mb:.2f} MB)")

if __name__ == "__main__":
    main()
