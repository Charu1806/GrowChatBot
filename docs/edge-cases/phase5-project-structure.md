# Edge Cases — Phase 5: Project Structure

Scope: repo layout, config, secrets, empty data dirs, tests, local Chroma, dual LLM keys.

| ID | Edge case | Example / trigger | Expected handling |
|----|-----------|-------------------|-------------------|
| P5-01 | Missing `.env` | Developer clones repo | `.env.example` documents `GEMINI_API_KEY` and `GROQ_API_KEY`. App starts embeddings locally; LLM calls show clear “API key missing.” |
| P5-02 | Real secrets committed | `.env` in git | `.gitignore` must include `.env`, `data/chroma_db/`, `data/raw/` if large. Never commit keys. |
| P5-03 | Only Gemini key set | Groq env empty | Primary works; fallback skipped with log. Inverse: only Groq → use Groq as available provider. |
| P5-04 | Both keys invalid | 401 | Static unavailable message after both fail. |
| P5-05 | `data/chroma_db/` empty | Fresh clone | `app.py` detects empty collection and tells user to run ingest. Do not crash with Chroma internals. |
| P5-06 | `data/raw/` missing | First ingest | Create directories in ingest script. |
| P5-07 | Config drift | `config.py` model name vs architecture | Single source of truth in `src/config.py` (Gemini Flash, Groq LLaMA, MiniLM, thresholds 0.65 / top-k 5 / top-n 3). |
| P5-08 | Wrong working directory | `streamlit run app.py` from repo root vs `src/` | Document `streamlit run src/app.py` from repo root. Paths in config are repo-relative. |
| P5-09 | Import errors | Running modules as scripts | Package layout: `src/` on `PYTHONPATH` or `pip install -e .` if added. |
| P5-10 | Tests without corpus | CI has no PDFs | Unit-test classifier/guards with fixtures. Retriever tests use a tiny fixture collection, not production Chroma. |
| P5-11 | Architecture docs vs tree | Extra files (edge-cases) | Tree in architecture should list `docs/edge-cases/`. Missing modules: implement stubs or update docs; do not leave broken imports. |
| P5-12 | `requirements.txt` version clash | chromadb vs sentence-transformers | Pin versions known to work on Python 3.10+. Document Python version in README. |
| P5-13 | Windows vs macOS paths | `data\\chroma_db` | Use `pathlib`. |
| P5-14 | Read-only filesystem | Deploy without write to `data/` | Ingest is offline/dev. Runtime needs read access to Chroma persist dir. |
| P5-15 | README incomplete | Missing AMC/schemes | README must list HDFC + 5 URLs, RAG overview, limitations, disclaimer snippet. |
| P5-16 | Duplicate `context.md` locations | root vs `docs/context.md` | One canonical context file; avoid conflicting scheme lists. |
| P5-17 | Test data contains PII | Fake PAN in tests | Use clearly fake fixtures (`AAAAA0000A` only in unit tests for regex); never real IDs. |
| P5-18 | Optional FastAPI unused | Architecture mentions FastAPI | Not required for MVP. If absent, Streamlit calls pipeline directly. No dangling imports. |
| P5-19 | Model cache huge | Hugging Face hub cache | Document first-run download of MiniLM (~80MB). Offline after cache warm. |
| P5-20 | Concurrent Streamlit users | Shared Chroma read | Read-only query is OK. Do not ingest while serving without a lock. |

## Required files (must exist for Phase 5 to be “complete”)

- `docs/architecture.md`
- `docs/edge-cases/` (this set)
- `README.md` with setup, schemes, RAG, limitations
- Disclaimer: `Facts-only. No investment advice.`
- `.env.example`, `.gitignore`, `requirements.txt`
