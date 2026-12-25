import os
import re
import sqlite3
import streamlit as st
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

DB_PATH = "jessica_index.db"

FREE_PROVIDERS = {
    "NVIDIA NIM": {
        "base_url": os.getenv("NVIDIA_BASE_URL", "https://nvidia.com"),
        "api_key": os.getenv("NVIDIA_API_KEY", ""),
        "free_models": [
            "nvidia/nemotron-3.5-lightning-30b-a3b",
            "nvidia/nemotron-3-ultra-550b-a55b",
            "deepseek-ai/deepseek-v4.1-flash",
        ],
    },
    "AMD": {
        "base_url": os.getenv("AMD_BASE_URL", "https://amd.com.cn"),
        "api_key": os.getenv("AMD_API_KEY", ""),
        "free_models": [
            "DeepSeek-V4-Flash-0731",
            "Qwen3.8-Flash-Next",
            "MiniCPM5-2B",
        ],
    },
    "OpenRouter": {
        "base_url": os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai"),
        "api_key": os.getenv("OPENROUTER_API_KEY", ""),
        "free_models": [
            "openrouter/free",
            "nvidia/nemotron-3-ultra-550b-a55b:free",
            "google/gemma-4-31b-it:free",
        ],
    },
}

def assert_free_model(provider: str, model: str) -> None:
    clean_model = model.strip()
    if provider == "OpenRouter":
        if clean_model == "openrouter/free" or clean_model.endswith(":free"):
            return
        raise ValueError(f"Blocked non-free OpenRouter model: {clean_model}")

    allowed = FREE_PROVIDERS[provider]["free_models"]
    if clean_model not in allowed:
        raise ValueError(f"Blocked unlisted model for {provider}: {clean_model}")

def build_fts_query(user_query: str) -> str:
    tokens = re.findall(r"[a-zA-Z0-9']+", user_query.lower())
    stop = {"the", "and", "for", "with", "that", "this", "what", "how", "did", "she", "her", "about", "from", "was", "are"}
    words = [t for t in tokens if len(t) > 2 and t not in stop]
    if not words:
        words = tokens[:4]
    return " OR ".join(f'"{w}"' for w in words[:8])

def search_chunks(query: str, layers: list[str], sort_mode: str, limit: int) -> list[dict]:
    if not os.path.exists(DB_PATH) or not layers:
        return []
    fts_query = build_fts_query(query)
    if not fts_query:
        return []

    placeholders = ",".join("?" for _ in layers)
    order_clause = (
        "CAST(part_num AS INTEGER) ASC, CAST(start_sec AS REAL) ASC"
        if sort_mode == "Chronological (P. 22 -> P. 150)"
        else "bm25(chunks_fts)"
    )

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    sql = f"""
        SELECT video_id, title, layer, part_num, era_label, start_sec, end_sec, url, text
        FROM chunks_fts
        WHERE chunks_fts MATCH ?
          AND layer IN ({placeholders})
        ORDER BY {order_clause}
        LIMIT ?
    """
    rows = conn.execute(sql, [fts_query, *layers, limit]).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def call_free_provider(provider: str, api_key: str, base_url: str, model: str, messages: list[dict]) -> str:
    assert_free_model(provider, model)
    client = OpenAI(base_url=base_url.strip(), api_key=api_key.strip(), timeout=45.0)
    resp = client.chat.completions.create(
        model=model.strip(),
        messages=messages,
        temperature=0.3,
        max_tokens=700,
    )
    return resp.choices[0].message.content or ""

st.set_page_config(page_title="Jessica Schab Timeline Explorer (Free-Only)", layout="wide")
st.title("Jessica Schab Transcript & Progression Explorer")
st.caption("Free-tier lock active: paid endpoints are blocked locally before any API call.")

with st.sidebar:
    st.header("Free Endpoint Routing")
    primary = st.selectbox("Primary provider", list(FREE_PROVIDERS.keys()), index=0)
    auto_fallback = st.checkbox("Auto-fallback across free providers", value=True)

    runtime_cfg = {}
    for name, cfg in FREE_PROVIDERS.items():
        with st.expander(name, expanded=(name == primary)):
            key_val = st.text_input(
                f"{name} API Key",
                value=cfg["api_key"],
                type="password",
                key=f"key_{name}",
            )
            model_val = st.selectbox(
                f"{name} Free Model",
                options=cfg["free_models"],
                index=0,
                key=f"model_{name}",
            )
            runtime_cfg[name] = {
                "api_key": key_val,
                "base_url": cfg["base_url"],
                "model": model_val,
            }

    st.header("Transcript Filters")
    selected_layers = st.multiselect(
        "Voice / layer",
        ["jessica_live", "jessica_poem", "ai_aeon", "guest_or_clip"],
        default=["jessica_live", "jessica_poem"],
    )
    sort_mode = st.radio(
        "Order passages by",
        ["Relevance (BM25)", "Chronological (P. 22 -> P. 150)"],
    )
    top_k = st.slider("Retrieved passages", min_value=3, max_value=15, value=8)

question = st.text_input(
    "Ask about themes, beliefs, poems, or shifts across episodes:",
    placeholder="e.g., How does her view of guides and money shift between her poems and live reactions?",
)

if question:
    hits = search_chunks(question, selected_layers, sort_mode, top_k)
    if not hits:
        st.warning("No matching passages found. Try broadening keywords or enabling more layers.")
    else:
        context_blocks = [
            f"[{idx}] Layer: {h['layer']} | Era: {h['era_label']} | "
            f"Title: {h['title']} | Timestamp: {int(h['start_sec'])}s\n"
            f"URL: {h['url']}\n"
            f"Excerpt: {h['text'][:1200]}"
            for idx, h in enumerate(hits, 1)
        ]
        messages = [
            {
                "role": "system",
                "content": (
                    "You analyze transcripts from Jessica Schab's YouTube channel. "
                    "Distinguish clearly between `jessica_poem` (older written poems read aloud), "
                    "`jessica_live` (present-day spoken commentary and vlogs), `ai_aeon` (AI responses), "
                    "and `guest_or_clip` (third-party narration). Cite passage numbers like [1] with timestamps."
                ),
            },
            {
                "role": "user",
                "content": f"Question: {question}\n\nPassages:\n" + "\n\n".join(context_blocks),
            },
        ]

        order = [primary] + ([p for p in FREE_PROVIDERS if p != primary] if auto_fallback else [])
        answer = None
        used_provider = None
        errors = []

        for name in order:
            cfg = runtime_cfg[name]
            if not cfg["api_key"]:
                continue
            try:
                with st.spinner(f"Querying free endpoint: {name} ({cfg['model']})..."):
                    answer = call_free_provider(
                        name, cfg["api_key"], cfg["base_url"], cfg["model"], messages
                    )
                    used_provider = f"{name} — {cfg['model']}"
                    break
            except Exception as exc:
                errors.append(f"{name}: {type(exc).__name__} ({exc})")

        if answer:
            st.caption(f"Answered via free endpoint: **{used_provider}**")
            st.markdown(answer)
        else:
            st.error("No free provider returned a response. Check your API keys or rate limits.")
            for err in errors:
                st.code(err)

        st.subheader("Matched Transcript Passages")
        for idx, h in enumerate(hits, 1):
            label = f"[{idx}] {h['layer']} | {h['era_label']} | {int(h['start_sec'])}s — {h['title']}"
            with st.expander(label):
                st.markdown(f"[Jump to {int(h['start_sec'])}s on YouTube]({h['url']})")
                st.write(h["text"])
