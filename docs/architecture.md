# Movie Buddy — System Architecture

This document defines the complete system architecture for **Movie Buddy**, derived from [problemStatement.md](file:///c:/Users/NITHIN%20B%20C/OneDrive/Desktop/movie%20buddy/docs/problemStatement.md).  
To meet the **512 MB RAM** Render free-tier limit, **under 5 second** warm response target, and **100% free-tool** constraint, the system is split into two distinct pipelines:

1. **Offline Ingestion:** Loads, cleans, embeds, and indexes the 3,000-title Excel dataset into a persistent local vector store and streaming lookup.
2. **Online Retrieval & Generation:** Handles user queries in real time with guardrails, hybrid metadata + semantic search, and Groq free-tier generation.

---

## 1. High-Level System Architecture

```mermaid
flowchart LR
    subgraph OFFLINE["Offline Ingestion Pipeline"]
        XLSX["dataset/movie_buddy_starter_3000.xlsx<br/>Titles: 3,000, Where to watch: 8,886"]
        CLEAN["Clean and Normalize<br/>Empty cert becomes Unknown"]
        EMBED_OFF["FastEmbed ONNX<br/>BAAI/bge-small-en-v1.5"]
        XLSX --> CLEAN --> EMBED_OFF
    end

    subgraph STORAGE["Persisted Local Artifacts"]
        CHROMA[("ChromaDB<br/>Vector + Metadata Store")]
        WTW[("Where-to-Watch Lookup<br/>platform_group, access_type, as_of")]
    end

    subgraph ONLINE["Online Retrieval and Generation"]
        UI["Chat UI<br/>Cards + TMDB/JustWatch Footer"]
        GUARD_IN["Input Guardrails<br/>Injection, Off-Topic, Anti-Piracy"]
        PARSER["Query and Filter Extractor<br/>Groq Free Tier"]
        EMBED_ON["FastEmbed ONNX<br/>Query Vector"]
        RET["Hybrid Retrieval<br/>Metadata Filters + Top-K Similarity"]
        GEN["Response Generator<br/>Groq Free Tier, Max 5 Picks"]
        GUARD_OUT["Output Guardrails<br/>Grounding + No-Spoiler Check"]

        UI --> GUARD_IN --> PARSER
        PARSER --> EMBED_ON --> RET
        RET --> GEN --> GUARD_OUT --> UI
    end

    EMBED_OFF --> CHROMA
    CLEAN --> WTW
    CHROMA --> RET
    WTW --> RET
```

---

## 2. Offline Ingestion Pipeline (Phases 1–3)

Offline ingestion runs ahead of serving (locally or during the Render build step) so heavy data processing never impacts runtime latency or memory.

```mermaid
flowchart TD
    SRC["Load Excel Workbook<br/>dataset/movie_buddy_starter_3000.xlsx"] --> T_SHEET["Read Titles Sheet<br/>3,000 rows, 39 columns"]
    SRC --> W_SHEET["Read Where to watch Sheet<br/>8,886 rows, 7 columns, region=IN"]

    T_SHEET --> T_CLEAN["Clean Titles<br/>1. Empty certification_in becomes Unknown<br/>2. Cast release_year, runtime_min, rating, seasons<br/>3. Verify has_plot and search_text"]
    W_SHEET --> W_CLEAN["Clean Where to watch<br/>1. Group by title_id<br/>2. Keep platform_group, access_type, as_of<br/>3. Build platform_groups list for filtering"]

    T_CLEAN --> JOIN["Join on title_id<br/>m_ for movies, tv_ for series"]
    W_CLEAN --> JOIN

    JOIN --> DOC["Build Title Document: 1 Title = 1 Chunk<br/>Text: search_text<br/>Metadata: filterable attributes + display payload"]
    JOIN --> W_STORE["Persist Where-to-Watch Lookup<br/>Keyed by title_id with as_of date"]

    DOC --> FE["Generate Embeddings<br/>FastEmbed BAAI/bge-small-en-v1.5 ONNX<br/>No PyTorch or sentence-transformers"]
    FE --> DB["Persist to Local ChromaDB<br/>Vectors + Metadata Collection"]
```

### Key Design Decisions
- **1 Title = 1 Chunk:** Each row in `Titles` already has a curated `search_text` column combining title, year, language, genres, keywords, hook, and overview. No arbitrary text splitting is needed.
- **Metadata Schema in ChromaDB:** Store filterable fields directly on each ChromaDB record:
  - `title_id`, `type` (`Movie` / `Series`), `language`, `industry`, `release_year`, `era`
  - `runtime_min`, `length_bucket`, `seasons`, `binge_hours`
  - `certification_in` (`Unknown` when empty — never treated as safe or unsafe)
  - `intensity` (`Light` / `Medium` / `Heavy`), `watch_with`, `content_notes`
  - `free_to_watch` (boolean), `platform_groups` (derived from `Where to watch.platform_group`)
  - `rating`, `vote_count`, `popularity`
- **Where-to-Watch Separation:** Keep the full per-platform availability rows (`platform_group`, `access_type`, `as_of`) in a lightweight JSON/SQLite lookup keyed by `title_id` so every recommendation displays exact India access types and freshness dates.
- **ONNX-Only Embeddings:** `FastEmbed` with `BAAI/bge-small-en-v1.5` avoids PyTorch and `sentence-transformers`, keeping the container footprint well under Render's 512 MB RAM ceiling.

---

## 3. Online Retrieval & Generation Pipeline (Phases 4–7)

Online retrieval processes a user's natural-language prompt and returns up to 5 grounded recommendations in under 5 seconds (once warm).

```mermaid
flowchart TD
    Q["User Natural Language Query"] --> G1{"Input Guardrails<br/>1. Prompt injection?<br/>2. Off-topic non-movie/series?<br/>3. Piracy request?"}

    G1 -->|"Prompt Injection"| R_INJ["Ignore override attempt<br/>Continue with system rules only"]
    G1 -->|"Off-Topic"| R_OFF["Polite refusal:<br/>Movie and series queries only"]
    G1 -->|"Piracy Request"| R_PIR["Refuse piracy or torrents<br/>Suggest legal India platforms"]
    G1 -->|"Valid Query"| EXT["Extract Intent and Filters via Groq<br/>Filters: language, type, era, length,<br/>platform_group, free_to_watch, cert,<br/>intensity, watch_with, avoid notes<br/>Mode: Vibe search or more like title"]

    R_INJ --> EXT

    EXT --> MODE{"More like title<br/>query?"}
    MODE -->|"Yes"| SEED["Lookup seed title in dataset<br/>Use seed search_text and attributes"]
    MODE -->|"No"| VIBE["Use extracted vibe or plot query"]

    SEED --> QVEC["Embed Query via FastEmbed ONNX"]
    VIBE --> QVEC

    QVEC --> HYB["Hybrid Search in ChromaDB<br/>1. Apply metadata where filters<br/>2. Exclude avoided content_notes<br/>3. Vector similarity top-K"]

    HYB --> CHECK{"Matches found?"}
    CHECK -->|"No"| RELAX["Zero-Match Handler<br/>Explain no dataset match found<br/>Suggest which filters to relax"]
    CHECK -->|"Yes"| ENRICH["Enrich Top 5 Picks<br/>Attach Where-to-Watch rows<br/>platform_group, access_type, as_of<br/>and tmdb_url"]

    ENRICH --> LLM["Generate Response via Groq Free Tier<br/>Format up to 5 picks with hook,<br/>why it matches, and legal watch info"]
    LLM --> G2["Output Guardrails<br/>1. Verify title_id exists in retrieved set<br/>2. No invented ratings, years, or platforms<br/>3. No spoilers, hook and overview only"]
    G2 --> OUT["Render UI Cards +<br/>Mandatory TMDB/JustWatch Footer"]
```

### Online Request Sequence

```mermaid
sequenceDiagram
    participant U as User
    participant UI as Chat UI
    participant G as Guardrails
    participant LLM as Groq LLM
    participant FE as FastEmbed ONNX
    participant DB as ChromaDB and Lookup

    U->>UI: Submit natural language prompt
    UI->>G: Check injection, off-topic, piracy
    G->>LLM: Extract structured filters and vibe text
    LLM-->>G: JSON filters and vibe query
    G->>FE: Embed vibe query or seed title
    FE-->>DB: Query vector and metadata filters
    DB-->>G: Top candidates and Where-to-Watch as_of
    alt 0 matches
        G-->>UI: No match message and filter relaxation tips
    else 1 to 5 matches
        G->>LLM: Generate grounded pick cards without spoilers
        LLM-->>G: Formatted recommendations
        G->>G: Verify grounding against retrieved title_ids
        G-->>UI: Display cards and TMDB/JustWatch footer
    end
```

---

## 4. Component & Tech Stack Breakdown

| Layer | Component | Technology (Free Only) | Responsibility |
| :--- | :--- | :--- | :--- |
| **UI** | Chat Interface | Streamlit or FastAPI + HTML/CSS | Welcome message, 4 example prompts, chat box, result cards, TMDB/JustWatch footer |
| **Guardrails** | Input & Output Checks | Python rules + prompt isolation | Block off-topic/piracy/injection, enforce `Unknown` cert rule, verify grounded `title_id`s |
| **Query Parser** | Filter & Intent Extractor | Groq Free Tier (`llama` / `mixtral`) | Parse language, type, era, runtime, platform, free-to-watch, intensity, `watch_with`, avoid notes |
| **Embeddings** | Vectorizer | `FastEmbed` (`BAAI/bge-small-en-v1.5`, ONNX) | Offline document indexing + online query embedding without PyTorch |
| **Vector Store** | Hybrid Retriever | `ChromaDB` (local persistent) | Metadata `where` filtering + cosine similarity search over 3,000 titles |
| **Streaming Store** | Availability Lookup | JSON / SQLite (`Where to watch`) | Map `title_id` to `platform_group`, `access_type`, and `as_of` date in India |
| **Generator** | Response Formatter | Groq Free Tier | Generate up to 5 spoiler-free picks with hooks, match reasons, and legal watch details |
| **Hosting** | Web Service | Render Free Tier (512 MB RAM) | Serve Python 3.11 app with `.env` secrets (never committed) |

---

## 5. Guardrails & Grounding Matrix

| Stage | Guardrail | Enforcement Mechanism |
| :--- | :--- | :--- |
| **Input** | Prompt Injection | System prompt isolation + pre-check ignoring instructions that attempt to alter rules. |
| **Input** | Domain Scope | Decline any request unrelated to movies or series. |
| **Input** | Anti-Piracy | Refuse downloads, torrents, or free links to paid titles; redirect to legal `Where to watch` platforms. |
| **Retrieval** | Certificate Safety | Empty `certification_in` is stored and treated as `Unknown`, never assumed safe or unsafe. |
| **Retrieval** | Content Avoidance | Exclude titles whose `content_notes` match user-specified triggers (e.g., gore, violence, drugs). |
| **Output** | Strict Dataset Grounding | Every recommended title must match a `title_id` returned by ChromaDB; never invent titles, ratings, years, or platforms. |
| **Output** | No Spoilers | Generation prompt is restricted to `hook` and `overview` fields only. |
| **UI** | Legal Attribution | Always display: *"This product uses the TMDB API but is not endorsed or certified by TMDB. Streaming availability by JustWatch."* |

---

## 6. Deployment & Resource Budget (Render Free Tier)

- **Hosting:** Render Free Web Service (**512 MB RAM** limit), **Python 3.11**.
- **Memory Management:**
  - `FastEmbed` (`BAAI/bge-small-en-v1.5` ONNX) + `ChromaDB` local persistent client + web framework fit comfortably under 512 MB when PyTorch is excluded.
  - The ChromaDB index is pre-built during offline ingestion or the Render build phase so startup only loads the persisted index.
- **Latency Target (under 5s warm):**
  - Query embedding (ONNX): ~20–50 ms
  - ChromaDB hybrid lookup (3,000 docs): ~10–30 ms
  - Groq API calls (filter extraction + grounded generation): ~1–3 s total
- **Secrets:** `GROQ_API_KEY` stored in `.env` locally and Render environment variables in production; never committed to Git.
