# Production-Grade RAG Architecture & Development Plan (DOA Governance Bot)

> **Overview:** End-to-end architecture for the DOA Governance Bot, covering the **implemented Qdrant + Hybrid RAG prototype** and the **production roadmap**.

---

## End-to-End Architectural Design Flowchart

```mermaid
flowchart TD
    subgraph Indexing["1. Knowledge Indexing & Controlled Publication Sync"]
        DB[("SQLite / PostgreSQL: DOARecord PUBLISHED")]
        CR["Change Request Publish / Archive (change_request_service.py)"]
        POL["Curated Governance Policies (CBB HC & Board Charters)"]
        CHUNK1["Atomic Row Chunks (1 DOARecord = 1 Chunk)"]
        CHUNK2["Section / Clause Chunks"]
        EMB["FastEmbed (BAAI/bge-small-en-v1.5, 384-dim)"]
        QDRANT[("Qdrant Vector DB: doa_governance_kb")]

        DB --> CHUNK1
        CR -->|"ADD / MODIFY / RETIRE"| CHUNK1
        POL --> CHUNK2
        CHUNK1 --> EMB
        CHUNK2 --> EMB
        EMB --> QDRANT
    end

    subgraph QueryFlow["2. Online Query & Hybrid RAG Pipeline"]
        UI["Frontend UI (ChatbotWidget.jsx)"]
        API["FastAPI Endpoint: POST /chatbot/query (chatbot.py)"]
        S1{"Step 1: Guardrails (check_guardrails)"}
        USR[("User Table: Live Authorized Contact")]
        G_OUT["Return Refusal + Authorized Contact"]

        S1_5{"Steps 1.5 - 1.9: Deterministic Fast-Paths (0 Tokens)"}
        FP_LIST["Change Queue | Rule Drilldown | New Request | $250k IT | BRPC vs ECC | Dynamic FX Parser (FX_TO_USD) | Contact Follow-Up"]
        D_OUT["Return Exact Structured Response"]

        GREET{"Pure Greeting / Small-Talk?"}
        SKIP["Skip Retrieval (sources = empty)"]

        RET_SQL["SQL Keyword & Rule ID Lookup (Top 6 PUBLISHED)"]
        RET_Q1["Qdrant DOA Rule Semantic Search (doa_rule)"]
        RET_Q2["Qdrant Policy Chunk Search (policy_chunk)"]
        FX_CTX["Pre-Computed FX Context (build_llm_fx_context)"]

        LLM_CHK{"Step 4: CHATBOT_USE_LLM = true & API Key?"}
        LLM["LLM Call (Groq openai/gpt-oss-20b or OpenAI gpt-4o-mini)"]
        CITE["Filter sources to Cited DOA Rules"]
        FB["Step 5: Deterministic Fallback (generate_fallback_response)"]

        RES["Return ChatbotQueryResponse (response, sources, suggested_actions)"]

        UI --> API
        API --> S1
        S1 -->|"Blocked (Mutation / ERP / RBAC)"| USR
        USR --> G_OUT
        G_OUT --> UI

        S1 -->|"Allowed"| S1_5
        S1_5 -->|"Matched"| FP_LIST
        FP_LIST --> D_OUT
        D_OUT --> UI

        S1_5 -->|"Unmatched"| GREET
        GREET -->|"Yes (Hi / Thanks)"| SKIP
        SKIP --> LLM_CHK

        GREET -->|"No"| RET_SQL
        RET_SQL --> RET_Q1
        QDRANT --> RET_Q1
        QDRANT --> RET_Q2
        RET_Q1 --> FX_CTX
        RET_Q2 --> FX_CTX
        FX_CTX --> LLM_CHK

        LLM_CHK -->|"Yes"| LLM
        LLM --> CITE
        CITE --> RES

        LLM_CHK -->|"No or Error"| FB
        FB --> RES
        RES --> UI
    end
```

---

## 1. Production-Grade Assessment: Do We Need a Vector DB?

**Yes—for a full production-grade enterprise deployment, a Vector DB is recommended, but only as part of a *Hybrid RAG* architecture.**

### Why Current In-Memory Search Works Now vs. Why Production Needs a Vector DB
- **Current State:** With a structured SQLite `DOARecord` table and a small set of curated `GOVERNANCE_POLICY_CHUNKS`, SQL keyword scoring + in-memory TF-IDF (`PolicyVectorStore`) is fast and sufficient.
- **Production Reality:** Once the bank scales to ingest **unstructured regulatory PDFs and charters** (full CBB Rulebook volumes, Board & Committee Charters, Procurement SOPs, Audit Circulars) and needs **synonym-aware semantic search** (e.g., *"buying cloud software"* matching *"IT Vendor Procurement"*), keyword/TF-IDF alone misses relevant clauses.
- **Why *Hybrid* (Not Pure Vector):** Pure vector similarity is weak at exact Rule IDs (`#257`), banking acronyms (`BRPC`, `ICAAP`, `LCR`), strict RBAC filtering (`PUBLISHED` vs. `DRAFT`), and FX arithmetic (`BHD → USD`). Production requires **Vector Search + BM25/Keyword + Deterministic Guardrails & FX Engine** working together.

---

## 2. Recommended Vector DB (Aligned with DOA & Banking Compliance)

### Primary Recommendation: **PostgreSQL with `pgvector` (+ `tsvector` Full-Text Search)**

| Criterion | Why `pgvector` Fits GIB / CBB DOA Governance |
| :--- | :--- |
| **Transactional Consistency (ACID)** | Your DOA matrix (`DOARecord`), `ChangeRequest`, `DOAVersion`, and `User` tables are relational. Storing embeddings in the same PostgreSQL instance means when a Change Request is **Published**, its vector is updated in the **exact same database transaction**—zero stale or out-of-sync rules. |
| **Strict RBAC & Status Pre-Filtering** | Native SQL `WHERE status = 'PUBLISHED' AND function = ...` runs *before/alongside* vector similarity, guaranteeing `DRAFT` or `SUBMITTED` records can never leak to `NORMAL_USER`. |
| **Data Residency & CBB Compliance** | Self-hosted / VPC-isolated PostgreSQL keeps sensitive internal DOA matrices and CBB governance charters inside the bank's perimeter (unlike external SaaS vector clouds such as Pinecone). |
| **Built-in Hybrid Search** | Combines `pgvector` (dense cosine similarity) with PostgreSQL `tsvector` / `pg_trgm` (exact Rule ID & acronym matching) in one query. |

### Alternatives (If Using a Separate Vector Store)
- **Qdrant (Self-Hosted Docker):** Best dedicated vector DB alternative; supports native sparse + dense hybrid vectors and fast metadata payload filtering (`status`, `function`, `regulatory`).
- **ChromaDB (Embedded / Local):** Good for lightweight single-node deployments, though lacks PostgreSQL's ACID sync with relational DOA tables.
- **Pinecone (Managed SaaS):** Generally **not recommended** for CBB-regulated banking workloads unless approved for external cloud data residency.

---

## 3. Recommended Embedding Model

| Option | Model | Dimensions | Best For |
| :--- | :--- | :--- | :--- |
| **Recommended (On-Prem / Private)** | **`BAAI/bge-large-en-v1.5`** *(or `BAAI/bge-small-en-v1.5` for low-RAM CPU)* | `1024` *(or `384`)* | **Zero external data leakage** (runs locally inside backend/worker), zero per-token embedding cost, top-tier retrieval accuracy for English financial/governance text. |
| **If Bilingual (English + Arabic)** | **`BAAI/bge-m3`** | `1024` | Supports both English and Arabic regulatory circulars, plus dense + sparse retrieval in one model. |
| **Managed API Option** | **`text-embedding-3-small`** (OpenAI) | `1536` *(or `512`)* | Fastest setup with zero local GPU/CPU overhead if external OpenAI API usage is approved by InfoSec. |

---

## 4. Recommended Chunking Strategy & Chunk Size

DOA data has **two distinct document types**, so chunking must be handled differently for each:

### A. Structured DOA Matrix Rules (`DOARecord`)
- **Strategy:** **Atomic Row-Level Chunking (Do NOT split by character/token count).**
- **Typical Size:** ~**150–300 tokens** per rule.
- **What Goes Into One Chunk:**
  `DOA #<id> | Function: <function> | Category: <category> | Decision Area: <decision_area> | Authority Chain: <composite_authority> | Regulatory: <Y/N> | Comments: <comments>`
- **Why:** Splitting a single DOA rule across two chunks risks separating the `decision_area` from its `composite_authority` chain, which causes hallucinated approvers.

### B. Unstructured Policy Documents (CBB Rulebook HC, Board Charters, SOPs)
- **Strategy:** **Section-Aware Splitting first** (split by clause/article headers such as `CBB HC-1.1.1(b)` or `Board Charter §3.2`), followed by recursive token splitting for long sections.
- **Chunk Size:** **400–512 tokens**
  - Large enough to preserve complete legal conditions, exceptions, and monetary thresholds in one chunk.
  - Small enough to keep top-`k` prompt context focused and low-latency.
- **Chunk Overlap:** **50–80 tokens (~15%)**
  - Prevents losing cross-sentence conditions (e.g., *"Subject to Board approval..."* appearing at the end of one paragraph and the threshold in the next).
- **Mandatory Metadata per Chunk:**
  `source_doc`, `section_ref`, `module`, `effective_date`, `status` (`PUBLISHED`), `allowed_roles`.

---

## 5. Production-Grade Development Plan

### Phase 1: Database & Schema Upgrade (`pgvector`)
1. Provision PostgreSQL with the `pgvector` extension enabled (replacing SQLite in production).
2. Add a `knowledge_chunks` table (or `embedding VECTOR(1024)` column + `tsvector` index) with metadata columns (`source_type`, `source_id`, `status`, `function`, `regulatory`, `section_ref`).
3. Create an **HNSW** vector index (`vector_cosine_ops`) and a **GIN** index on `tsvector` for sub-50ms hybrid queries.

### Phase 2: Automated Ingestion & Sync Pipeline
1. **DOA Matrix Auto-Sync:** Hook into the `PUBLISH` workflow (`Controlled Publication`) so whenever a Change Request is published or archived, the corresponding `DOARecord` chunk is re-embedded and upserted in the same transaction.
2. **Document Ingestion Service:** Build an admin ingestion job for PDF/DOCX CBB Rulebook modules and Board Charters using section-aware chunking (**400–512 tokens**, **50–80 overlap**).

### Phase 3: Hybrid Retrieval + Re-Ranking Service
1. Implement **Hybrid Search** combining:
   - **Dense Vector Similarity** (`pgvector` cosine distance) for semantic/synonym matching.
   - **Sparse / Full-Text Search** (`tsvector` / BM25) for exact Rule IDs (`#257`), acronyms (`BRPC`, `LCR`), and CBB references.
   - **Reciprocal Rank Fusion (RRF)** to merge both ranked lists, strictly pre-filtered by `status = 'PUBLISHED'`.
2. *(Optional precision boost)* Add a lightweight cross-encoder re-ranker (`BAAI/bge-reranker-base`) to re-score top 15 candidates down to the top **5–6** chunks before passing to the LLM.

### Phase 4: Orchestration with Existing Deterministic Guardrails & FX Engine
1. Keep the existing **Steps 1–1.9** in `chatbot_service.py` in front of Hybrid RAG:
   - Read-only & ERP Guardrails + live `User` **Authorized Contact** routing
   - Deterministic **FX Parser** (`BHD`/`SAR`/`AED`/`OMR` → `USD`) and domain tier evaluation
   - Guided **New Request**, **Change Queue**, and **BRPC vs. ECC** fast-paths
2. Route open-ended/complex queries to **Step 4 (LLM)** grounded with the Hybrid RAG top-6 chunks + pre-computed FX context, and keep **Step 5** as a resilient fallback.

### Phase 5: Evaluation, Audit Logging & Governance
1. **Golden Evaluation Suite:** Automated pytest suite (25–30 test cases) measuring retrieval recall, exact citation accuracy (`[DOA #ID]`, `CBB HC-...`), FX precision, and RBAC boundary compliance.
2. **Auditability:** Log query metadata, retrieved chunk IDs, `is_guardrail_triggered`, and model latency in an audit table (without storing sensitive payloads if restricted) for 2LoD governance review.
