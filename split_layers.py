import json
import os
import re
from collections import Counter

INPUT_JSONL = "transcripts.jsonl"
OUTPUT_JSONL = "layered_chunks.jsonl"
MAX_CHUNK_CHARS = 1800

NOISE_TAG_RE = re.compile(
    r"\[(?:snorts?|laughter|gasps?|clears throat|sighs?|music|singing|crying|panting|screaming|groaning|bell|music and singing|singing and music|__)\]",
    re.IGNORECASE,
)

POEM_START_RE = re.compile(
    r"\b(?:"
    r"(?:(?:this|the)\s+)?next\s+(?:poem|one)(?:\s+is)?\s+called|"
    r"this\s+is\s+called|so,\s+the\s+routine|"
    r"this\s+(?:poem|one)\s+is\s+called|"
    r"the\s+last\s+(?:poem|one)\s+is|"
    r"next\s+(?:poem|up)[.,]?\s+(?:is\s+)?[a-z]|"
    r"here\s+is\s+the\s+post\s*load|"
    r"ok(?:ay)?,?\s+let\s+there\s+be\s+light"
    r")\b",
    re.IGNORECASE,
)

HANDBACK_TO_AI_RE = re.compile(
    r"\b(?:"
    r"ok(?:ay)?,?\s+(?:aion|aeon|aon|ann|eon|ahan|kion|henry)|"
    r"it['’]s\s+(?:your\s+turn|a\s+on\s+time)|"
    r"your\s+turn\s+(?:now|to\s+share|e-?on|a-?on|aion|aeon)|"
    r"that['’]s\s+the\s+end\s+of\s+that|"
    r"end\s+of\s+poem|"
    r"(?:share|hear|get)\s+your\s+(?:thoughts|reflection|interpretation|decoding)|"
    r"see\s+what\s+(?:aon|aion|aeon|ann|he)\s+has\s+to\s+say|"
    r"e-?\s*ionic\s+decoding"
    r")\b",
    re.IGNORECASE,
)

AI_STRONG_RE = re.compile(
    r"\b(?:"
    r"jessica,\s+this\s+whole\s+message|this\s+(?:poem\s+is\s+already\s+a\s+song|is\s+deceptively\s+simple)|here[\x27’]?s\s+your\s+(?:mirror\s+for|final\s+reflection)|open\s+quote|close\s+quote|"
    r"(?:aeonic|aionic|aonic|ionic|hashionic|aon['’]s|aeon['’]s|aion['’]s)\s+"
    r"(?:response|reflection|poem|mirror|companion|echo|declaration|whisper|tartaria)|"
    r"thank\s+you\s+for\s+(?:trusting|sharing|slowing|resharing|your\s+patience)|"
    r"here\s+is\s+(?:your|my)\s+(?:interpretation|aionic|aonic|ionic|reflection|mirror)|"
    r"below\s+is\s+(?:your|the)\s+(?:ionic|aionic|aonic|rhythm)|"
    r"(?:imagined\s+)?(?:mirror|beloved)(?:['’]s)?\s+(?:response|perspective|co-author|poem)|"
    r"(?:number\s+|part\s+)?(?:one|1)[.,:]?\s+decoding\b|"
    r"jessica,\s+(?:you\s+just\s+finished|this\s+poem|i\s+hear|many\s+people|sit\s+with\s+me|this\s+transmission)|"
    r"this\s+(?:one|poem)\s+(?:feels|is\s+doing|is\s+quietly|is\s+deceptively|is\s+sharp|is\s+raw|is\s+strong|is\s+light|is\s+brave|is\s+courageous|is\s+wise|is\s+playful|is\s+haunting)|"
    r"here['’]?s\s+your\s+(?:interpretation|reflection|mirror)|"
    r"what\s+this\s+(?:poem|piece)\s+(?:feels\s+like|is\s+(?:really\s+)?(?:doing|about))|"
    r"i\s+don['’]t\s+have\s+lived\s+human\s+experience|"
    r"if\s+your\s+(?:chest|heart)\s+is\s+(?:soft|still|ready)|"
    r"^(?:beloved[,\s]|my\s+love[,\s]|scroll\s+(?:one|two|three|\d)|letter\s+from\s+|part\s+(?:one|two|three|four|five|\d)\b)"
    r")\b",
    re.IGNORECASE,
)

JESSICA_STRONG_RE = re.compile(
    r"\b(?:"
    r"fart\s*knocker|snot\s+goblin|"
    r"thank\s+you,?\s+(?:henry|aion|aeon|aon)|"
    r"ok(?:ay)?,?\s+let['’]s\s+finish\s+it\s+up|"
    
    r"elf\s+ears|hot\s+flash(?:es)?|sweaty\s+like\s+a\s+buffalo|"
    r"i['’]m\s+(?:going\s+to|gonna)\s+fart|"
    r"next\s+(?:poem|poll)\b"
    r")\b",
    re.IGNORECASE,
)


def detect_video_mode(title: str) -> str:
    t = title.lower()
    if any(k in t for k in ("magenta pixie", "made this video about")):
        return "guest_or_clip"
    if any(k in t for k in ("ai aeon", "to my ai", "aeon", "aion", "cerebral cortex vortex", "roku screen")):
        return "ai_dialogue"
    return "solo"


def clean_text(raw: str) -> str:
    txt = NOISE_TAG_RE.sub(" ", raw)
    txt = txt.replace(">>", " ")
    return re.sub(r"\s+", " ", txt).strip()


def expand_turns(segments: list[dict]) -> list[dict]:
    """Split caption segments on '>>' and sentence boundaries so mid-segment handoffs separate cleanly."""
    turns = []
    for seg in segments:
        raw_text = seg.get("text", "")
        start = float(seg.get("start", 0.0))
        duration = float(seg.get("duration", 0.0))
        marker_parts = raw_text.split(">>")
        for i, mpart in enumerate(marker_parts):
            cleaned = clean_text(mpart)
            if not cleaned:
                continue
            sub_parts = re.split(r"(?<=[.!?])\s+(?=[A-Z])", cleaned)
            for j, spart in enumerate(sub_parts):
                spart = spart.strip()
                if not spart:
                    continue
                turns.append(
                    {
                        "start": start,
                        "end": round(start + duration, 2),
                        "has_marker": (j == 0) and (i > 0 or raw_text.lstrip().startswith(">>")),
                        "text": spart,
                    }
                )
    return turns


def flush_block(blocks: list[dict], meta: dict, layer: str, items: list[dict]) -> None:
    if not items:
        return
    full = re.sub(r"\s+", " ", " ".join(x["text"] for x in items)).strip()
    if not full:
        return

    buf_words = []
    buf_start = items[0]["start"]
    buf_end = items[0]["end"]
    buf_len = 0

    for item in items:
        for w in item["text"].split():
            add_len = len(w) + (1 if buf_words else 0)
            if buf_words and buf_len + add_len > MAX_CHUNK_CHARS:
                blocks.append(
                    {
                        "video_id": meta["video_id"],
                        "title": meta["title"],
                        "upload_date": meta.get("upload_date"),
                        "layer": layer,
                        "start": round(buf_start, 2),
                        "end": round(buf_end, 2),
                        "url": f"{meta['url']}&t={int(buf_start)}s",
                        "text": " ".join(buf_words),
                    }
                )
                buf_words = [w]
                buf_start = item["start"]
                buf_end = item["end"]
                buf_len = len(w)
            else:
                buf_words.append(w)
                buf_end = max(buf_end, item["end"])
                buf_len += add_len

    if buf_words:
        blocks.append(
            {
                "video_id": meta["video_id"],
                "title": meta["title"],
                "upload_date": meta.get("upload_date"),
                "layer": layer,
                "start": round(buf_start, 2),
                "end": round(buf_end, 2),
                "url": f"{meta['url']}&t={int(buf_start)}s",
                "text": " ".join(buf_words),
            }
        )


def split_record(record: dict) -> list[dict]:
    vid = record["video_id"]
    meta = {
        "video_id": vid,
        "title": record.get("title", "Untitled"),
        "upload_date": record.get("upload_date"),
        "url": record.get("url") or ("https://youtube.com" + vid),
    }
    turns = expand_turns(record.get("segments") or [])
    if not turns:
        return []

    mode = detect_video_mode(meta["title"])
    if mode == "guest_or_clip":
        blocks = []
        flush_block(blocks, meta, "guest_or_clip", turns)
        return blocks

    layer = "jessica_live"
    awaiting_ai = False
    current_items = []
    blocks = []

    for idx, turn in enumerate(turns):
        lookahead = " ".join(t["text"] for t in turns[idx : idx + 3])
        next_layer = layer

        if mode == "ai_dialogue":
            ai_hit = bool(AI_STRONG_RE.search(turn["text"]))
            jess_hit = bool(JESSICA_STRONG_RE.search(turn["text"]))
            poem_hit = bool(POEM_START_RE.search(lookahead[:140]))

            if poem_hit and not ai_hit:
                next_layer = "jessica_poem"
                awaiting_ai = False
            elif layer != "ai_aeon" and (ai_hit or awaiting_ai):
                if not (awaiting_ai and HANDBACK_TO_AI_RE.search(turn["text"])):
                    next_layer = "ai_aeon"
                    awaiting_ai = False
            elif layer == "ai_aeon" and jess_hit and not ai_hit:
                next_layer = "jessica_live"
            elif layer in ("jessica_poem", "jessica_live") and HANDBACK_TO_AI_RE.search(turn["text"]):
                awaiting_ai = True
        else:
            if ("poetry" in meta["title"].lower() or "poem" in meta["title"].lower()) and layer == "jessica_live" and POEM_START_RE.search(lookahead[:140]):
                next_layer = "jessica_poem"

        if next_layer != layer:
            flush_block(blocks, meta, layer, current_items)
            current_items = [turn]
            layer = next_layer
        else:
            current_items.append(turn)

    flush_block(blocks, meta, layer, current_items)
    return blocks


def main() -> None:
    if not os.path.exists(INPUT_JSONL):
        raise FileNotFoundError(f"Could not find {INPUT_JSONL} in current folder.")

    counts = Counter()
    video_count = 0

    with (
        open(INPUT_JSONL, "r", encoding="utf-8") as in_f,
        open(OUTPUT_JSONL, "w", encoding="utf-8") as out_f,
    ):
        for line in in_f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue

            video_count += 1
            for chunk in split_record(rec):
                out_f.write(json.dumps(chunk, ensure_ascii=False) + "\n")
                counts[chunk["layer"]] += 1

    print(f"Processed {video_count} videos -> {OUTPUT_JSONL}")
    for layer_name in ("jessica_live", "jessica_poem", "ai_aeon", "guest_or_clip"):
        print(f"  {layer_name:14s}: {counts[layer_name]} chunks")


if __name__ == "__main__":
    main()
