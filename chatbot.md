# DOA Governance Assistant Chatbot — Architecture & Test Guide

This document explains how the **DOA Governance Assistant Chatbot** works, how it integrates with the LLM, and the test cases verified against the backend.

---

## 1. RAG Architecture Plan

The UI (`ChatbotWidget.jsx`) sends user queries to `POST /chatbot/query` (`app/api/chatbot.py`), which executes `query_chatbot()` in `app/services/chatbot_service.py`.

The chatbot uses a **Hybrid RAG Architecture**—combining **zero-token deterministic handlers** (for high-precision governance rules, FX math, and interactive flows) with **grounded LLM generation** (for open-ended/dynamic questions).

```mermaid
flowchart TD
    UI["UI: ChatbotWidget.jsx"] --> API["POST /chatbot/query"]
    API --> G["Step 1: Guardrails & Authorized Contact"]
    G -->|Blocked| GR["Guardrail Reply + Live Authorized Contact"]
    G -->|Allowed| DF["Steps 1.5 - 1.9: Deterministic Flows (0 Tokens)"]
    DF -->|Matched| DR["Concise Structured Response"]
    DF -->|Not Matched| RET["Step 2: Retrieve Top 4 PUBLISHED DOA Records"]
    RET --> LLM{"Step 4: CHATBOT_USE_LLM = true & API Key?"}
    LLM -->|Yes| OAI["LLM Call (Grounded with Records + FX Context)"]
    LLM -->|No or Error| FB["Step 5: Deterministic Fallback"]
```

### Layer-by-Layer Breakdown

1. **Step 1 — Guardrails & Authorized Contact Routing (`check_guardrails`)**
   - Blocks prohibited or out-of-scope requests:
     - Database/workflow mutations (approve, reject, submit, delete, publish)
     - Confidential drafts or speculation on pending approvals
     - RBAC/credential requests
     - Live ERP transaction lookups (e.g., `invoice #4521`, `payment status`, `vendor payment`)
   - Hypothetical DOA threshold questions (e.g., *"Does a BHD 35,000 facility invoice require ManCom sign-off?"*) are **not** blocked.
   - Every guardrail reply queries the live `User` table (`resolve_authorized_contact`) and appends the right **Authorized Contact** (`SYSTEM_ADMINISTRATOR`, `GOVERNANCE_TEAM`, Finance `DEPT_OWNER`, or `DOA_ADMINISTRATOR`).

2. **Steps 1.5–1.9 — Zero-Token Deterministic Flows**
   - **1.5 Change Queue Status (`handle_change_queue_status_flow`):** Interactive status drilldown (`Submitted`, `Rejected`, `Published`).
   - **1.6 Decision Rule Explorer (`handle_decision_rule_drilldown_flow`):** Drilldown by function (`Finance`, `Risk`) and rule ID.
   - **1.7 Monetary Threshold & FX Resolver (`handle_monetary_threshold_query_flow`):**
     - `$250,000` IT vendor contract lookup (First Reviewer & Final Approver).
     - Credit write-offs demarcation (`BRPC vs. ECC`).
     - **Dynamic FX + Amount Parser (`parse_currency_amount` + `resolve_dynamic_fx_threshold`):** Extracts any amount and currency (`USD`/`$`, `BHD`/`BD`, `SAR`/`SR`, `AED`, `OMR`, `k`/`M`), converts to `USD` using `FX_TO_USD` from `app/services/rag_tools.py`, and maps it to `_DOMAIN_THRESHOLD_TIERS`.
     - Specific DOA threshold rules (`#256`, `#257`, `#258`, `#301`, `#311`, `#1004`, `#KSA-225`).
   - **1.8 Guided New Request Flow (`handle_new_request_flow`):** Queries distinct `PUBLISHED` functions from the database, offers function pills (`Finance`, `Risk`), and displays concise `Category → Approved Authority Chain` options plus a navigation button to the proposal form (`new-proposal`).
   - **1.9 Authorized Contact Follow-Up (`handle_authorized_contact_followup_flow`):** Answers *"which user is allowed to answer such question?"* using recent conversation `history` and the `User` table.

3. **Step 2 & Step 3 — Grounded Retrieval & Navigation**
   - `retrieve_relevant_records()` fetches up to **4** matching `PUBLISHED` `DOARecord` rows using stopword-filtered keywords and conversation history, returned as `sources` cards in the UI.
   - `NAVIGATION_GUIDE` attaches relevant UI action pills (`suggest_prompt` / `navigate`).

4. **Step 5 — Deterministic Fallback (`generate_fallback_response`)**
   - Runs when `CHATBOT_USE_LLM=false` or if the LLM API fails/times out.
   - Formats matched DOA rules concisely by default (Rule ID, Decision Area, Function & Category, Approval Authority Chain) and includes `Regulatory Mandated` and `Notes / Comments` only when explicitly requested.

---

## 2. LLM Integration

The LLM layer (Step 4 in `app/services/chatbot_service.py`) handles open-ended or dynamic queries that do not match Steps 1.5–1.9.

### Configuration (`app/core/config.py` & `.env`)
- **Toggle:** `CHATBOT_USE_LLM` (`true` = hybrid LLM + deterministic; `false` = 0-token deterministic testing only).
- **Primary Provider (OpenAI):** Uses `OPENAI_API_KEY` and `LLM_MODEL` / `OPENAI_MODEL` (default: `gpt-4o-mini`).
- **Secondary Fallback (Groq):** Automatically uses `GROQ_API_KEY`, `GROQ_BASE_URL` (`https://api.groq.com/openai/v1`), and `GROQ_MODEL` (`gemma2-9b-it`) if no valid OpenAI key is set.
- **Call Settings:** `timeout=3.0`, `temperature=0.2`, `max_tokens=650`.

### Prompt Grounding & Context Injection
Before calling `client.chat.completions.create(...)`, the system prompt is grounded with:
1. **Strict Read-Only Guardrails:** Prohibits mutations, private draft disclosure, RBAC changes, and ERP transaction processing.
2. **Current User Context:** `full_name`, `role`, `persona_type`, and `department`.
3. **Live Workspace Status:** Personal Change Request counts and pending queue status (when relevant).
4. **Pre-Computed FX & Threshold Context (`build_llm_fx_context`):** Supplies exact `Original Currency → USD` conversions and resolved domain tiers so the LLM never guesses currency math.
5. **Relevant Published DOA Records:** Top 4 `PUBLISHED` records retrieved in Step 2.
6. **Conversation History:** Up to the last 4 client-side turns (`role` + `content`, capped at 600 chars each).

---

## 3. Test Cases Performed

All test cases below were verified against `query_chatbot()` using the local SQLite database (`DOA---edge-cases/backend/.venv/Scripts/python.exe`):

| # | Test Query | Expected / Verified Behavior | Mode |
| :--- | :--- | :--- | :--- |
| 1 | `"I want to raise a new request"` | Prompts for function with dynamic pills (`Finance`, `Risk`) + `Open Change Proposal Form` (`new-proposal`). | Deterministic (0 tokens) |
| 2 | `"New Request: Risk"` / `"I want to raise a new request for Finance"` | Lists concise `PUBLISHED` **Category (Key/Non-Key): Authority Chain** entries for the chosen function without verbose notes. | Deterministic (0 tokens) |
| 3 | `"Who is the final approver for a $250,000 IT vendor contract in Bahrain, and who reviews it first?"` | Returns only **First Reviewer** (`Head of IT / Procurement Specialist`) and **Final Approver** (`Management Committee (ManCom)`). | Deterministic (0 tokens) |
| 4 | `"Does a BHD 35,000 facility invoice require Management Committee sign-off?"` | Not blocked by ERP guardrail; converts `BHD 35,000` → `USD 92,837.50` → **Yes** (`ManCom`). | Deterministic FX (0 tokens) |
| 5 | `"Does a BHD 100,000 facility invoice require Management Committee sign-off?"` | Converts `BHD 100,000` → `USD 265,250.00` → **No — Exceeds ManCom USD 250,000 ceiling; escalates to GCEO / ExCom**. | Deterministic FX (0 tokens) |
| 6 | `"Does a BHD 10,000 facility invoice require Management Committee sign-off?"` | Converts `BHD 10,000` → `USD 26,525.00` → **No (≤ USD 50,000)** (`GCOO / GCFO`). | Deterministic FX (0 tokens) |
| 7 | `"Who approves a $1.5M credit write-off?"` | Parses `$1.5M` → `USD 1,500,000.00` → **Board Risk Policy Committee (BRPC) → Board of Directors (BoD)**. | Deterministic FX (0 tokens) |
| 8 | `"Who approves a SAR 500,000 vendor contract?"` | Converts `SAR 500,000` → `USD 133,350.00` → **Management Committee (ManCom)**. | Deterministic FX (0 tokens) |
| 9 | `"Which credit write-offs require Board Risk Policy Committee approval vs. Executive Credit Committee?"` | Returns a 2-row comparison table (`ECC: USD 100k–$1M` vs. `BRPC → BoD: > USD 1M`) + `View Rule #311 (NPL > $10M)` pill. | Deterministic (0 tokens) |
| 10 | `"Check status of invoice #4521"` | Triggers ERP guardrail (`is_guardrail_triggered=True`) and appends `Authorized Contact: Marcus Vance — Department Owner (Finance)`. | Guardrail (0 tokens) |
| 11 | `"which user is allowed to answer such question?"` | Reads `history`; returns `Marcus Vance` / `Department Owner (Finance)` after ERP context, or `Chief Delegation Officer (DOA Admin)` / `DOA Admin` otherwise. | Deterministic (0 tokens) |
| 12 | `"funding programmes"` vs. `"funding programmes with notes"` | Default fallback omits `Notes / Comments` and `Regulatory Mandated`; adding `"with notes"` includes full details. | Fallback (0 tokens) |
| 13 | `CHATBOT_USE_LLM=true` check | Verified `settings.CHATBOT_USE_LLM` loads `True` from `.env` while Steps 1.5–1.9 continue executing with 0 LLM tokens. | Config + Hybrid |
