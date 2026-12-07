# Movie Buddy — Implementation Plan

This implementation plan translates [problemStatement.md](file:///c:/Users/NITHIN%20B%20C/OneDrive/Desktop/movie%20buddy/docs/problemStatement.md) and [architecture.md](file:///c:/Users/NITHIN%20B%20C/OneDrive/Desktop/movie%20buddy/docs/architecture.md) into 10 actionable phases.  
All phases strictly use **free models, free tools, and free-tier limits** (Python 3.11, FastEmbed ONNX without PyTorch, local persistent ChromaDB, Groq free tier, and Render free tier at 512 MB RAM).

---

## Free-Tier Stack & Limits Summary
- **Runtime:** Python 3.11
- **Embeddings:** `fastembed` (`BAAI/bge-small-en-v1.5`, ONNX) — no PyTorch, no `sentence-transformers`
- **Vector Store:** `chromadb` (local persistent directory)
- **LLM:** Groq free tier (`GROQ_API_KEY` in `.env`, never committed; stay within free-tier RPM/TPM limits)
- **Hosting:** Render free web service (**512 MB RAM** limit, **< 5s** warm response target)
- **Data:** Strictly [movie_buddy_starter_3000.xlsx](file:///c:/Users/NITHIN%20B%20C/OneDrive/Desktop/movie%20buddy/dataset/movie_buddy_starter_3000.xlsx) — no scraping, no external APIs, no user accounts or watch history

---

## Phase 0: Setup

- **Goal:** Establish a clean Python 3.11 project environment with free-only dependencies, repository structure, and secure secret management.
- **Tasks:**
  1. Create a Python 3.11 virtual environment and pin `python-version` / `runtime.txt` to `3.11`.
  2. Create `requirements.txt` with lightweight free dependencies only (`openpyxl` / `pandas`, `fastembed`, `chromadb`, `groq`, `python-dotenv`, and UI framework such as `streamlit` or `fastapi` + `uvicorn`). Explicitly exclude `torch` and `sentence-transformers`.
  3. Set up project folders (`src/`, `data/` or `dataset/`, `chroma_db/`, `tests/`, `docs/`).
  4. Create `.env.example` with `GROQ_API_KEY=` and add `.env`, `chroma_db/` (if built at deploy time), and `__pycache__/` to `.gitignore`.
  5. Configure local `.env` with a free-tier Groq API key and verify a minimal health-check import of `fastembed`, `chromadb`, and `groq`.
- **Exit Criteria:**
  - `python --version` reports `3.11.x`.
  - All packages in `requirements.txt` install cleanly with **zero** PyTorch/`sentence-transformers` dependencies.
  - `.gitignore` blocks `.env` from being tracked by Git.
  - Groq API key loads from `.env` without hardcoding secrets.

---

## Phase 1: Load and Clean the Data

- **Goal:** Ingest `Titles` (3,000 rows) and `Where to watch` (8,886 rows) from `dataset/movie_buddy_starter_3000.xlsx` into clean, normalized records with no missing critical fields.
- **Tasks:**
  1. Load `Titles` and `Where to watch` sheets using `openpyxl` / `pandas`.
  2. Normalize `certification_in`: replace all empty/null values (1,226 rows) with `"Unknown"` — never treat empty as safe or unsafe.
  3. Cast numeric columns (`release_year`, `runtime_min`, `seasons`, `episodes`, `binge_hours`, `rating`, `vote_count`, `popularity`) and boolean columns (`free_to_watch`, `has_plot`).
  4. Clean `Where to watch` rows (`region == "IN"`): group by `title_id`, use `platform_group` (22 clean groups) for platform names, and preserve `access_type` (`Subscription`, `Free`, `Free with ads`, `Rent`, `Buy`) and `as_of`.
  5. Join `Titles` and `Where to watch` on `title_id` (`m_` / `tv_`) and persist the cleaned `Where to watch` lookup (JSON or SQLite) keyed by `title_id`.
- **Exit Criteria:**
  - Exactly **3,000** `Titles` records (2,477 Movies, 523 Series) and **8,886** `Where to watch` rows are loaded without errors.
  - Zero null/empty `certification_in` values remain (all converted to `"Unknown"`).
  - Every `title_id` in `Where to watch` maps cleanly to `platform_group`, `access_type`, and `as_of`.

---

## Phase 2: Chunking

- **Goal:** Prepare one self-contained, embedding-ready document and structured metadata payload per title using **1 Title = 1 Chunk (Entity-Level Document Chunking)**, and persist the chunks to `data/processed/chunks.jsonl`.
- **Chosen Strategy & Rationale:**
  - **1 Title = 1 Chunk:** Each row in `Titles` has a curated `search_text` column (median 61 words / 405 chars, p95 112 words / 715 chars, max 184 words / 1,103 chars), which fits well inside `BAAI/bge-small-en-v1.5`'s 512-token limit with zero truncation.
  - **Why not split:** Splitting short title summaries separates genres/keywords from the plot overview, weakens semantic vibe and `"more like <title>"` matching, and creates duplicate `title_id` hits in Top-K retrieval. Keeping 1 chunk per title also keeps the ChromaDB index at exactly 3,000 vectors for Render's 512 MB RAM and `< 5s` warm latency budget.
- **Tasks:**
  1. Read `data/processed/titles_cleaned.csv` and validate that all 3,000 titles have `has_plot == True` and non-empty `search_text`.
  2. Set `search_text` as the `document` text for each title (`id = title_id`).
  3. Construct a flat, ChromaDB-compatible `metadata` dictionary per `title_id` using scalar values only (`str`, `int`, `float`, `bool` — no `None` or `NaN`), including filterable fields (`type`, `language`, `industry`, `release_year`, `era`, `runtime_min`, `length_bucket`, `seasons`, `episodes`, `binge_hours`, `certification_in`, `intensity`, `watch_with`, `content_notes`, `free_to_watch`, `platform_groups`, `rating`, `vote_count`, `popularity`) and display/citation fields (`title`, `original_title`, `genres`, `keywords`, `mood`, `themes`, `hook`, `overview`, `director_or_creator`, `top_cast`, `streaming_in`, `tmdb_url`, `imdb_url`, `poster_url`, `watch_page_url`, `data_as_of`).
  4. Save all 3,000 chunks to `data/processed/chunks.jsonl`.
- **Exit Criteria:**
  - `data/processed/chunks.jsonl` contains exactly **3,000** chunks, each with a unique `title_id`, non-empty `document`, and valid scalar `metadata`.
  - Metadata types strictly conform to ChromaDB scalar constraints (`str`, `int`, `float`, `bool`).

---

## Phase 3: Embeddings and Vector Database

- **Goal:** Generate local CPU ONNX embeddings using `FastEmbed` (`BAAI/bge-small-en-v1.5`) and persist all 3,000 title chunks and metadata into a local `ChromaDB` database at `data/chroma/`.
- **Chosen Stack & Rationale:**
  - **Embedding Model:** `FastEmbed` with `BAAI/bge-small-en-v1.5` (384-dim, ONNX Runtime, MIT license). Runs locally on CPU with no API key, no PyTorch, and no `sentence-transformers`, fitting Render's 512 MB RAM ceiling.
  - **Vector Database:** `ChromaDB` (`chromadb.PersistentClient(path="data/chroma")`, cosine similarity `hnsw:space: cosine`). Supports native metadata `where` filtering combined with vector search.
- **Tasks:**
  1. Read all 3,000 chunks from `data/processed/chunks.jsonl`.
  2. Initialize `fastembed.TextEmbedding(model_name="BAAI/bge-small-en-v1.5")` on CPU.
  3. Batch-embed all 3,000 `document` (`search_text`) strings offline.
  4. Initialize `chromadb.PersistentClient(path="data/chroma")` and get/create collection `movie_buddy_titles` (`hnsw:space = "cosine"`).
  5. Idempotently `upsert` all 3,000 `ids`, `embeddings`, `documents`, and `metadatas` in batches.
  6. Run a sanity query against `data/chroma/` to verify vector count (3,000), metadata retrieval, and sub-second latency.
- **Exit Criteria:**
  - Persisted `ChromaDB` database exists at `data/chroma/` and collection `movie_buddy_titles` contains exactly **3,000** vectors.
  - Sanity query returns relevant titles with full metadata in under 1 second on CPU without PyTorch installed.

---

## Phase 4: Retrieval

- **Goal:** Implement deterministic (zero-LLM) hybrid retrieval over `data/chroma/` combining structured metadata filtering (`facts`, `free_to_watch`, `runtime_min`), semantic vibe search, `"more like <title>"` similarity, and zero-match filter relaxation.
- **Chosen Strategy:**
  - **Rule-Based Query & Filter Parser:** Extract `type`, `language`/`industry` (including OR-lists via `$in`), `era`/`release_year`, `runtime_min` (`"under 2 hours"` → `<= 120`), `free_to_watch`, `platform_group` aliases, `intensity`, `watch_with`, `content_notes` to avoid, and `"more like <title>"` without an LLM.
  - **Two-Stage Hybrid Search:** Apply scalar filters natively in ChromaDB `where`, then post-filter comma-separated fields (`platform_groups`, `watch_with`, `content_notes`, and strict family-safe `certification_in` excluding `"A"` and `"Unknown"`) in Python.
  - **Re-Ranking & Enrichment:** Score by cosine similarity (`1 - distance`) plus a light `rating` tie-breaker, return up to 5 picks, and attach `Where to watch` (`platform_group`, `access_type`, `as_of`) from `data/processed/where_to_watch_lookup.json`.
  - **Zero-Match Relaxation:** When 0 titles match, state that nothing in the dataset matches and probe relaxing one active filter at a time to suggest which filter(s) to relax.
- **Tasks:**
  1. Build `src/retrieve.py` with `parse_query()`, `retrieve()`, and singleton loaders for `FastEmbed`, `ChromaDB`, and `where_to_watch_lookup.json`.
  2. Support multi-value OR filters (`$in`), runtime bounds (`$lte` / `$gt`), `free_to_watch == True`, and `"more like <title>"` seed lookup (excluding the seed title itself).
  3. Implement zero-match detection with automated filter-relaxation suggestions.
  4. Test with 3+ representative queries and inspect top-5 scores.
- **Exit Criteria:**
  - Multi-filter queries return up to 5 grounded picks with scores and `Where to watch` details.
  - `"More like <title>"` excludes the seed title and returns similar dataset titles.
  - Impossible filter combinations return a clear zero-match message with relaxation suggestions.

---

## Phase 5: Generation with Groq

- **Goal:** Generate concise, grounded, spoiler-free recommendations (up to 5 picks) using the Groq free tier within the 5-second warm latency budget and zero local LLM RAM overhead.
- **Model & Parameters (configured in `.env`):**
  - `GROQ_MODEL=openai/gpt-oss-20b` (Groq free tier, cloud-hosted — uses 0 MB local RAM)
  - `GROQ_TEMPERATURE=0.2`
  - `GROQ_MAX_TOKENS=500`
- **Tasks:**
  1. Store `GROQ_API_KEY`, `GROQ_MODEL`, `GROQ_TEMPERATURE`, `GROQ_MAX_TOKENS`, `CHROMA_DIR`, and `COLLECTION_NAME` in `.env` (and `.env.example`).
  2. Build `src/generate.py` with `SYSTEM_PROMPT` enforcing strict dataset grounding, no spoilers (`hook` + `overview` only), anti-piracy, off-topic refusal, prompt-injection defense, and `Unknown` certificate safety.
  3. Pass **only** the retrieved dataset records (`title`, `type`, `release_year`, `language`, `runtime_min`/`seasons`, `rating`, `certification_in`, `hook`, `overview`, `where_to_watch` with `platform_group`, `access_type`, `as_of`, and `tmdb_url`) to Groq.
  4. Handle `no_match` results by instructing the LLM to state nothing matched and share `relax_suggestions`.
  5. Add graceful error handling / retry-once logic for Groq rate-limit (`429`) responses.
- **Exit Criteria:**
  - Generated responses include all required fields for up to 5 picks using `openai/gpt-oss-20b` (`temperature=0.2`, `max_tokens=500`).
  - End-to-end warm response time (retrieval + Groq generation) is **under 5 seconds**.
  - Free-tier Groq limits are respected with clean error handling on rate limits.

---

## Phase 6: Guardrails

- **Goal:** Enforce strict dataset grounding, anti-piracy, no-spoiler, prompt-injection defense, and off-topic refusal using **plain Python rules** (zero extra libraries, zero paid services) plus `SYSTEM_PROMPT`.
- **Architecture:**
  - **Pre-Retrieval (`check_input`):** Validates empty/oversized input, blocks piracy requests (redirecting to legal platforms), declines off-topic queries, and neutralizes prompt-injection attempts before hitting FastEmbed/ChromaDB/Groq.
  - **Retrieval-Level:** Treats `certification_in == "Unknown"` strictly as unknown and enforces `content_notes` exclusions.
  - **Post-LLM (`check_output`):** Verifies the LLM response is grounded in `RETRIEVED_RESULTS` `title`s, blocks any piracy links/terms, and ensures `no_match` responses do not invent titles.
- **Tasks:**
  1. Build `src/guardrails.py` with `check_input(query)` and `check_output(answer, retrieval_out)` using standard-library `re` only.
  2. Integrate `check_input` before `retrieve()` and `check_output` after Groq generation in `src/generate.py`.
  3. Add unit tests in `tests/test_phase6.py` covering piracy, off-topic, prompt injection, empty input, and output grounding.
- **Exit Criteria:**
  - Piracy, off-topic, and prompt-injection probes are blocked pre-retrieval without calling Groq.
  - Post-LLM validator catches ungrounded or unsafe outputs.

---

## Phase 7: UI

- **Goal:** Connect the static cinematic UI ([ui/index.html](file:///c:/Users/NITHIN%20B%20C/OneDrive/Desktop/movie%20buddy/ui/index.html)) to the Phase 4–6 backend via a lightweight Python **FastAPI + Uvicorn** server (`src/app.py`) ready for Render's 512 MB RAM free tier, without altering the visual design.
- **Tasks:**
  1. Build `src/app.py` with FastAPI:
     - `GET /` serves `ui/index.html`.
     - `GET /health` returns `{"status": "ok"}`.
     - `POST /api/chat` runs `generate_response(query, top_k=5)` (Phase 6 guardrails → Phase 4 retrieval → Phase 5 Groq → Phase 6 output check) and returns `status`, `answer`, structured `cards` (up to 5), and `relax_suggestions`.
  2. Wire `ui/index.html` `<script>` to call `POST /api/chat` on form submit and example-chip clicks, rendering the grounded answer, up to 5 movie/series cards (with `poster_url`, `platform_group`, `access_type`, `as_of`, and `tmdb_url`), and the zero-match relaxation callout while keeping the design intact.
  3. Keep the mandatory TMDB/JustWatch footer visible across all states, with no login or watch history.
- **Exit Criteria:**
  - `GET /` serves `ui/index.html` cleanly.
  - Submitting a query or clicking any of the 4 example prompts hits `POST /api/chat` and renders grounded cards or zero-match/guardrail messages end to end.

---

## Phase 8: Testing

- **Goal:** Validate accuracy, guardrails, edge cases, and latency using a 20-question test suite.
- **Tasks:**
  1. Author a **20-question test suite** (`tests/test_questions.py` or JSON + pytest) covering:
     - Language & industry filters (Kannada, Hindi, Tamil, Telugu, Malayalam, English, Korean, etc.)
     - Type (`Movie` vs `Series`), era/year, runtime/length, `free_to_watch`, `platform_group`
     - Vibe, mood, themes, and `"more like <title>"` queries
     - `intensity`, `watch_with`, `certification_in` (`Unknown` handling), and `content_notes` avoidance
     - Zero-match filter relaxation
     - Guardrails: out-of-dataset title request, piracy request, off-topic query, prompt injection, spoiler prevention
  2. Run the 20-question suite against the full pipeline and measure warm response latency for each query.
  3. Fix any retrieval, prompt, or guardrail failures until all 20 pass.
- **Exit Criteria:**
  - **20 / 20 test questions pass**.
  - Warm response latency is **under 5 seconds** per query.

---

## Phase 9: Deploy on Render

- **Goal:** Deploy Movie Buddy to a public Render Free Web Service within the 512 MB RAM limit and verify live performance.
- **Tasks:**
  1. Add a Render configuration (`render.yaml` or dashboard settings) using Python 3.11, build command (`pip install -r requirements.txt` + optional offline index build if `chroma_db/` is not committed), and start command.
  2. Set `GROQ_API_KEY` in Render's environment variables (never in Git).
  3. Deploy to Render free tier and monitor memory usage to confirm the app stays under **512 MB RAM**.
  4. Smoke-test the public Render URL with sample prompts, guardrail probes, and latency checks once warm.
- **Exit Criteria:**
  - App is live and accessible on a **public Render URL**.
  - Peak runtime memory stays within the **512 MB RAM** free-tier limit.
  - Warm answers arrive in **under 5 seconds**, and the TMDB/JustWatch footer is visible on the live site.
