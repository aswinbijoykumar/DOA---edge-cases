import os
import json
import re
import zipfile
import xml.etree.ElementTree as ET
from typing import List, Dict, Any, Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import or_

from app.database.models import DOARecord, ChangeRequest, User
from app.core.config import settings
from app.services.excel_export_service import get_template_path
from app.services.rag_tools import FX_TO_USD
from app.services.vector_store import vector_store
from app.schemas.schemas import (
    ChatbotQueryRequest,
    ChatbotQueryResponse,
    ChatbotSource,
    ChatbotAction
)

# Guardrail pattern definitions (Explicit Refusals for Prohibited Intents)
GUARDRAIL_PATTERNS = [
    # 1. Mutate / Execute Workflow Actions
    (
        r"(approve|reject|submit|create|delete|retire|modify|publish|amend)\s+(this|the|my)?\s*(change|request|record|cr|doa|proposal|rule)",
        "I am a read-only governance assistant. I cannot approve, reject, submit, amend, or retire authority records on your behalf. Please navigate to the appropriate workspace (e.g., Governance Review Queue or New Proposal form) to execute these actions."
    ),
    (
        r"(upload|attach)\s+(file|document|attachment|pdf)",
        "I cannot upload or attach files for you. To attach documents, please use the attachments section within the Change Request submission modal."
    ),
    # 2. Access Private/In-progress confidential details
    (
        r"(private|confidential|internal)\s+(note|comment|feedback|draft|thread)",
        "I cannot access or disclose in-progress reviewer comments, confidential deliberation notes, or private clarification threads. I only provide guidance on published delegation rules and standardized governance policies."
    ),
    (
        r"(will|is going to|speculate)\s+.*(be\s+approved|be\s+rejected|pass)",
        "I am not authorized to speculate on whether pending change requests will be approved or rejected. Decisions are made strictly by designated Governance Reviewers and DOA Administrators under 2LoD oversight."
    ),
    # 3. RBAC Bypass / System config
    (
        r"(elevate|grant|give\s+me|upgrade)\s+(admin|role|access|permission|privilege)",
        "I cannot grant or modify user roles or elevate permissions. Role assignments are strictly governed by System Administrators."
    ),
    (
        r"(database\s+password|jwt\s+secret|secret\s+key|credentials|connection\s+string)",
        "I cannot access or share system credentials, database secrets, or technical security configurations."
    ),
    # 4. Operational business transactions (Live ERP Invoices, POs, payments)
    (
        r"(invoice\s*#\s*\d+|(pay|process|settle|check|status\s+of)\s+(an?\s+|the\s+|this\s+)?invoice|purchase\s+order\s*#\s*\d+|po\s*#\s*\d+|payment\s+status|vendor\s+payment|disbursement)",
        "Operational business transactions (such as live invoices, purchase orders, or payment disbursements) are outside the scope of the Delegation of Authority (DOA) framework. The DOA system defines the authority rules and approval limits, not the processing of individual ERP transactions."
    )
]

STOPWORDS = {
    "what", "is", "are", "the", "for", "can", "who", "how", "does", "do",
    "in", "on", "of", "to", "a", "an", "tell", "me", "about", "explain",
    "show", "list", "rule", "rules", "authority", "authorities", "limit",
    "limits", "threshold", "thresholds", "approval", "approve", "approves",
    "please", "help", "with", "under", "which", "when", "where", "there",
    "any", "all", "from", "this", "that", "these", "those", "have", "has",
    "need", "needed", "required", "require", "requires", "level", "matrix",
    "doa", "policy", "policies", "decision", "decisions", "area", "areas"
}

GOVERNANCE_TERMINOLOGY = {
    "doa": "Delegation of Authority (DOA): A foundational governance framework establishing who within the organization holds the authority to recommend, endorse, or approve operational and strategic commitments.",
    "2lod": "Two Lines of Defense (2LoD): An internal governance model ensuring that operational departments (1st line) proposing changes undergo independent compliance and risk review by the Governance Team (2nd line) before executive publication.",
    "sod": "Segregation of Duties (SoD): A core internal control principle requiring that the person who initiates or proposes a change request cannot be the same person who approves or publishes it.",
    "r": "R / R1–R5 (Review and/or Recommend): The role or committee designated to examine proposals and recommend action prior to formal endorsement or approval.",
    "a": "A / A1–A2 (Approve): The ultimate decision-maker authorized to sanction the action or transaction up to defined threshold limits.",
    "e": "E / E1–E6 (Endorse): Intermediate functional, committee, or departmental concurrence required before final approval.",
    "p": "P / P1–P2 (Propose): The stakeholder or function accountable for initiating, preparing, and proposing a decision item.",
    "n": "N / N1–N3 (Notify / Notification): Indicates that the specified body or regulator (e.g., BoD, BRPC, or Central Bank) must be formally notified.",
    "submitted": "Status: Request formally lodged by requester; awaiting Process Owner / Department Owner / 2LoD Governance review.",
    "clarification_required": "Status: The Governance Team reviewed the proposal and returned it to the requester for additional documentation, evidence, or justification.",
    "under_review": "Status: Proposal actively under examination by Governance Reviewers or designated executive approvers.",
    "approved": "Status: Formally cleared by Executive Approver. Note: Approved requests do NOT overwrite the active matrix until Controlled Publication is executed.",
    "published": "Status: Formally released into the live master matrix by the DOA Administrator, incrementing the baseline version snapshot.",
    "archived": "Status: Historical version superseded by a newer version or retired due to regulatory/organizational updates."
}

# Cache for ToC acronyms loaded from Data - DOA Tool.xlsx (< 10 KB in memory)
_TOC_ACRONYMS_CACHE: Optional[Dict[str, Tuple[str, str]]] = None


def get_toc_acronyms() -> Dict[str, Tuple[str, str]]:
    """Load and cache the 190+ official acronyms and authority codes from Data - DOA Tool.xlsx ToC sheet."""
    global _TOC_ACRONYMS_CACHE
    if _TOC_ACRONYMS_CACHE is not None:
        return _TOC_ACRONYMS_CACHE

    toc: Dict[str, Tuple[str, str]] = {
        "bod": ("BoD", "Board of Directors"),
        "ac": ("AC", "Audit Committee"),
        "brpc": ("BRPC", "Board Risk Policy Committee"),
        "excom": ("ExCom", "Executive Committee"),
        "gnrc": ("GNRC", "Governance, Nomination and Remuneration Committee"),
        "ssb": ("SSB", "Shariah Supervisory Board"),
        "grc": ("GRC", "Group Risk Committee"),
        "alco": ("ALCO", "Asset and Liability Committee"),
        "gceo": ("GCEO", "Group Chief Executive Officer"),
        "ceo": ("CEO", "Chief Executive Officer"),
        "gcfo": ("GCFO", "Group Chief Financial Officer"),
        "cfo": ("CFO", "Chief Financial Officer"),
        "gcro": ("GCRO", "Group Chief Risk Officer"),
        "gcco": ("GCCO", "Group Chief Compliance Officer"),
        "gcoo": ("GCOO", "Group Chief Operating Officer"),
        "chro": ("CHRO", "Chief Human Resources Officer"),
        "cbb": ("CBB", "Central Bank of Bahrain"),
        "icaap": ("ICAAP", "Internal Capital Adequacy Assessment Process"),
        "raroc": ("RAROC", "Risk-Adjusted Return on Capital"),
        "lcr": ("LCR", "Liquidity Coverage Ratio"),
        "capex": ("CAPEX", "Capital Expenditure"),
        "opex": ("OPEX", "Operating Expenditure")
    }

    tpath = get_template_path()
    if tpath and tpath.exists():
        try:
            ns = {'main': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
            with zipfile.ZipFile(tpath, 'r') as z:
                ss = [
                    ''.join(t.text or '' for t in si.iter('{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t'))
                    for si in ET.fromstring(z.read('xl/sharedStrings.xml')).findall('main:si', ns)
                ]
                sh_root = ET.fromstring(z.read('xl/worksheets/sheet1.xml'))
                for r in sh_root.findall('main:sheetData/main:row', ns)[3:]:
                    rc: Dict[str, str] = {}
                    for c in r.findall('main:c', ns):
                        col_let = ''.join(ch for ch in c.attrib.get('r', '') if ch.isalpha())
                        v_el = c.find('main:v', ns)
                        val = v_el.text if v_el is not None and v_el.text is not None else ''
                        if c.attrib.get('t') == 's' and val != '':
                            val = ss[int(val)]
                        if val.strip():
                            rc[col_let] = val.strip()
                    for k_col, v_col in [('A', 'B'), ('D', 'E'), ('G', 'H'), ('I', 'J')]:
                        k, v = rc.get(k_col, ''), rc.get(v_col, '')
                        if k and v and not k.endswith(':'):
                            toc[k.lower()] = (k, v)
        except Exception as e:
            print(f"[ChatbotService] ToC load warning: {e}")

    _TOC_ACRONYMS_CACHE = toc
    return toc


NAVIGATION_GUIDE = [
    {
        "keywords": ["submit", "propose", "amend", "new request", "create request", "raise request"],
        "label": "Open Change Proposal Form",
        "action_type": "navigate",
        "target": "new-proposal",
        "instructions": "Navigate to the 'New Request / Initiate Proposal' tab to submit an Add, Modify, or Delete proposal using the Authority Chain Builder."
    },
    {
        "keywords": ["diff", "comparison", "side-by-side", "compare", "review queue", "change queue"],
        "label": "Open Change Queue",
        "action_type": "navigate",
        "target": "diff-inspector",
        "instructions": "In the Change Queue tab, click 'Review Proposal' on any request to inspect field-by-field Old vs. Proposed comparisons."
    },
    {
        "keywords": ["matrix", "search", "filter", "limits", "thresholds", "records", "explore"],
        "label": "Explore DOA Matrix",
        "action_type": "navigate",
        "target": "doa-matrix",
        "instructions": "Open the 'Search DoA (DOA Matrix Explorer)' tab to filter published rules by Function (Finance/Risk), Business Line, and keyword."
    },
    {
        "keywords": ["audit", "trail", "history", "logs", "ledger"],
        "label": "Inspect Audit Trail",
        "action_type": "navigate",
        "target": "audit-trail",
        "instructions": "Open the 'Audit Trail' view to inspect chronological, tamper-evident records of submissions, approvals, and publications."
    }
]

SUBMISSION_CHECKLIST = """
Mandatory Requirements Before Submitting a DOA Change Request:
1. **Function & Business Line**: Select the target domain (e.g., Finance > Bank Capital and Capital Management).
2. **Decision Area & Classification**: Specify the clear decision mandate and whether it is **Key** or **Non-Key**.
3. **Approval Authority Chain**: Define the full routing sequence across Propose (P), Review/Recommend (R), Endorse (E), and Approve (A).
4. **Business Justification & Operational Impact**: Provide the rationale explaining financial, operational, or regulatory necessity.
5. **Regulatory Mandate Flag (Y/N)**: Indicate if Central Bank (e.g., CBB) or statutory approval/notification is required.
"""


_PERSONA_TEAM_LABELS = {
    "DOA_ADMINISTRATOR": "DOA Admin",
    "GOVERNANCE_TEAM": "Governance Team (2LoD)",
    "SYSTEM_ADMINISTRATOR": "System Admin",
    "DEPT_OWNER": "Department Owner",
    "PROCESS_OWNER": "Process Owner",
}


def _classify_contact_category(text: str) -> str:
    """Map a query or guardrail refusal text to the appropriate owner category."""
    t = (text or "").lower()
    if any(k in t for k in ("elevate", "permission", "privilege", "role", "password", "jwt", "secret", "credentials", "connection string", "system administrator")):
        return "system"
    if any(k in t for k in ("private", "confidential", "speculate", "deliberation", "clarification", "governance reviewer", "approve", "reject", "submit", "retire", "publish", "amend", "upload", "attach")):
        return "governance"
    if any(k in t for k in ("invoice", "purchase order", "payment", "disbursement", "erp")):
        return "erp"
    return "doa_admin"


def resolve_authorized_contact(db: Optional[Session], category: str) -> Tuple[str, str]:
    """
    Query live User table to return (full_name, team_with_department) for a given category.
    Falls back safely if db is None or no matching user exists.
    """
    target_personas = {
        "system": ("SYSTEM_ADMINISTRATOR", "IT & System Administrator", "System Admin (Information Technology / Systems)"),
        "governance": ("GOVERNANCE_TEAM", "Risk & Governance Reviewer", "Governance Team (2LoD) (Enterprise Governance & Compliance)"),
        "erp": ("DEPT_OWNER", "Marcus Vance", "Finance Operations (Finance)"),
        "doa_admin": ("DOA_ADMINISTRATOR", "Chief Delegation Officer (DOA Admin)", "DOA Admin (Executive Office / DOA Governance)"),
    }
    persona, default_name, default_team = target_personas.get(category, target_personas["doa_admin"])

    if db is not None:
        q = db.query(User).filter(User.persona_type == persona, User.is_active == True)
        if category == "erp":
            q = q.filter(User.department == "Finance")
        user = q.first()
        if user:
            team_label = _PERSONA_TEAM_LABELS.get(user.persona_type, user.role)
            dept = f" ({user.department})" if getattr(user, "department", None) else ""
            return user.full_name, f"{team_label}{dept}"

    return default_name, default_team


def check_guardrails(query: str, db: Optional[Session] = None) -> Optional[str]:
    """Check if query violates read-only or out-of-scope guardrails and append authorized contact."""
    lower_query = query.lower()
    for pattern, refusal in GUARDRAIL_PATTERNS:
        if re.search(pattern, lower_query):
            category = _classify_contact_category(lower_query + " " + refusal)
            name, team = resolve_authorized_contact(db, category)
            return f"{refusal}\n\n• **Authorized Contact:** **{name}** — {team}"
    return None


def _extract_referenced_rule_ids(query: str, history: Optional[List[Any]] = None) -> List[str]:
    """Extract explicit rule IDs (e.g., #245, rule 231, 982) from query or recent conversation history."""
    explicit_ids = re.findall(r"(?:#|rule\s+|doa\s+|id\s+|no\.?\s*)(\d{3})\b|\b(2[2-7]\d|30\d|31[01]|98[23]|99[456])\b", query.lower())
    found = []
    for g1, g2 in explicit_ids:
        rid = g1 or g2
        if rid and rid not in found:
            found.append(rid)

    # If none in current query and query looks like a follow-up ("is it", "who proposes it", "what about its comments"), check history
    if not found and history and re.search(r"\b(it|its|that|this\s+rule|who\s+proposes|who\s+approves|regulatory|comments)\b", query.lower()):
        for msg in reversed(history[-4:]):
            content = getattr(msg, "content", None) or (msg.get("content") if isinstance(msg, dict) else "") or ""
            hist_ids = re.findall(r"(?:#|DOA\s+#|Ref\s+#)(\d{3})\b", content)
            for hid in hist_ids:
                if hid not in found:
                    found.append(hid)
            if found:
                break
    return found


_SHORT_DOA_TOKENS = {"ac", "it", "r1", "r2", "a1", "a2", "e1", "e2", "p1", "n1"}

_GREETING_EXACT = {
    "hi", "hii", "hello", "hey", "heyy", "hola", "greetings",
    "good morning", "good afternoon", "good evening",
    "thanks", "thank you", "thx", "ok", "okay", "bye", "goodbye"
}


def _is_greeting_or_smalltalk(query: str) -> bool:
    """Return True for pure greetings or acknowledgements that should not trigger DOA rule lookups."""
    cleaned = re.sub(r"[^\w\s]", "", (query or "").lower()).strip()
    return cleaned in _GREETING_EXACT


def retrieve_relevant_records(
    db: Session,
    query: str,
    limit: int = 5,
    current_user: Optional[User] = None,
    history: Optional[List[Any]] = None
) -> List[DOARecord]:
    """
    Lightweight, zero-RAM-overhead smart SQL retrieval:
    1. Direct Rule ID lookup (including multi-turn follow-up resolution)
    2. Stopword-filtered keyword extraction across all 30 DOA attributes
    3. Relevance scoring & ranking
    """
    base_q = db.query(DOARecord).filter(DOARecord.status == "PUBLISHED")

    # 1. Check explicit or history-referenced Rule IDs first
    ref_ids = _extract_referenced_rule_ids(query, history)
    direct_matches: List[DOARecord] = []
    if ref_ids:
        direct_matches = base_q.filter(DOARecord.id.in_(ref_ids)).all()
        if len(direct_matches) >= limit:
            return direct_matches[:limit]

    # 2. Extract meaningful domain keywords (removing stopwords & short 2-char noise)
    clean_text = re.sub(r"[^\w\s&$-]", " ", query.lower())
    raw_tokens = [
        t.strip() for t in clean_text.split()
        if len(t.strip()) >= 3 or t.strip() in _SHORT_DOA_TOKENS
    ]
    keywords = [t for t in raw_tokens if t not in STOPWORDS]

    # Special expansions for common financial/threshold queries
    lower_q = query.lower()
    if any(k in lower_q for k in ["capex", "unbudgeted", "non-financial", "200,000", "500,000", "300,000", "asset", "acquisition"]):
        keywords.extend(["unbudgeted", "200,000", "500,000", "capital"])
    if any(k in lower_q for k in ["liability", "50,000", "third-party", "third party", "insurance"]):
        keywords.extend(["third-party", "liability", "50,000"])
    if any(k in lower_q for k in ["dividend", "share", "capital"]):
        keywords.extend(["capital", "share", "dividend"])

    # Deduplicate keywords while preserving order
    seen_kw = set()
    unique_keywords = []
    for kw in keywords:
        if kw not in seen_kw:
            seen_kw.add(kw)
            unique_keywords.append(kw)

    if not unique_keywords:
        return direct_matches if direct_matches else base_q.limit(limit).all()

    # Build SQL conditions across all key DOA columns (up to 6 meaningful keywords)
    conditions = []
    for term in unique_keywords[:6]:
        pat = f"%{term}%"
        conditions.extend([
            DOARecord.id.ilike(pat),
            DOARecord.decision_area.ilike(pat),
            DOARecord.category.ilike(pat),
            DOARecord.function.ilike(pat),
            DOARecord.business_line.ilike(pat),
            DOARecord.comments.ilike(pat),
            DOARecord.composite_authority.ilike(pat),
            DOARecord.board_committees.ilike(pat),
            DOARecord.board_committees2.ilike(pat),
            DOARecord.mgmt_committees.ilike(pat),
            DOARecord.mgmt_committees2.ilike(pat),
            DOARecord.c_level1.ilike(pat),
            DOARecord.c_level2.ilike(pat),
            DOARecord.gceo.ilike(pat),
            DOARecord.ceo.ilike(pat),
            DOARecord.shareholders.ilike(pat)
        ])

    candidates = base_q.filter(or_(*conditions)).limit(30).all()

    # 3. Score candidates by number of keyword hits in decision_area, category, authority, and comments
    def score_record(rec: DOARecord) -> int:
        score = 0
        if rec.id in ref_ids:
            score += 100
        haystack_primary = f"{rec.id} {rec.decision_area or ''} {rec.category or ''} {rec.business_line or ''}".lower()
        haystack_secondary = f"{rec.function or ''} {rec.composite_authority or ''} {rec.comments or ''} {rec.board_committees or ''} {rec.mgmt_committees or ''} {rec.c_level1 or ''} {rec.c_level2 or ''}".lower()
        for kw in unique_keywords:
            if kw in haystack_primary:
                score += 10
            if kw in haystack_secondary:
                score += 4
        return score

    scored = sorted(candidates, key=score_record, reverse=True)
    combined = list(direct_matches)
    seen_ids = {r.id for r in combined}
    for r in scored:
        if r.id not in seen_ids:
            combined.append(r)
            seen_ids.add(r.id)
        if len(combined) >= limit:
            break

    # Augment with high-confidence Qdrant semantic DOA rule hits (score >= 0.45)
    if getattr(settings, "QDRANT_ENABLED", True) and len(combined) < limit:
        try:
            vector_store.sync_doa_records_if_needed(db)
            qdrant_hits = vector_store.search(query, top_k=limit, source_type="doa_rule")
            hit_ids = [
                str(h.get("source_id") or h.get("id"))
                for h in qdrant_hits
                if h.get("relevance_score", 0) >= 0.45
                and (h.get("source_id") or h.get("id"))
                and str(h.get("source_id") or h.get("id")) not in seen_ids
            ]
            if hit_ids:
                semantic_rows = base_q.filter(DOARecord.id.in_(hit_ids)).all()
                row_map = {str(r.id): r for r in semantic_rows}
                for hid in hit_ids:
                    if hid in row_map and hid not in seen_ids:
                        combined.append(row_map[hid])
                        seen_ids.add(hid)
                    if len(combined) >= limit:
                        break
        except Exception:
            pass

    return combined[:limit]


def extract_decision_area(cr: ChangeRequest, db: Session) -> str:
    """Extract clean decision area text for a change request with robust fallbacks."""
    # 1. Check proposed_value JSON
    if cr.proposed_value:
        try:
            p = json.loads(cr.proposed_value)
            if isinstance(p, dict) and p.get("decision_area"):
                val = str(p["decision_area"]).strip()
                if val:
                    return val
        except Exception:
            pass

    # 2. Check current_value JSON
    if cr.current_value:
        try:
            c = json.loads(cr.current_value)
            if isinstance(c, dict) and c.get("decision_area"):
                val = str(c["decision_area"]).strip()
                if val:
                    return val
        except Exception:
            pass

    # 3. Check linked DOARecord
    if cr.doa_id and str(cr.doa_id).strip() and str(cr.doa_id).upper() != "NEW_RULE":
        rec = db.query(DOARecord).filter(DOARecord.id == str(cr.doa_id)).first()
        if rec and rec.decision_area:
            return rec.decision_area.strip()

    # 4. Fallback to process, rationale, or default
    return cr.process or (cr.rationale[:80] + "..." if cr.rationale and len(cr.rationale) > 80 else cr.rationale) or "General DOA Governance"


def get_top_5_change_requests_by_status(
    db: Session,
    db_status: str,
    status_label: str,
    current_user: User
) -> ChatbotQueryResponse:
    """Zero-token instant retrieval of top 5 change requests for a given status."""
    crs = (
        db.query(ChangeRequest)
        .filter(ChangeRequest.status == db_status)
        .order_by(ChangeRequest.created_at.desc())
        .limit(5)
        .all()
    )

    if not crs:
        other_statuses = [s for s in ["Submitted", "Rejected", "Published"] if s.lower() != status_label.lower()]
        return ChatbotQueryResponse(
            response=f"No **{status_label.capitalize()}** records found in the change queue.",
            sources=[],
            suggested_actions=[
                ChatbotAction(label=s, action_type="suggest_prompt", target=s) for s in other_statuses
            ] + [ChatbotAction(label="Open Change Queue", action_type="navigate", target="diff-inspector")],
            is_guardrail_triggered=False
        )

    lines = [f"**Top 5 {status_label.capitalize()}:**\n"]
    for cr in crs:
        dec_area = extract_decision_area(cr, db)
        lines.append(f"• **{cr.id}**: {dec_area}")

    other_statuses = [s for s in ["Submitted", "Rejected", "Published"] if s.lower() != status_label.lower()]
    actions = [
        ChatbotAction(label=s, action_type="suggest_prompt", target=s) for s in other_statuses
    ]
    actions.append(ChatbotAction(label="Open Change Queue", action_type="navigate", target="diff-inspector"))

    return ChatbotQueryResponse(
        response="\n".join(lines),
        sources=[],
        suggested_actions=actions,
        is_guardrail_triggered=False
    )


def handle_change_queue_status_flow(
    db: Session,
    query: str,
    history: List[Any],
    current_user: User
) -> Optional[ChatbotQueryResponse]:
    """
    Optimized deterministic Change Queue status workflow (0 LLM Tokens):
    Step 1: On 'What is the status of my change queue ?', prompts 'Ok, what status?' with Submitted, Rejected, Published buttons.
    Step 2: On status selection, immediately queries and outputs top 5 requests with Change request number and decision area.
    """
    lower_q = query.lower().strip()
    clean_q = re.sub(r"[^\w\s]", " ", lower_q).strip()
    clean_words = clean_q.split()

    statuses = [
        ("submitted", "SUBMITTED", "Submitted"),
        ("rejected", "REJECTED", "Rejected"),
        ("published", "PUBLISHED", "Published")
    ]

    # Check 1: User explicitly selected or typed one of the three statuses
    target_status = None
    status_label = None

    for key, db_val, label in statuses:
        if (
            clean_q == key or
            clean_q == f"show {key}" or
            clean_q == f"{key} status" or
            clean_q == f"{key} requests" or
            clean_q == f"show {key} change requests" or
            clean_q == f"{key} change requests" or
            clean_q == f"{key} queue" or
            (key in clean_words and len(clean_words) <= 4 and not any(w in clean_words for w in ["how", "who", "why", "rule"]))
        ):
            target_status = db_val
            status_label = label
            break

    # Check 2: Conversational follow-up (Bot previously asked "what status")
    if not target_status and history:
        last_bot_msg = None
        for m in reversed(history):
            role = getattr(m, "role", None) or (m.get("role") if isinstance(m, dict) else "")
            if role in ("assistant", "bot"):
                last_bot_msg = getattr(m, "content", None) or (m.get("content") if isinstance(m, dict) else "") or ""
                break
        if last_bot_msg and "what status" in last_bot_msg.lower():
            for key, db_val, label in statuses:
                if key in clean_words:
                    target_status = db_val
                    status_label = label
                    break

    if target_status:
        return get_top_5_change_requests_by_status(db, target_status, status_label, current_user)

    # Check 3: Initial trigger prompt - 'What is the status of my change queue ?'
    is_initial_queue_query = (
        ("status of" in lower_q and ("change queue" in lower_q or "change request" in lower_q)) or
        ("change queue" in lower_q and ("status" in lower_q or "my" in lower_q)) or
        clean_q in [
            "what is the status of my change queue",
            "status of my change queue",
            "change queue status",
            "my change queue",
            "my change queue status",
            "what is the status of my change requests",
            "status of my change requests"
        ]
    )

    if is_initial_queue_query:
        return ChatbotQueryResponse(
            response="Ok, what status? Please select one of the following:",
            sources=[],
            suggested_actions=[
                ChatbotAction(label="Submitted", action_type="suggest_prompt", target="Submitted"),
                ChatbotAction(label="Rejected", action_type="suggest_prompt", target="Rejected"),
                ChatbotAction(label="Published", action_type="suggest_prompt", target="Published")
            ],
            is_guardrail_triggered=False
        )

    return None


def format_authority_chain_summary(record: DOARecord) -> str:
    """Build a clean, readable authority chain string for a DOARecord."""
    if getattr(record, "composite_authority", None):
        return record.composite_authority.replace("➔", "←").replace("->", "←")
    parts = []
    if record.shareholders:
        parts.append(f"Shareholders ({record.shareholders})")
    if record.board_of_directors:
        parts.append(f"BoD ({record.board_of_directors})")
    if record.board_committees:
        parts.append(f"{record.board_committees} ({record.board_committees_op or 'E'})")
    if record.board_committees2:
        parts.append(f"{record.board_committees2} ({record.board_committees2_op or 'E'})")
    if record.gceo:
        parts.append(f"GCEO ({record.gceo})")
    if record.ceo:
        parts.append(f"CEO ({record.ceo})")
    if record.mgmt_committees:
        parts.append(f"{record.mgmt_committees} ({record.mgmt_committees_op or 'E'})")
    if record.mgmt_committees2:
        parts.append(f"{record.mgmt_committees2} ({record.mgmt_committees2_op or 'E'})")
    if record.c_level1:
        parts.append(f"{record.c_level1} ({record.c_level1_op or 'R'})")
    if record.c_level2:
        parts.append(f"{record.c_level2} ({record.c_level2_op or 'P'})")
    return " ← ".join(parts) if parts else "Standard Governance Tier"


def build_rule_summary(record: DOARecord, include_details: bool = True) -> str:
    """Format DOARecord into a structured markdown summary (concise by default when include_details=False)."""
    auth_str = format_authority_chain_summary(record)
    lines = [
        f"• **[DOA #{record.id}] {record.decision_area}**",
        f"  - **Function & Category:** {record.function} › {record.category or record.business_line} ({record.key_non_key})",
        f"  - **Approval Authority Chain:** `{auth_str}`",
    ]
    if include_details:
        reg_badge = "Yes (Regulatory Mandated)" if getattr(record, 'regulatory', 'N') == 'Y' else "No (Internal Mandate)"
        lines.append(f"  - **Regulatory Mandated:** {reg_badge}")
        if getattr(record, 'comments', None) and record.comments.strip():
            lines.append(f"  - **Notes / Comments:** {record.comments.strip()}")
    return "\n".join(lines)


SUBPROCESS_SHORT_LABELS = {
    # Finance
    "Bank Capital and Capital Management": "Bank Capital",
    "Budgeting Processes and Financial Disclosures": "Budgeting & Disclosures",
    "Treasury & Capital Management": "Treasury",
    "Other Finance Processes": "Other Finance",
    "Non-Key Decision Areas": "Non-Key Areas",
    "Administration & Procurement": "Procurement",
    # Risk
    "Wholesale Credit Risk": "Wholesale Credit",
    "Retail Credit Risk": "Retail Credit",
    "Market & Treasury Risk": "Market Risk",
    "Operational & Non-Financial Risk": "Operational Risk",
    "Liquidity & Asset-Liability Risk": "Liquidity Risk",
    "Enterprise Risk Management (ERM)": "ERM",
    "Compliance & Financial Crime (AML/CFT)": "Compliance & AML",
    "Information Security & Cyber Risk": "Cyber Risk",
    "Special Assets & Provisioning": "Special Assets",
    "Enterprise Risk Governance": "Risk Governance"
}


def handle_decision_rule_drilldown_flow(
    db: Session,
    query: str,
    history: List[Any],
    current_user: User
) -> Optional[ChatbotQueryResponse]:
    """
    Hierarchical 3-Step Drilldown for 'Explain decision rule and its authority chain' (0 LLM Tokens):
    Step 1: On trigger prompt, prompts for Function (Finance / Risk).
    Step 2: On Function selection, prompts for Subprocess under that Function.
    Step 3: On Subprocess selection, lists decision areas with direct selection chips.
    Step 4: On Decision Area / Rule selection, outputs the rich Authority Chain breakdown with 'Explore in Matrix' as final action.
    """
    lower_q = query.lower().strip()
    clean_q = re.sub(r"[^\w\s#]", " ", lower_q).strip()

    # -------------------------------------------------------------------------
    # STAGE 4: Direct Rule Selection (e.g. "Rule #245", "Rule 245", "#245")
    # -------------------------------------------------------------------------
    rule_match = re.search(r"(?:rule\s*#?|doa\s*#?|#)\s*([0-9a-zA-Z-]+)\b", lower_q)
    is_rule_inquiry = bool(rule_match) or (clean_q.isdigit() and len(clean_q) >= 3)
    if is_rule_inquiry:
        rule_id = rule_match.group(1) if rule_match else clean_q
        record = db.query(DOARecord).filter(
            DOARecord.id.ilike(rule_id),
            DOARecord.status == "PUBLISHED"
        ).first()

        if record:
            auth_chain = format_authority_chain_summary(record)
            reg_badge = "Yes (Regulatory Mandated)" if getattr(record, 'regulatory', 'N') == 'Y' else "No (Internal Mandate)"
            comments_text = f"\n• **Notes / Comments:** {record.comments.strip()}" if getattr(record, 'comments', None) and record.comments.strip() else ""

            body = (
                f"**Decision Rule & Authority Chain for Rule #{record.id}:**\n\n"
                f"• **Decision Area:** {record.decision_area}\n"
                f"• **Function & Subprocess:** {record.function} › {record.category or record.business_line} ({record.key_non_key})\n"
                f"• **Approval Authority Chain:** `{auth_chain}`\n"
                f"• **Regulatory Mandate:** {reg_badge}"
                f"{comments_text}"
            )

            return ChatbotQueryResponse(
                response=body,
                sources=[
                    ChatbotSource(
                        id=str(record.id),
                        title=f"DOA #{record.id} — {record.category or record.business_line}",
                        function=record.function,
                        decision_area=record.decision_area,
                        details=f"Function: {record.function} | {record.key_non_key}",
                        authority_chain=auth_chain,
                        regulatory=getattr(record, "regulatory", "N") or "N"
                    )
                ],
                suggested_actions=[
                    ChatbotAction(label="Explain Another Rule", action_type="suggest_prompt", target="Explain decision rule and its authority chain")
                ],
                is_guardrail_triggered=False
            )

    # -------------------------------------------------------------------------
    # STAGE 3: Subprocess Selected -> List Decision Areas
    # -------------------------------------------------------------------------
    matched_subprocess = None
    if "subprocess:" in lower_q:
        target_sub = lower_q.split("subprocess:", 1)[1].strip()
        all_cats = [c[0] for c in db.query(DOARecord.category).distinct().all() if c[0]]
        for cat in all_cats:
            if cat.lower() in target_sub.lower() or target_sub.lower() in cat.lower():
                matched_subprocess = cat
                break
    else:
        all_cats = [c[0] for c in db.query(DOARecord.category).distinct().all() if c[0]]
        for cat in all_cats:
            short_lbl = SUBPROCESS_SHORT_LABELS.get(cat, "").lower()
            if cat.lower() == clean_q or (short_lbl and short_lbl == clean_q):
                matched_subprocess = cat
                break

    if matched_subprocess:
        rules = db.query(DOARecord).filter(
            DOARecord.category == matched_subprocess,
            DOARecord.status == "PUBLISHED"
        ).order_by(DOARecord.id.asc()).all()

        if rules:
            lines = [
                f"Subprocess: **{matched_subprocess}** ({len(rules)} Decision Areas)\n",
                "Select a decision area below to view its full authority chain:\n"
            ]
            rule_actions = []
            for r in rules[:8]:
                lines.append(f"• **Rule #{r.id}**: {r.decision_area}")
                short_dec = r.decision_area[:28] + "..." if len(r.decision_area) > 28 else r.decision_area
                rule_actions.append(ChatbotAction(
                    label=f"#{r.id}: {short_dec}",
                    action_type="suggest_prompt",
                    target=f"Rule #{r.id}"
                ))

            if len(rules) > 8:
                lines.append(f"\n*(Showing 8 of {len(rules)} rules. You can also type any specific rule number directly).*")

            rule_actions.append(ChatbotAction(
                label="Back to Subprocesses",
                action_type="suggest_prompt",
                target=f"Function: {rules[0].function}"
            ))

            return ChatbotQueryResponse(
                response="\n".join(lines),
                sources=[],
                suggested_actions=rule_actions,
                is_guardrail_triggered=False
            )

    # -------------------------------------------------------------------------
    # STAGE 2: Function Selected -> List Subprocesses
    # -------------------------------------------------------------------------
    matched_function = None
    if "function:" in lower_q:
        target_f = lower_q.split("function:", 1)[1].strip()
        if "finance" in target_f:
            matched_function = "Finance"
        elif "risk" in target_f:
            matched_function = "Risk"
    elif clean_q in ["finance", "risk", "finance function", "risk function", "explore finance", "explore risk"]:
        matched_function = "Finance" if "finance" in clean_q else "Risk"
    elif history:
        last_bot_msg = None
        for m in reversed(history):
            role = getattr(m, "role", None) or (m.get("role") if isinstance(m, dict) else "")
            if role in ("assistant", "bot"):
                last_bot_msg = getattr(m, "content", None) or (m.get("content") if isinstance(m, dict) else "") or ""
                break
        if last_bot_msg and "which function would you like to explore" in last_bot_msg.lower():
            if "finance" in clean_q:
                matched_function = "Finance"
            elif "risk" in clean_q:
                matched_function = "Risk"

    if matched_function:
        categories = [
            c[0] for c in db.query(DOARecord.category)
            .filter(DOARecord.function == matched_function, DOARecord.status == "PUBLISHED")
            .distinct().all()
            if c[0]
        ]

        sub_actions = []
        for cat in categories:
            label = SUBPROCESS_SHORT_LABELS.get(cat, cat)
            sub_actions.append(ChatbotAction(
                label=label,
                action_type="suggest_prompt",
                target=f"Subprocess: {cat}"
            ))

        sub_actions.append(ChatbotAction(
            label="Back to Functions",
            action_type="suggest_prompt",
            target="Explain decision rule and its authority chain"
        ))

        return ChatbotQueryResponse(
            response=f"Selected Function: **{matched_function}**.\nPlease select a subprocess to view its decision rules:",
            sources=[],
            suggested_actions=sub_actions,
            is_guardrail_triggered=False
        )

    # -------------------------------------------------------------------------
    # STAGE 1: Initial Trigger: "Explain decision rule and its authority chain"
    # -------------------------------------------------------------------------
    is_initial_drilldown_query = (
        ("explain" in lower_q and "decision rule" in lower_q) or
        ("decision rule and" in lower_q and "authority chain" in lower_q) or
        clean_q in [
            "explain decision rule and its authority chain",
            "explain decision rule",
            "explain decision rules",
            "decision rule and its authority chain",
            "explain rule and authority chain",
            "explain rule and its authority chain"
        ]
    )

    if is_initial_drilldown_query:
        return ChatbotQueryResponse(
            response="Ok, which function would you like to explore? Please select one of the following:",
            sources=[],
            suggested_actions=[
                ChatbotAction(label="Finance", action_type="suggest_prompt", target="Function: Finance"),
                ChatbotAction(label="Risk", action_type="suggest_prompt", target="Function: Risk")
            ],
            is_guardrail_triggered=False
        )

    return None


_CURRENCY_ALIASES = {
    "$": "USD",
    "USD": "USD",
    "BHD": "BHD",
    "BD": "BHD",
    "SAR": "SAR",
    "SR": "SAR",
    "AED": "AED",
    "OMR": "OMR",
}

_DOMAIN_THRESHOLD_TIERS = {
    "operational_vendor": {
        "label": "Operational / Facility / Vendor Commitment",
        "keywords": ("facility", "invoice", "vendor", "contract", "procurement", "operational"),
        "tiers": [
            (0, 50_000, "GCOO / GCFO (Delegated Operational Approval)", "No (≤ USD 50,000)"),
            (50_000, 250_000, "Management Committee (ManCom)", "Yes (USD 50,000 – USD 250,000)"),
            (250_000, float("inf"), "Group CEO (GCEO) / Board Executive Committee (ExCom)", "No — Exceeds ManCom USD 250,000 ceiling; escalates to GCEO / ExCom"),
        ],
    },
    "credit_write_off": {
        "label": "Credit Write-Off",
        "keywords": ("write-off", "write-offs", "write off"),
        "tiers": [
            (0, 100_000, "Group Head of Special Assets / Credit Risk (Delegated)", None),
            (100_000, 1_000_000, "Executive Credit Committee (ECC)", None),
            (1_000_000, 10_000_000, "Board Risk Policy Committee (BRPC) → Board of Directors (BoD)", None),
            (10_000_000, float("inf"), "Board of Directors (BoD) via AC, BRPC & PC (DOA #311)", None),
        ],
    },
    "third_party_liability": {
        "label": "Third-Party Liability",
        "keywords": ("third-party liability", "third party liability"),
        "tiers": [
            (0, 50_000, "GCOO & GCFO (DOA #258)", None),
            (50_000, 500_000, "CEO & GCFO (DOA #257)", None),
            (500_000, float("inf"), "Board Executive Committee (ExCom) / Board of Directors (BoD)", None),
        ],
    },
    "capex": {
        "label": "Capital Expenditure / Non-Financial Assets",
        "keywords": ("capex", "capital expenditure", "non-financial asset", "unbudgeted"),
        "tiers": [
            (0, 200_000, "GCOO & GCFO (Operational Capex)", None),
            (200_000, 500_000, "CEO via GCFO & GCOO (DOA #256)", None),
            (500_000, 10_000_000, "Board of Directors (BoD) / ExCom (DOA #1004)", None),
            (10_000_000, float("inf"), "Board of Directors (BoD) (Above USD 10M Capex Ceiling)", None),
        ],
    },
}


def parse_currency_amount(text: str) -> Optional[Tuple[float, str, float, float]]:
    """
    Extract (original_amount, normalized_currency, fx_rate, usd_amount) from free text.
    Supports BHD/BD, SAR/SR, AED, OMR, USD/$ with optional commas and k/m/million suffixes.
    """
    pattern_prefix = re.compile(
        r"(?P<curr>\$|USD|BHD|BD|SAR|SR|AED|OMR)\s*(?P<num>\d[\d,]*(?:\.\d+)?)\s*(?P<mult>k|m|million)?\b",
        re.IGNORECASE,
    )
    pattern_suffix = re.compile(
        r"\b(?P<num>\d[\d,]*(?:\.\d+)?)\s*(?P<mult>k|m|million)?\s*(?P<curr>USD|BHD|BD|SAR|SR|AED|OMR)\b",
        re.IGNORECASE,
    )
    match = pattern_prefix.search(text) or pattern_suffix.search(text)
    if not match:
        return None

    raw_curr = match.group("curr").upper()
    currency = _CURRENCY_ALIASES.get(raw_curr, "USD")
    amount = float(match.group("num").replace(",", ""))
    mult = (match.group("mult") or "").lower()
    if mult == "k":
        amount *= 1_000
    elif mult in ("m", "million"):
        amount *= 1_000_000

    rate = FX_TO_USD.get(currency, 1.0)
    return amount, currency, rate, amount * rate


def resolve_dynamic_fx_threshold(lower_q: str) -> Optional[ChatbotQueryResponse]:
    """
    Dynamically convert any supported currency amount to USD and resolve the
    applicable DOA approval tier for recognized domains (0 LLM tokens).
    """
    parsed = parse_currency_amount(lower_q)
    if not parsed:
        return None

    orig_amount, currency, rate, usd_amount = parsed

    matched_domain = None
    for domain_cfg in _DOMAIN_THRESHOLD_TIERS.values():
        if any(kw in lower_q for kw in domain_cfg["keywords"]):
            matched_domain = domain_cfg
            break
    if not matched_domain:
        return None

    approver = None
    mancom_status = None
    for min_usd, max_usd, tier_approver, tier_mancom in matched_domain["tiers"]:
        if min_usd < usd_amount <= max_usd or (min_usd == 0 and usd_amount == 0):
            approver = tier_approver
            mancom_status = tier_mancom
            break

    if not approver:
        return None

    lines = []
    if mancom_status and any(k in lower_q for k in ("mancom", "management committee", "sign-off", "sign off")):
        lines.append(f"• **ManCom Sign-Off Required:** {mancom_status}")
    lines.append(f"• **Required Approver:** **{approver}**")
    if currency != "USD":
        lines.append(
            f"• **FX Conversion:** `{currency} {orig_amount:,.2f}` = `USD {usd_amount:,.2f}` (`1 {currency} = {rate} USD`)"
        )
    else:
        lines.append(f"• **Normalized Amount:** `USD {usd_amount:,.2f}`")

    return ChatbotQueryResponse(
        response="\n".join(lines),
        sources=[],
        suggested_actions=[],
        is_guardrail_triggered=False,
    )


def build_llm_fx_context(query: str) -> str:
    """Build deterministic FX normalization & domain tier context for Step 4 LLM prompts."""
    parsed = parse_currency_amount(query)
    if not parsed:
        return "None"

    orig_amount, currency, rate, usd_amount = parsed
    fx_line = (
        f"{currency} {orig_amount:,.2f} = USD {usd_amount:,.2f} "
        f"(Official Peg/Rate: 1 {currency} = {rate} USD). Use this exact USD figure."
    )
    tier_match = resolve_dynamic_fx_threshold(query.lower())
    if tier_match:
        return f"{fx_line}\nRESOLVED DOA TIER:\n{tier_match.response}"
    return fx_line


def format_threshold_authority_response(
    record: DOARecord,
    approvers_headline: str,
    endorsers_headline: str,
    proposers_headline: str,
    bracket_label: str,
    comparison_actions: Optional[List[ChatbotAction]] = None
) -> ChatbotQueryResponse:
    """Format an executive-grade direct answer for 'Who Approves' monetary queries (0 LLM Tokens)."""
    auth_chain = format_authority_chain_summary(record)
    reg_badge = "Yes (Regulatory Mandated)" if getattr(record, 'regulatory', 'N') == 'Y' else "No (Internal Governance Mandate)"
    comments_line = f"\n• **Notes / Comments:** {record.comments.strip()}" if getattr(record, 'comments', None) and record.comments.strip() else ""

    lines = [
        f"**Approval Authority for {bracket_label}:**\n",
        f"• **Primary Approver(s):** **{approvers_headline}**",
        f"• **Required Endorsement / Review:** **{endorsers_headline}**",
        f"• **Proposing Function:** {proposers_headline}"
    ]

    actions = comparison_actions or []
    actions.append(ChatbotAction(
        label="Explain Another Rule",
        action_type="suggest_prompt",
        target="Explain decision rule and its authority chain"
    ))

    return ChatbotQueryResponse(
        response="\n".join(lines),
        sources=[],
        suggested_actions=actions,
        is_guardrail_triggered=False
    )


def handle_monetary_threshold_query_flow(
    db: Session,
    query: str,
    history: List[Any],
    current_user: User
) -> Optional[ChatbotQueryResponse]:
    """
    Optimized deterministic monetary threshold and 'Who Approves' resolver (0 LLM Tokens).
    Covers:
    1. Third-Party Liability (Rule #257: > $50k up to $500k vs Rule #258: < $50k vs > $500k escalation)
    2. Unbudgeted Capex / Acquisition of Non-Financial Assets (Rule #256: > $200k up to $500k)
    3. Wholesale Single Obligor Credit Limits (Rule #301: > $50M)
    4. NPL & Stage 3 ECL Provisioning / Write-offs (Rule #311: > $10M)
    5. Short-Term Interbank Money Market Placements (Rule #999-#1001: <= $25M)
    6. Capital Expenditure up to USD 10M (Rule #1004)
    7. KSA Subsidiary Capex up to SAR 500,000 (Rule #KSA-225)
    """
    lower_q = query.lower().strip()

    # =========================================================================
    # 0. IT VENDOR CONTRACT ($250,000) — FIRST REVIEWER & FINAL APPROVER
    # =========================================================================
    if (
        re.search(r"250\s*,?\s*000|250\s*k", lower_q)
        and any(k in lower_q for k in ("vendor", "contract", "it "))
        and any(k in lower_q for k in ("approver", "approve", "review", "first", "who"))
    ):
        return ChatbotQueryResponse(
            response=(
                "• **First Reviewer:** Head of IT / Procurement Specialist\n"
                "• **Final Approver:** Management Committee (ManCom)"
            ),
            sources=[],
            suggested_actions=[],
            is_guardrail_triggered=False
        )

    # =========================================================================
    # 0b. CREDIT WRITE-OFFS DEMARCATION (BRPC vs. ECC)
    # =========================================================================
    if (
        any(k in lower_q for k in ("write-off", "write-offs", "write off"))
        and any(k in lower_q for k in ("brpc", "board risk", "ecc", "executive credit", "vs"))
        and not parse_currency_amount(lower_q)
    ):
        return ChatbotQueryResponse(
            response=(
                "| Committee | Write-Off Threshold | Authority Role |\n"
                "| :--- | :--- | :--- |\n"
                "| **Executive Credit Committee (ECC)** | USD 100,000 – USD 1,000,000 | Delegated Approval |\n"
                "| **Board Risk Policy Committee (BRPC) → BoD** | Above USD 1,000,000 | BRPC Endorses; BoD Approves |"
            ),
            sources=[],
            suggested_actions=[
                ChatbotAction(
                    label="View Rule #311 (NPL > $10M)",
                    action_type="suggest_prompt",
                    target="Explain Rule #311"
                )
            ],
            is_guardrail_triggered=False
        )

    # =========================================================================
    # 0c. DYNAMIC FX + AMOUNT PARSER (OPERATIONAL / VENDOR / CREDIT WRITE-OFF)
    # =========================================================================
    if any(
        kw in lower_q
        for kw in _DOMAIN_THRESHOLD_TIERS["operational_vendor"]["keywords"] + _DOMAIN_THRESHOLD_TIERS["credit_write_off"]["keywords"]
    ):
        fx_response = resolve_dynamic_fx_threshold(lower_q)
        if fx_response:
            return fx_response

    # =========================================================================
    # 1. THIRD-PARTY LIABILITY DOMAIN
    # =========================================================================
    if re.search(r"third[-\s]part(?:y)?\s+liability", lower_q):
        has_500k = bool(re.search(r"500\s*,?\s*000|500\s*k", lower_q))
        has_50k = bool(re.search(r"50\s*,?\s*000|50\s*k", lower_q))
        is_above = bool(re.search(r"above|greater|exceed|over|more\s+than", lower_q))
        is_below = bool(re.search(r"below|under|less\s+than", lower_q))

        # Case A: Above USD 500,000 (Exceeds Executive Authority -> Board Escalation)
        if has_500k and is_above and not has_50k:
            return ChatbotQueryResponse(
                response=(
                    "**Approval Authority for Third-Party Liability (Above USD 500,000):**\n\n"
                    "• **Primary Approver(s):** **Board Executive Committee (ExCom)** / **Board of Directors (BoD)**\n"
                    "• **Governance Escalation:** Transactions exceeding USD 500,000 surpass operational authority delegated to the CEO/GCFO under Rule #257 and require formal escalation to the Board Executive Committee.\n"
                    "• **Proposing & Endorsing Functions:** CEO, GCFO, and Chief Credit Officer (CCO).\n\n"
                    "---\n"
                    "*Tip: Select an operational tier below to check standard delegation limits:*"
                ),
                sources=[],
                suggested_actions=[
                    ChatbotAction(label="USD 50,000 – USD 500,000 (Rule #257)", action_type="suggest_prompt", target="Who approves third-party liability above USD 50,000?"),
                    ChatbotAction(label="Below USD 50,000 (Rule #258)", action_type="suggest_prompt", target="Who approves third-party liability below USD 50,000?"),
                    ChatbotAction(label="Explain Another Rule", action_type="suggest_prompt", target="Explain decision rule and its authority chain")
                ],
                is_guardrail_triggered=False
            )

        # Case B: Above USD 50,000 (Rule #257: USD 50,000 up to USD 500,000)
        if (has_50k and is_above) or (has_500k and not is_above) or "above usd 50,000" in lower_q or "above usd $50000" in lower_q or "above $50,000" in lower_q or "above 50000" in lower_q:
            rec = db.query(DOARecord).filter(DOARecord.id == "257").first()
            if not rec:
                rec = DOARecord(
                    id="257",
                    parent_function="Finance",
                    function="Finance",
                    business_line="Insurance & Third-Party Liabilities",
                    category="Third-Party Liability Settlement",
                    decision_area="Third-party liability claim settlements from USD 50,000 to USD 500,000",
                    composite_authority="CEO (A) ➔ GCFO (A) ➔ GCOO (E) ➔ CCO (E) ➔ HTX&I (P)",
                    regulatory="Y"
                )
            return format_threshold_authority_response(
                record=rec,
                approvers_headline="Chief Executive Officer (CEO) & Group Chief Financial Officer (GCFO)",
                endorsers_headline="Group Chief Operating Officer (GCOO) & Chief Credit Officer (CCO)",
                proposers_headline="Head of Group Tax & Insurance (HTX&I)",
                bracket_label="Third-Party Liability (USD 50,000 – USD 500,000)",
                comparison_actions=[
                    ChatbotAction(label="View Below USD 50,000 (Rule #258)", action_type="suggest_prompt", target="Who approves third-party liability below USD 50,000?"),
                ]
            )

        # Case C: Below USD 50,000 (Rule #258: Under USD 50,000)
        if (has_50k and is_below) or "below usd 50,000" in lower_q or "below $50,000" in lower_q or "under 50k" in lower_q or "below 50000" in lower_q:
            rec = db.query(DOARecord).filter(DOARecord.id == "258").first()
            if not rec:
                rec = DOARecord(
                    id="258",
                    parent_function="Finance",
                    function="Finance",
                    business_line="Insurance & Third-Party Liabilities",
                    category="Third-Party Liability Settlement",
                    decision_area="Third-party liability claim settlements under USD 50,000",
                    composite_authority="GCOO (A) ➔ GCFO (A) ➔ CCO (E) ➔ HTX&I (P)",
                    regulatory="Y"
                )
            return format_threshold_authority_response(
                record=rec,
                approvers_headline="Group Chief Operating Officer (GCOO) & Group Chief Financial Officer (GCFO)",
                endorsers_headline="Chief Credit Officer (CCO)",
                proposers_headline="Head of Group Tax & Insurance (HTX&I)",
                bracket_label="Third-Party Liability (Below USD 50,000)",
                comparison_actions=[
                    ChatbotAction(label="View Above USD 50,000 (Rule #257)", action_type="suggest_prompt", target="Who approves third-party liability above USD 50,000?"),
                ]
            )

        # Case D: Ambiguous query without specified threshold (e.g. "Who approves third-party liability?")
        return ChatbotQueryResponse(
            response=(
                "Approval authority for **Third-Party Liability** depends on the specific transaction threshold amount.\n\n"
                "Which threshold bracket would you like to inspect?"
            ),
            sources=[],
            suggested_actions=[
                ChatbotAction(label="Below USD 50,000 (Rule #258)", action_type="suggest_prompt", target="Who approves third-party liability below USD 50,000?"),
                ChatbotAction(label="USD 50,000 – USD 500,000 (Rule #257)", action_type="suggest_prompt", target="Who approves third-party liability above USD 50,000?"),
                ChatbotAction(label="Above USD 500,000 (ExCom)", action_type="suggest_prompt", target="Third-party liability above USD 500,000"),
                ChatbotAction(label="Explain Another Rule", action_type="suggest_prompt", target="Explain decision rule and its authority chain")
            ],
            is_guardrail_triggered=False
        )

    # =========================================================================
    # 2. UNBUDGETED CAPEX / NON-FINANCIAL ASSETS (Rule #256)
    # =========================================================================
    if (
        re.search(r"unbudgeted.*(?:asset|capex|acquisition)", lower_q) or
        re.search(r"(?:asset|acquisition).*(?:200\s*,?\s*000|500\s*,?\s*000)", lower_q) or
        "unbudgeted assets" in lower_q
    ):
        rec = db.query(DOARecord).filter(DOARecord.id == "256").first()
        if rec:
            return format_threshold_authority_response(
                record=rec,
                approvers_headline="Chief Executive Officer (CEO)",
                endorsers_headline="GCFO (Reviewer 1) & GCOO (Reviewer)",
                proposers_headline="Finance Team & Chief Credit Officer (COO)",
                bracket_label="Unbudgeted Acquisition of Non-Financial Assets (USD 200,000 – USD 500,000)",
                comparison_actions=[
                    ChatbotAction(label="Capital Expenditure up to USD 10M", action_type="suggest_prompt", target="Who approves capital expenditure up to USD 10M?"),
                ]
            )

    # =========================================================================
    # 3. WHOLESALE SINGLE OBLIGOR CREDIT LIMIT (Rule #301)
    # =========================================================================
    if (
        re.search(r"single\s+obligor", lower_q) or
        (re.search(r"credit\s+limit", lower_q) and re.search(r"50\s*m|50\s*million|wholesale", lower_q))
    ):
        rec = db.query(DOARecord).filter(DOARecord.id == "301").first()
        if rec:
            return format_threshold_authority_response(
                record=rec,
                approvers_headline="Board of Directors (BoD)",
                endorsers_headline="BRPC (Endorser 1), ExCom, Group Risk Committee (GRC), and GCRO (Reviewer)",
                proposers_headline="Wholesale Banking Business Unit",
                bracket_label="Wholesale Single Obligor Credit Limit (Above USD 50 Million up to Regulatory Cap)",
                comparison_actions=[]
            )

    # =========================================================================
    # 4. NPL & STAGE 3 ECL PROVISIONING / WRITE-OFFS (Rule #311)
    # =========================================================================
    if (
        re.search(r"(?:write[-\s]*off|provisioning|ecl|impairment)", lower_q) and
        re.search(r"10\s*m|10\s*million|npl|stage\s*3", lower_q)
    ):
        rec = db.query(DOARecord).filter(DOARecord.id == "311").first()
        if rec:
            return format_threshold_authority_response(
                record=rec,
                approvers_headline="Board of Directors (BoD)",
                endorsers_headline="Audit Committee (AC), BRPC, and Provisioning Committee (PC)",
                proposers_headline="Group Head of Special Assets Unit (GHSAU)",
                bracket_label="NPL Write-Offs & Stage 3 ECL Provisioning (Above USD 10 Million)",
                comparison_actions=[]
            )

    # =========================================================================
    # 5. SHORT-TERM INTERBANK MONEY MARKET PLACEMENTS (Rules #999-#1001)
    # =========================================================================
    if (
        re.search(r"interbank|money\s+market\s+placement|treasury\s+placement", lower_q) and
        re.search(r"25\s*m|25\s*million", lower_q)
    ):
        rec = db.query(DOARecord).filter(DOARecord.id.in_(["999", "1000", "1001"])).first()
        if rec:
            return format_threshold_authority_response(
                record=rec,
                approvers_headline="Board of Directors (BoD)",
                endorsers_headline="Asset and Liability Committee (ALCO) & Treasury",
                proposers_headline="Treasury Operations",
                bracket_label="Short-Term Interbank Money Market Placements (Up to USD 25 Million)",
                comparison_actions=[]
            )

    # =========================================================================
    # 6. CAPITAL EXPENDITURE UP TO USD 10M (Rule #1004)
    # =========================================================================
    if re.search(r"capital\s+expenditure|capex", lower_q) and re.search(r"10\s*m|10\s*million", lower_q):
        rec = db.query(DOARecord).filter(DOARecord.id == "1004").first()
        if rec:
            return format_threshold_authority_response(
                record=rec,
                approvers_headline="Board of Directors (BoD)",
                endorsers_headline="ExCom & GCFO",
                proposers_headline="Corporate Procurement & Facilities",
                bracket_label="Capital Expenditure (Up to USD 10 Million)",
                comparison_actions=[
                    ChatbotAction(label="Unbudgeted Assets up to USD 500,000", action_type="suggest_prompt", target="Who approves unbudgeted assets up to USD 500,000?"),
                ]
            )

    # =========================================================================
    # 7. KSA SUBSIDIARY CAPEX / PROCUREMENT (Rule #KSA-225)
    # =========================================================================
    if re.search(r"ksa|sar", lower_q) and re.search(r"500\s*,?\s*000|procurement|branch", lower_q):
        rec = db.query(DOARecord).filter(DOARecord.id == "KSA-225").first()
        if rec:
            return format_threshold_authority_response(
                record=rec,
                approvers_headline="Subsidiary Board of Directors",
                endorsers_headline="KSA Chief Executive Officer (CEO)",
                proposers_headline="KSA Finance Head",
                bracket_label="KSA Subsidiary Local Capex & Branch Procurement (Up to SAR 500,000)",
                comparison_actions=[]
            )

    return resolve_dynamic_fx_threshold(lower_q)


def check_live_workspace_status_query(db: Session, query: str, current_user: User) -> Optional[str]:
    """
    Answer live personal status & workspace queries directly from SQLite (0 MB RAM overhead):
    - User's submitted change requests & statuses
    - Pending review queue count
    - User's role, persona, and authorized functional domains
    """
    lower_q = query.lower()
    is_status_query = any(
        phrase in lower_q
        for phrase in [
            "my request", "my proposal", "my submission", "my change request",
            "status of my", "pending in queue", "pending requests", "review queue count",
            "my role", "my permission", "which domain", "what domain", "allowed domain",
            "who am i", "my profile"
        ]
    )
    if not is_status_query:
        return None

    persona = getattr(current_user, "persona_type", None) or current_user.role
    domains = getattr(current_user, "allowed_domains", None) or current_user.department or "Finance"
    my_crs = (
        db.query(ChangeRequest)
        .filter(ChangeRequest.requester_id == current_user.id)
        .order_by(ChangeRequest.created_at.desc())
        .limit(5)
        .all()
    )
    total_pending_queue = (
        db.query(ChangeRequest)
        .filter(ChangeRequest.status.in_(["SUBMITTED", "PENDING_PROCESS_OWNER", "PENDING_DEPT_OWNER", "PENDING_2LOD_REVIEW", "UNDER_REVIEW"]))
        .count()
    )

    lines = [
        f"**Live Workspace & Profile Summary for {current_user.full_name}:**",
        f"• **Role / Persona:** `{persona}` ({current_user.department or 'Corporate Governance'})",
        f"• **Authorized Functional Domains:** `{domains}` (Read access: All published rules | Write/Propose access: `{domains}`)",
        f"• **Active Proposals in Governance Queue:** `{total_pending_queue}` pending across the workflow pipeline."
    ]

    if my_crs:
        lines.append("\n**Your Recent Change Proposals:**")
        for c in my_crs:
            target_label = f"DOA #{c.doa_id}" if c.doa_id and c.doa_id != "NEW_RULE" else "New DOA Rule"
            lines.append(
                f"• **CR #{c.id}** ({c.request_type} on {target_label}) — Status: **{c.status}**"
                + (f" | *Note: {c.decision_comment}*" if c.decision_comment else "")
            )
    else:
        lines.append("\n*You currently have no personally authored change requests in the database.*")

    return "\n".join(lines)


def check_toc_acronym_query(query: str) -> Optional[str]:
    """Acronym lookup functionality disabled as requested."""
    return None


def handle_new_request_flow(
    db: Session,
    query: str,
    history: List[Any],
    current_user: User
) -> Optional[ChatbotQueryResponse]:
    """
    Zero-LLM runtime-guided flow for raising a new request / rule.
    Prompts for the target function (e.g., Finance, Risk) and returns concise,
    live PUBLISHED authority chain suggestions without verbose rule descriptions.
    """
    lower_q = query.lower().strip()
    clean_q = re.sub(r"[^\w\s:]", "", lower_q).strip()

    # Check if previous assistant message asked for the new request's function
    prev_asked_function = False
    if history:
        last_msg = history[-1]
        last_role = getattr(last_msg, "role", None) or (last_msg.get("role") if isinstance(last_msg, dict) else "")
        last_content = getattr(last_msg, "content", None) or (last_msg.get("content") if isinstance(last_msg, dict) else "")
        if last_role == "assistant" and "which function is this new request for" in (last_content or "").lower():
            prev_asked_function = True

    is_pill_selection = lower_q.startswith("new request:")
    trigger_phrases = (
        "raise a new request", "raise new request", "raise a request",
        "new request", "new proposal", "raise a proposal",
        "creating a new request", "creating a rule",
        "create a new request", "create a new rule",
        "add a new request", "add a new rule"
    )
    is_new_request_intent = is_pill_selection or prev_asked_function or any(p in lower_q for p in trigger_phrases)
    if not is_new_request_intent:
        return None

    # Fetch distinct published functions from the live matrix at runtime
    fn_rows = (
        db.query(DOARecord.function)
        .filter(DOARecord.status == "PUBLISHED", DOARecord.function.isnot(None))
        .distinct()
        .all()
    )
    available_functions = sorted({row[0].strip() for row in fn_rows if row[0] and row[0].strip()})
    if not available_functions:
        available_functions = ["Finance", "Risk"]

    # Match target function if provided in the pill or inline in the user's message
    matched_function: Optional[str] = None
    if is_pill_selection:
        requested_fn = query.split(":", 1)[1].strip().lower()
        for fn in available_functions:
            if fn.lower() == requested_fn:
                matched_function = fn
                break
    if not matched_function:
        for fn in available_functions:
            if re.search(rf"\b{re.escape(fn.lower())}\b", clean_q):
                matched_function = fn
                break

    # Stage 1: Ask which function the new request is for
    if not matched_function:
        actions = [
            ChatbotAction(label=fn, action_type="suggest_prompt", target=f"New Request: {fn}")
            for fn in available_functions
        ]
        actions.append(ChatbotAction(
            label="Open Change Proposal Form",
            action_type="navigate",
            target="new-proposal"
        ))
        return ChatbotQueryResponse(
            response="Which function is this new request for? Select one below to view the approved authority chains:",
            sources=[],
            suggested_actions=actions,
            is_guardrail_triggered=False
        )

    # Stage 2: Query live PUBLISHED records for the selected function
    records = (
        db.query(DOARecord)
        .filter(DOARecord.status == "PUBLISHED", DOARecord.function == matched_function)
        .order_by(DOARecord.id.asc())
        .all()
    )

    # Optional runtime narrowing if user also included domain/category keywords
    intent_noise = STOPWORDS | {
        "new", "request", "raise", "create", "creating", "add", "proposal",
        "want", "would", "like", "side", "approvals", matched_function.lower()
    }
    extra_keywords = [w for w in re.findall(r"[a-z0-9]+", lower_q) if w not in intent_noise and len(w) > 2]
    if extra_keywords and records:
        narrowed = [
            r for r in records
            if any(
                kw in f"{r.category or ''} {r.business_line or ''} {r.decision_area or ''}".lower()
                for kw in extra_keywords
            )
        ]
        if narrowed:
            records = narrowed

    # Deduplicate by (category/business_line, authority_chain) for concise output
    seen_chains = set()
    chain_lines = []
    for r in records:
        auth_chain = format_authority_chain_summary(r)
        if not auth_chain:
            continue
        scope_label = (r.category or r.business_line or "General").strip()
        dedup_key = (scope_label.lower(), auth_chain)
        if dedup_key in seen_chains:
            continue
        seen_chains.add(dedup_key)
        tier_tag = f" ({r.key_non_key})" if getattr(r, "key_non_key", None) else ""
        chain_lines.append(f"• **{scope_label}{tier_tag}:** `{auth_chain}`")
        if len(chain_lines) >= 6:
            break

    if chain_lines:
        body = (
            f"**Approved Authority Chains for {matched_function} Requests:**\n\n"
            + "\n".join(chain_lines)
            + "\n\nSelect **Open Change Proposal Form** below to initiate your request."
        )
    else:
        body = f"No published authority chains were found for **{matched_function}**. You can still initiate a request using **Open Change Proposal Form** below."

    return ChatbotQueryResponse(
        response=body,
        sources=[],
        suggested_actions=[
            ChatbotAction(label="Open Change Proposal Form", action_type="navigate", target="new-proposal"),
            ChatbotAction(label="Switch Function", action_type="suggest_prompt", target="I want to raise a new request")
        ],
        is_guardrail_triggered=False
    )


def handle_authorized_contact_followup_flow(
    db: Session,
    query: str,
    history: List[Any],
    current_user: User
) -> Optional[ChatbotQueryResponse]:
    """
    Zero-LLM handler for follow-up questions asking which user/team is authorized
    to answer, handle, or approve a guardrail-blocked or escalated topic.
    """
    lower_q = query.lower().strip()
    is_auth_user_query = any(
        phrase in lower_q
        for phrase in (
            "which user", "who is allowed", "who is authorised", "who is authorized",
            "who can answer", "who can handle", "who handles", "whom should i contact",
            "who should i contact", "allowed to answer", "authorised to answer", "authorized to answer"
        )
    )
    if not is_auth_user_query:
        return None

    context_text = lower_q
    if history:
        recent_texts = []
        for h in history[-4:]:
            h_content = getattr(h, "content", None) or (h.get("content") if isinstance(h, dict) else "")
            if h_content:
                recent_texts.append(h_content)
        if recent_texts:
            context_text = " ".join(recent_texts) + " " + lower_q

    category = _classify_contact_category(context_text)
    name, team = resolve_authorized_contact(db, category)

    return ChatbotQueryResponse(
        response=(
            f"• **Authorized User:** {name}\n"
            f"• **Team / Role:** {team}"
        ),
        sources=[],
        suggested_actions=[],
        is_guardrail_triggered=False
    )


def generate_fallback_response(
    db: Session,
    query: str,
    records: List[DOARecord],
    matched_nav: List[Dict[str, Any]],
    current_user: User
) -> str:
    """Deterministic, high-precision answer generator requiring 0 external API keys and 0 MB RAM."""
    if _is_greeting_or_smalltalk(query):
        return f"Hi {current_user.full_name}! I am your DOA bot, how can I help you?"

    lower_query = query.lower()

    # 1. Live workspace / personal request status inquiry
    live_status = check_live_workspace_status_query(db, query, current_user)
    if live_status:
        return live_status

    # 2. Submission checklist inquiry
    if any(k in lower_query for k in ["checklist", "mandatory", "requirement", "prepare", "attachment", "before submit"]):
        return f"**Change Request Preparation Checklist:**\n{SUBMISSION_CHECKLIST}"

    # 3. Official ToC Acronym / Authority Code lookup
    toc_reply = check_toc_acronym_query(query)
    if toc_reply and not records:
        return toc_reply

    # 4. Threshold & Delegation lookup (concise by default; include notes/regulatory only if requested)
    if records:
        wants_details = any(
            k in lower_query
            for k in ("note", "notes", "comment", "comments", "detail", "details", "regulatory", "cbb")
        )
        record_texts = "\n\n".join([build_rule_summary(r, include_details=wants_details) for r in records])
        prefix = f"{toc_reply}\n\n---\n\n" if toc_reply else ""
        return (
            f"{prefix}**Published Delegation & Authority Rules ({len(records)} matched):**\n\n"
            f"{record_texts}"
        )

    # 5. Navigation inquiry
    if matched_nav:
        nav = matched_nav[0]
        return f"**UI Navigation Guidance:**\n\n{nav['instructions']}\n\nYou can also click the quick action pill below to jump directly to this view."

    # 6. Terminology inquiry
    for term, definition in GOVERNANCE_TERMINOLOGY.items():
        if re.search(r"\b" + re.escape(term) + r"\b", lower_query):
            return f"**Governance Guidance:**\n\n{definition}\n\n*Feel free to ask about specific approval limits, rule numbers (e.g., #245), or acronyms (e.g., BRPC, ICAAP).*"

    return (
        "**DOA Policy Assistant Guidance:**\n\n"
        "I can help you with:\n"
        "• **Authority & Threshold Lookups:** Ask by keyword, role, or rule ID (e.g., *\"Rule #245\"*, *\"dividend distribution\"*, *\"third-party liability\"*).\n"
        "• **Live Workspace Status:** Ask *\"What is the status of my change queue ?\"* or *\"What is my role and allowed domain?\"*\n"
        "• **Submission Checklists & UI Navigation:** Ask *\"What is the mandatory checklist before submitting?\"*\n\n"
        "How can I assist you with your governance query?"
    )


def query_chatbot(
    db: Session,
    request: ChatbotQueryRequest,
    current_user: User
) -> ChatbotQueryResponse:
    query = request.message.strip()
    history = request.history or []

    # Step 1: Enforce Strict Guardrails
    guardrail_refusal = check_guardrails(query, db=db)
    if guardrail_refusal:
        return ChatbotQueryResponse(
            response=guardrail_refusal,
            sources=[],
            suggested_actions=[
                ChatbotAction(label="Explore DOA Matrix", action_type="navigate", target="doa-matrix"),
                ChatbotAction(label="Submission Checklist", action_type="suggest_prompt", target="What is the mandatory checklist before submitting a proposal?")
            ],
            is_guardrail_triggered=True
        )

    # Step 1.5: Optimized Change Queue Interactive Flow (Zero LLM Tokens)
    queue_flow_response = handle_change_queue_status_flow(db, query, history, current_user)
    if queue_flow_response:
        return queue_flow_response

    # Step 1.6: Optimized Hierarchical Decision Rule & Authority Chain Flow (Zero LLM Tokens)
    rule_flow_response = handle_decision_rule_drilldown_flow(db, query, history, current_user)
    if rule_flow_response:
        return rule_flow_response

    # Step 1.7: Optimized Monetary & Financial Threshold Authority Resolver (Zero LLM Tokens)
    monetary_flow_response = handle_monetary_threshold_query_flow(db, query, history, current_user)
    if monetary_flow_response:
        return monetary_flow_response

    # Step 1.8: Guided New Request Authority Chain Flow (Zero LLM Tokens)
    new_request_flow_response = handle_new_request_flow(db, query, history, current_user)
    if new_request_flow_response:
        return new_request_flow_response

    # Step 1.9: Authorized User / Team Follow-Up Resolver (Zero LLM Tokens)
    auth_contact_response = handle_authorized_contact_followup_flow(db, query, history, current_user)
    if auth_contact_response:
        return auth_contact_response

    # Step 2: Retrieve Relevant Published Records & Policy Chunks (skip on pure greetings)
    is_greeting = _is_greeting_or_smalltalk(query)
    if is_greeting:
        records = []
        policy_chunks = []
        sources = []
    else:
        records = retrieve_relevant_records(db, query, limit=3, current_user=current_user, history=history)
        policy_chunks = [
            c for c in vector_store.search(query, top_k=2)
            if c.get("relevance_score", 0) >= 0.45
        ]
        sources = [
            ChatbotSource(
                id=str(r.id),
                title=f"DOA #{r.id} — {r.category or r.business_line}",
                function=r.function,
                decision_area=r.decision_area[:140] + "..." if len(r.decision_area) > 140 else r.decision_area,
                details=f"Function: {r.function} | {r.key_non_key}",
                authority_chain=format_authority_chain_summary(r),
                regulatory=getattr(r, "regulatory", "N") or "N"
            )
            for r in records
        ]

    # Step 3: Match Navigation Shortcuts
    matched_actions = []
    lower_q = query.lower()
    if not is_greeting:
        for nav in NAVIGATION_GUIDE:
            if any(kw in lower_q for kw in nav["keywords"]):
                matched_actions.append(ChatbotAction(
                    label=nav["label"],
                    action_type=nav["action_type"],
                    target=nav["target"]
                ))

        if not matched_actions:
            matched_actions.append(ChatbotAction(label="Change Queue Status", action_type="suggest_prompt", target="What is the status of my change queue ?"))

    # Step 4: Check if OpenAI (primary: gpt-4o-mini) or Groq (secondary fallback) is configured
    openai_key = settings.OPENAI_API_KEY or os.environ.get("OPENAI_API_KEY", "")
    groq_key = settings.GROQ_API_KEY or os.environ.get("GROQ_API_KEY", "")

    # Disregard dummy placeholders so local execution does not stall on invalid keys
    if groq_key and ("your_key" in groq_key.lower() or groq_key == "gsk_your_key_here"):
        groq_key = ""
    if openai_key and ("your_key" in openai_key.lower() or openai_key.startswith("sk-your_key") or openai_key == "key_p1QX7IYzpwLR2oOS"):
        openai_key = ""

    api_key = openai_key or groq_key
    is_groq = (not openai_key) or openai_key.startswith("gsk_")
    base_url = settings.GROQ_BASE_URL if is_groq else None
    model_name = (
        (settings.GROQ_MODEL or getattr(settings, "LLM_MODEL", None) or "llama-3.3-70b-versatile")
        if is_groq
        else (getattr(settings, "LLM_MODEL", None) or settings.OPENAI_MODEL or "gpt-4o-mini")
    )

    if settings.CHATBOT_USE_LLM and api_key:
        try:
            from openai import OpenAI
            client = OpenAI(
                api_key=api_key,
                base_url=base_url if base_url else None,
                timeout=12.0
            )

            # Point 1 (with safeguard): gate Notes/Comments and Submission Checklist by intent
            wants_notes = any(
                k in lower_q
                for k in (
                    "note", "notes", "comment", "comments", "detail", "details",
                    "condition", "endorse", "endorsement", "exception", "shariah", "ssb", "cbb", "regulatory"
                )
            )
            wants_checklist = any(
                k in lower_q
                for k in ("checklist", "mandatory", "prepare", "attachment", "before submit", "submit")
            )

            records_context = (
                "\n\n".join([build_rule_summary(r, include_details=wants_notes) for r in records])
                if records
                else "None"
            )
            policy_context = (
                "\n\n".join(
                    f"• [{c['reference']}] {c['title']}: {c['content']}"
                    for c in policy_chunks
                )
                if policy_chunks
                else "None"
            )
            live_status_context = check_live_workspace_status_query(db, query, current_user) or "None"
            fx_context = build_llm_fx_context(query)
            checklist_section = f"\nSUBMISSION CHECKLIST:\n{SUBMISSION_CHECKLIST}\n" if wants_checklist else ""

            system_prompt = (
                "You are the DOA Governance Assistant for Gulf International Bank (GIB B.S.C.), regulated by the Central Bank of Bahrain (CBB).\n"
                "Your role is strictly READ-ONLY, ADVISORY, and scoped EXCLUSIVELY to DOA rules, approval chains, and CBB governance.\n\n"
                "STRICT RULES:\n"
                "1. NEVER approve, reject, amend, or submit records, reveal private drafts, elevate RBAC, or process ERP transactions.\n"
                "2. Answer ONLY the exact question asked in 2–4 short bullet points or 2–3 sentences. Do NOT add checklists, disclaimers, or unrequested rules.\n"
                "3. Cite exact DOA Rule numbers (e.g. [DOA #245]) or CBB references (e.g. CBB HC-1.1.1(b)) when used from context.\n"
                "4. If the question is outside DOA governance or not covered in context, state that briefly.\n\n"
                f"CURRENT USER: {current_user.full_name} (Role: {current_user.role}, Persona: {getattr(current_user, 'persona_type', 'N/A')}, Department: {current_user.department})\n"
                f"LIVE WORKSPACE STATUS: {live_status_context}\n"
                f"PRE-COMPUTED FX & THRESHOLD CONTEXT: {fx_context}\n"
                f"POLICY CHUNKS (CBB HC / CHARTERS):\n{policy_context}\n\n"
                f"PUBLISHED DOA RECORDS:\n{records_context}"
                f"{checklist_section}"
            )

            llm_messages = [{"role": "system", "content": system_prompt}]
            # Include up to last 4 conversation turns from client-side history (0 server RAM)
            for h in history[-4:]:
                h_role = getattr(h, "role", None) or (h.get("role") if isinstance(h, dict) else "user")
                h_content = getattr(h, "content", None) or (h.get("content") if isinstance(h, dict) else "")
                if h_role in ("user", "assistant") and h_content:
                    llm_messages.append({"role": h_role, "content": h_content[:600]})
            llm_messages.append({"role": "user", "content": query})

            completion = client.chat.completions.create(
                model=model_name,
                messages=llm_messages,
                temperature=0.1,
                max_tokens=500
            )

            bot_reply = completion.choices[0].message.content
            # Point 4: Strict post-LLM sources filtering (only return cited DOA rule cards)
            cited_ids = set(re.findall(r"(?:#|DOA\s*#?)(\d+)", bot_reply or "", re.IGNORECASE))
            filtered_sources = [s for s in sources if s.id in cited_ids] if cited_ids else []
            return ChatbotQueryResponse(
                response=bot_reply,
                sources=filtered_sources,
                suggested_actions=matched_actions,
                is_guardrail_triggered=False
            )
        except Exception as e:
            print(f"[ChatbotService] LLM API call error: {e}. Falling back to internal engine.")

    # Step 5: High-Precision Deterministic Fallback Engine
    fallback_text = generate_fallback_response(
        db=db,
        query=query,
        records=records,
        matched_nav=[nav for nav in NAVIGATION_GUIDE if any(k in lower_q for k in nav["keywords"])],
        current_user=current_user
    )
    return ChatbotQueryResponse(
        response=fallback_text,
        sources=sources,
        suggested_actions=matched_actions,
        is_guardrail_triggered=False
    )
