"""Phase 4 — Streamlit UI: Luminous Institutional dark theme (Stitch design).

Run:  streamlit run src/app.py

Design tokens from stitch_growchatbot_dark_ui_interface/DESIGN.md:
  background / surface  #051424
  surface-container-low #0d1c2d
  surface-container      #122131
  primary               #cabeff   (lavender)
  secondary             #41eec2   (teal — source links, success)
  tertiary / amber      #ca8100   (disclaimer, refusals)
  on-surface            #d4e4fa
  outline               #938ea1
  outline-variant       #273647
"""

from __future__ import annotations

import html as _html
import re
from pathlib import Path

import streamlit as st

# ── .env ──────────────────────────────────────────────────────────────────────
_env_file = Path(__file__).parent.parent / ".env"
if _env_file.exists():
    try:
        from dotenv import load_dotenv
        load_dotenv(_env_file, override=False)
    except ImportError:
        pass

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(page_title="GrowChatBot", page_icon="🤖", layout="centered")

# ── CSS — Luminous Institutional ──────────────────────────────────────────────
_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;600;700&family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@500&display=swap');

/* === GLOBAL === */
html, body, [data-testid="stApp"] {
    background-color: #051424 !important;
    color: #d4e4fa !important;
    font-family: 'Inter', sans-serif !important;
}
#MainMenu, [data-testid="stHeader"],
[data-testid="stDecoration"], footer { display: none !important; }

::-webkit-scrollbar { width: 4px; }
::-webkit-scrollbar-track { background: #0d1c2d; }
::-webkit-scrollbar-thumb { background: #484555; border-radius: 4px; }

/* Push page content below fixed bars (60px nav + 38px disclaimer) */
.block-container { padding-top: 112px !important; padding-bottom: 80px !important; }

/* === FIXED TOP NAV === */
.gcb-nav {
    position: fixed; top: 0; left: 0; right: 0; z-index: 2000;
    background: #0d1c2d; border-bottom: 1px solid #273647;
    height: 60px; display: flex; align-items: center;
    justify-content: space-between; padding: 0 24px;
}
.gcb-nav-left { display: flex; align-items: center; gap: 10px; }
.gcb-nav-icon {
    width: 34px; height: 34px; border-radius: 9px;
    background: #122131; border: 1px solid #273647;
    display: flex; align-items: center; justify-content: center;
    font-size: 18px; line-height: 1;
}
.gcb-nav-title {
    font-family: 'DM Sans', sans-serif; font-size: 19px;
    font-weight: 700; color: #d4e4fa; letter-spacing: -0.015em;
}
.gcb-badge {
    padding: 5px 13px; border-radius: 9999px;
    background: rgba(62,36,0,0.35); border: 1px solid rgba(202,129,0,0.4);
    font-size: 10px; font-weight: 600; letter-spacing: 0.07em;
    text-transform: uppercase; color: #ca8100;
    white-space: nowrap;
}

/* === DISCLAIMER BANNER === */
.gcb-disclaimer {
    position: fixed; top: 60px; left: 0; right: 0; z-index: 1999;
    background: rgba(62,36,0,0.22); border-left: 3px solid #ca8100;
    padding: 8px 24px; font-size: 12px; line-height: 1.45;
    color: #ffddb8; display: flex; align-items: center; gap: 8px;
}

/* === WELCOME / EMPTY STATE === */
.gcb-welcome {
    display: flex; flex-direction: column; align-items: center;
    text-align: center; padding: 52px 0 32px;
}
.gcb-w-icon {
    width: 68px; height: 68px; border-radius: 18px;
    background: #0d1c2d; border: 1px solid #273647;
    box-shadow: 0 10px 30px rgba(0,0,0,0.5);
    display: flex; align-items: center; justify-content: center;
    font-size: 30px; margin-bottom: 20px;
}
.gcb-w-title {
    font-family: 'DM Sans', sans-serif; font-size: 26px;
    font-weight: 700; color: #d4e4fa; letter-spacing: -0.01em; margin-bottom: 6px;
}
.gcb-w-sub { font-size: 15px; color: #938ea1; max-width: 340px; line-height: 1.55; }

/* === CHAT MESSAGES === */
.gcb-chat { display: flex; flex-direction: column; gap: 16px; padding: 4px 0; }

/* User bubble — right aligned */
.gcb-user-row { display: flex; justify-content: flex-end; margin-bottom: 2px; }
.gcb-user-bubble {
    background: #1c2b3c; color: #d4e4fa;
    padding: 12px 18px; border-radius: 16px 16px 4px 16px;
    max-width: 78%; font-size: 14px; line-height: 1.65;
    border: 1px solid #273647; box-shadow: 0 2px 12px rgba(0,0,0,0.3);
}

/* Bot message — left aligned, no bubble */
.gcb-bot-row { display: flex; align-items: flex-start; gap: 10px; }
.gcb-bot-av {
    width: 32px; height: 32px; flex-shrink: 0;
    background: #0d1c2d; border: 1px solid #273647; border-radius: 50%;
    display: flex; align-items: center; justify-content: center;
    font-size: 15px; margin-top: 2px;
}
.gcb-bot-body { flex: 1; min-width: 0; }
.gcb-bot-text { font-size: 14px; color: #d4e4fa; line-height: 1.75; }
.gcb-source-line {
    margin-top: 9px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 11px; color: #00d1a7; word-break: break-all; opacity: 0.9;
}
.gcb-source-line a { color: #00d1a7; text-decoration: none; }
.gcb-source-line a:hover { text-decoration: underline; opacity: 0.75; }
.gcb-updated-line {
    margin-top: 3px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 10px; color: #938ea1; opacity: 0.65;
}

/* Refusal message — amber */
.gcb-ref-row { display: flex; align-items: flex-start; gap: 10px; }
.gcb-ref-av {
    width: 32px; height: 32px; flex-shrink: 0;
    background: rgba(62,36,0,0.3); border: 1px solid rgba(202,129,0,0.3);
    border-radius: 50%; display: flex; align-items: center;
    justify-content: center; font-size: 15px; margin-top: 2px;
}
.gcb-ref-bubble {
    background: rgba(62,36,0,0.15); border: 1px solid rgba(202,129,0,0.2);
    border-radius: 4px 16px 16px 16px; padding: 12px 16px;
    max-width: calc(100% - 42px); font-size: 14px;
    color: #ffddb8; line-height: 1.7;
}
.gcb-ref-bubble a { color: #41eec2; text-decoration: none; }
.gcb-ref-bubble a:hover { text-decoration: underline; }

/* === CHIP BUTTONS (example queries) === */
[data-testid="stButton"] > button {
    background: #0d1c2d !important; border: 1px solid #273647 !important;
    border-radius: 10px !important; color: #938ea1 !important;
    font-family: 'Inter', sans-serif !important; font-size: 13px !important;
    font-weight: 400 !important; line-height: 1.45 !important;
    text-align: left !important; white-space: normal !important;
    height: auto !important; min-height: 50px !important;
    padding: 10px 14px !important; transition: all 0.18s ease !important;
    width: 100% !important;
}
[data-testid="stButton"] > button:hover {
    border-color: #cabeff !important; color: #cabeff !important;
    background: rgba(202,190,255,0.05) !important;
}

/* === CHAT INPUT === */
[data-testid="stChatInput"] {
    background: #051424 !important;
    border-top: 1px solid #0d1c2d !important;
}
[data-testid="stChatInput"] > div {
    background: #051424 !important; padding: 10px 0 18px !important;
}
[data-testid="stChatInput"] textarea {
    background: #0d1c2d !important; border: 1px solid #273647 !important;
    border-radius: 12px !important; color: #d4e4fa !important;
    font-family: 'Inter', sans-serif !important; font-size: 14px !important;
    box-shadow: 0 0 18px rgba(124,92,252,0.06) !important; resize: none !important;
}
[data-testid="stChatInput"] textarea:focus {
    border-color: #cabeff !important;
    box-shadow: 0 0 0 2px rgba(202,190,255,0.1) !important; outline: none !important;
}
[data-testid="stChatInput"] textarea::placeholder { color: #484555 !important; }
[data-testid="stChatInputSubmitButton"] button {
    background: #7C5CFC !important; border-radius: 8px !important; border: none !important;
}
[data-testid="stChatInputSubmitButton"] button:hover { background: #6b4de8 !important; }

/* === POWERED BY === */
.gcb-powered {
    text-align: center; font-size: 10px; font-weight: 600;
    letter-spacing: 0.07em; text-transform: uppercase;
    color: #938ea1; opacity: 0.4; padding: 2px 0 10px;
}

/* Spinner */
[data-testid="stSpinnerIcon"] { color: #cabeff !important; }
</style>
"""


# ── Cold-start: load embedding model + ChromaDB once ─────────────────────────
@st.cache_resource(show_spinner=False)
def _load_pipeline() -> int:
    """Return chunk count. Rebuilds ChromaDB from chunks.jsonl if missing."""
    from src.pipeline.retriever import _collection, _model

    try:
        count = _collection().count()
        _model()
        return count
    except RuntimeError:
        from src.ingestion.paths import PROCESSED_DIR
        from src.ingestion.embedder import embed_and_store

        chunks_path = PROCESSED_DIR / "chunks.jsonl"
        if not chunks_path.exists():
            return 0
        embed_and_store()
        return _collection().count()


# ── Message helpers ───────────────────────────────────────────────────────────

_REFUSAL_MARKERS = (
    "i can only answer factual",
    "please do not share personal",
    "i can only provide factual",
    "facts-only. no investment advice",
    "your question is too long",
)


def _is_refusal(content: str) -> bool:
    low = content.lower()
    return any(m in low for m in _REFUSAL_MARKERS)


def _parse_bot(content: str) -> tuple[str, str, str]:
    """Split response into (body, source_url, last_updated_date)."""
    body_lines: list[str] = []
    source_url = ""
    last_updated = ""
    for line in content.strip().splitlines():
        s = line.strip()
        if s.startswith("Source:"):
            source_url = s[7:].strip()
        elif s.startswith("Last updated from sources:"):
            last_updated = s[len("Last updated from sources:"):].strip()
        elif s:
            body_lines.append(line)
    return "\n".join(body_lines).strip(), source_url, last_updated


def _linkify(escaped: str) -> str:
    """Make plain URLs in already-escaped text into clickable <a> tags."""
    return re.sub(
        r'(https?://\S+)',
        r'<a href="\1" target="_blank" rel="noopener">\1</a>',
        escaped,
    )


def _render_user(content: str) -> None:
    safe = _html.escape(content).replace("\n", "<br>")
    st.markdown(
        f'<div class="gcb-user-row">'
        f'<div class="gcb-user-bubble">{safe}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )


def _render_bot(content: str) -> None:
    if _is_refusal(content):
        safe = _linkify(_html.escape(content)).replace("\n", "<br>")
        st.markdown(
            f'<div class="gcb-ref-row">'
            f'<div class="gcb-ref-av">⚠️</div>'
            f'<div class="gcb-ref-bubble">{safe}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
        return

    body, source_url, last_updated = _parse_bot(content)
    safe_body = _html.escape(body).replace("\n", "<br>")

    source_html = (
        f'<div class="gcb-source-line">'
        f'&#x2197;&nbsp;<a href="{_html.escape(source_url)}" '
        f'target="_blank" rel="noopener">{_html.escape(source_url)}</a>'
        f'</div>'
    ) if source_url else ""

    footer_html = (
        f'<div class="gcb-updated-line">'
        f'&#x21BB;&nbsp;Last updated from sources: {_html.escape(last_updated)}'
        f'</div>'
    ) if last_updated else ""

    st.markdown(
        f'<div class="gcb-bot-row">'
        f'<div class="gcb-bot-av">🤖</div>'
        f'<div class="gcb-bot-body">'
        f'<div class="gcb-bot-text">{safe_body}</div>'
        f'{source_html}{footer_html}'
        f'</div></div>',
        unsafe_allow_html=True,
    )


# ── RAG pipeline ──────────────────────────────────────────────────────────────

def _answer(query: str) -> str:
    from src.guardrails.input_guard import guard_input
    from src.pipeline.retriever import retrieve
    from src.pipeline.generator import generate
    from src.guardrails.output_guard import guard_output

    classification = guard_input(query)
    if classification.intent != "factual":
        return classification.refusal_message

    chunks = retrieve(query)
    raw = generate(query, chunks)
    return guard_output(raw, chunks)


def _handle(query: str) -> None:
    _render_user(query)
    st.session_state["messages"].append({"role": "user", "content": query})
    with st.spinner("Searching knowledge base…"):
        response = _answer(query)
    _render_bot(response)
    st.session_state["messages"].append({"role": "assistant", "content": response})


# ── RENDER ────────────────────────────────────────────────────────────────────

# 1. Inject CSS
st.markdown(_CSS, unsafe_allow_html=True)

# 2. Fixed nav + disclaimer (injected into DOM as position:fixed overlays)
st.markdown(
    '<div class="gcb-nav">'
    '  <div class="gcb-nav-left">'
    '    <div class="gcb-nav-icon">🤖</div>'
    '    <span class="gcb-nav-title">GrowChatBot</span>'
    '  </div>'
    '  <div class="gcb-badge">Facts-only &middot; No investment advice</div>'
    '</div>'
    '<div class="gcb-disclaimer">'
    '  &#9888;&nbsp;This assistant provides factual information only. '
    '  It does not offer investment advice. '
    '  Verify all data on the official HDFC MF website.'
    '</div>',
    unsafe_allow_html=True,
)

# 3. Session state
if "messages" not in st.session_state:
    st.session_state["messages"] = []

_chunk_count = _load_pipeline()

# 4. Content: welcome state (no messages) or chat history
_EXAMPLES = [
    "What is the expense ratio of HDFC Mid-Cap Fund?",
    "What is the exit load for HDFC ELSS Tax Saver Fund?",
    "What is the minimum SIP amount for HDFC Large Cap Fund?",
]

_show_welcome = (
    not st.session_state["messages"] and "pending" not in st.session_state
)

if _show_welcome:
    st.markdown(
        '<div class="gcb-welcome">'
        '<div class="gcb-w-icon">🤖</div>'
        '<div class="gcb-w-title">GrowChatBot</div>'
        '<div class="gcb-w-sub">Ask me anything about HDFC Mutual Fund schemes</div>'
        '</div>',
        unsafe_allow_html=True,
    )
    cols = st.columns(3)
    for col, ex in zip(cols, _EXAMPLES):
        if col.button(ex, use_container_width=True):
            st.session_state["pending"] = ex
            st.rerun()
else:
    st.markdown('<div class="gcb-chat">', unsafe_allow_html=True)
    for msg in st.session_state["messages"]:
        if msg["role"] == "user":
            _render_user(msg["content"])
        else:
            _render_bot(msg["content"])
    st.markdown('</div>', unsafe_allow_html=True)

# 5. Chip trigger
if "pending" in st.session_state:
    q = st.session_state.pop("pending")
    _handle(q)

# 6. Chat input
if user_input := st.chat_input("Ask about HDFC Mutual Fund schemes…"):
    _handle(user_input)

# 7. Powered-by footer
st.markdown(
    f'<div class="gcb-powered">'
    f'Powered by Institutional Intelligence &nbsp;&middot;&nbsp; '
    f'{_chunk_count:,} knowledge chunks'
    f'</div>',
    unsafe_allow_html=True,
)
