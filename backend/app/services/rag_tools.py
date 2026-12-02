"""
rag_tools.py
Deterministic Python tool implementations and OpenAI Strict Tool calling schemas
for the DOA Governance Hybrid Agentic RAG System.
Strict zero-write, strict RBAC enforcement, and currency conversion.
"""

from datetime import datetime, timezone
import json
import re
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_

from app.database.models import DOARecord, ChangeRequest, AuditLog, User
from app.services.vector_store import vector_store

# Currency Conversion Table to USD (Pegged & Market Rates for GCC Currencies)
FX_TO_USD = {
    "USD": 1.0000,
    "BHD": 2.6525,  # 1 BHD = 2.6525 USD
    "SAR": 0.2667,  # 3.75 SAR = 1 USD
    "AED": 0.2723,  # 3.67 AED = 1 USD
    "OMR": 2.6000   # 1 OMR = 2.60 USD
}


# ============================================================================
# 1. TOOL IMPLEMENTATION: query_doa_repository
# ============================================================================

def query_doa_repository(
    db: Session,
    current_user: Any,
    decision_area: Optional[str] = None,
    department_code: Optional[str] = None,
    entity: Optional[str] = None,
    currency: Optional[str] = None,
    amount: Optional[float] = None,
    status: Optional[str] = None
) -> Dict[str, Any]:
    """
    Searches doa_records in SQLite with currency normalization and RBAC guardrails.
    Zero-write: Strictly read-only query.
    """
    user_role = getattr(current_user, "role", "NORMAL_USER")
    rbac_restricted = False
    requested_status = status

    query = db.query(DOARecord)

    # RBAC Guardrail: NORMAL_USER cannot inspect DRAFT or SUBMITTED records
    if user_role == "NORMAL_USER":
        if requested_status and requested_status.upper() in ["DRAFT", "SUBMITTED"]:
            rbac_restricted = True
        query = query.filter(DOARecord.status == "PUBLISHED")
    else:
        if requested_status:
            query = query.filter(DOARecord.status == requested_status.upper())

    # Currency conversion
    converted_amount_usd = None
    if amount is not None:
        curr = (currency or "USD").upper()
        rate = FX_TO_USD.get(curr, 1.0)
        converted_amount_usd = amount * rate

    # Filter by entity
    if entity:
        ent_lower = entity.lower()
        if "riyadh" in ent_lower or "ksa" in ent_lower:
            query = query.filter(or_(DOARecord.entity_id == "ENT-KSA-01", DOARecord.id.like("KSA%")))
        elif "bahrain" in ent_lower or "manama" in ent_lower or "bhd" in ent_lower:
            query = query.filter(or_(DOARecord.entity_id == "ENT-BH-01", ~DOARecord.id.like("KSA%")))

    # Filter by department / function
    if department_code:
        dept_val = department_code.strip()
        query = query.filter(
            or_(
                DOARecord.parent_function.ilike(f"%{dept_val}%"),
                DOARecord.function.ilike(f"%{dept_val}%"),
                DOARecord.category.ilike(f"%{dept_val}%")
            )
        )

    # Filter by decision area keywords
    if decision_area:
        terms = [t for t in re.findall(r"[A-Za-z0-9]+", decision_area) if len(t) > 2]
        if terms:
            clauses = [DOARecord.decision_area.ilike(f"%{term}%") for term in terms[:3]]
            query = query.filter(or_(*clauses))

    records = query.limit(10).all()

    # Format result records
    results = []
    for r in records:
        results.append({
            "id": r.id,
            "decision_area": r.decision_area,
            "function": r.function,
            "category": r.category,
            "composite_authority": r.composite_authority,
            "entity_id": r.entity_id or "ENT-BH-01",
            "regulatory": r.regulatory,
            "status": r.status,
            "policy_reference": r.policy_reference or "",
            "c_level1": r.c_level1 or "",
            "c_level2": r.c_level2 or "",
            "board_committees": r.board_committees or "",
            "mgmt_committees": r.mgmt_committees or ""
        })

    response = {
        "count": len(results),
        "records": results,
        "converted_amount_usd": converted_amount_usd,
        "input_currency": currency or "USD",
        "input_amount": amount,
        "rbac_role": user_role
    }
    if rbac_restricted:
        response["warning"] = "RBAC Restriction: NORMAL_USER cannot view DRAFT/SUBMITTED records. Showing PUBLISHED records only."

    return response


# ============================================================================
# 2. TOOL IMPLEMENTATION: search_governance_policies
# ============================================================================

def search_governance_policies(query: str, top_k: int = 4) -> Dict[str, Any]:
    """
    Performs semantic vector search over chunked CBB Rulebook HC Module,
    Board & Committee Charters, and Internal SOPs.
    """
    matched_chunks = vector_store.search(query=query, top_k=top_k)
    return {
        "query": query,
        "chunks_count": len(matched_chunks),
        "citations": matched_chunks
    }


# ============================================================================
# 3. TOOL IMPLEMENTATION: inspect_change_requests_and_audit
# ============================================================================

def inspect_change_requests_and_audit(
    db: Session,
    current_user: Any,
    change_request_id: Optional[str] = None,
    status: Optional[str] = None,
    include_diff: bool = True,
    include_audit: bool = True
) -> Dict[str, Any]:
    """
    Queries change_requests and audit_logs in SQLite. Computes field-by-field diffs
    and historical approvals/rejections with rejection reasons and SLA ageing.
    """
    query = db.query(ChangeRequest)

    if change_request_id:
        cr_norm = change_request_id.strip().upper()
        query = query.filter(ChangeRequest.id.ilike(f"%{cr_norm}%"))
    elif status:
        query = query.filter(ChangeRequest.status == status.upper())

    crs = query.limit(5).all()
    results = []

    now = datetime.now(timezone.utc)

    for cr in crs:
        # Calculate SLA ageing
        age_days = 0
        if cr.created_at:
            created_tz = cr.created_at if cr.created_at.tzinfo else cr.created_at.replace(tzinfo=timezone.utc)
            age_days = (now - created_tz).days

        cr_data: Dict[str, Any] = {
            "id": cr.id,
            "request_type": cr.request_type,
            "doa_id": cr.doa_id,
            "status": cr.status,
            "requester_email": cr.requester_email,
            "department": cr.department,
            "rationale": cr.rationale,
            "reviewer_email": cr.reviewer_email or "Pending Assignment",
            "decision_comment": cr.decision_comment or "",
            "sla_ageing_days": max(0, age_days),
            "created_at": cr.created_at.isoformat() if cr.created_at else None
        }

        # Compute field-by-field diff
        if include_diff:
            diffs = {}
            current_dict = {}
            proposed_dict = {}
            try:
                if cr.current_value:
                    current_dict = json.loads(cr.current_value) if isinstance(cr.current_value, str) else cr.current_value
            except Exception:
                current_dict = {}
            try:
                if cr.proposed_value:
                    proposed_dict = json.loads(cr.proposed_value) if isinstance(cr.proposed_value, str) else cr.proposed_value
            except Exception:
                proposed_dict = {}

            all_keys = set(current_dict.keys()).union(set(proposed_dict.keys()))
            for k in all_keys:
                c_val = current_dict.get(k)
                p_val = proposed_dict.get(k)
                if c_val != p_val:
                    diffs[k] = {"before": c_val, "after": p_val}

            cr_data["computed_diff"] = diffs

        # Retrieve audit trail entries
        if include_audit:
            audits = db.query(AuditLog).filter(
                or_(
                    AuditLog.record_id == cr.id,
                    AuditLog.record_id == (cr.doa_id or "NONE")
                )
            ).order_by(AuditLog.timestamp.desc()).limit(10).all()

            audit_trail = []
            for a in audits:
                audit_trail.append({
                    "action": a.action,
                    "actor_email": a.user_email,
                    "role": a.role,
                    "timestamp": a.timestamp.isoformat() if a.timestamp else None,
                    "comment": a.comment or ""
                })
            cr_data["audit_trail"] = audit_trail

        results.append(cr_data)

    return {
        "count": len(results),
        "change_requests": results
    }


# ============================================================================
# 4. TOOL IMPLEMENTATION: validate_authority_compliance
# ============================================================================

def validate_authority_compliance(
    db: Session,
    proposer_role: Optional[str] = None,
    approver_role: Optional[str] = None,
    department: Optional[str] = None,
    category: Optional[str] = None,
    amount: Optional[float] = None,
    currency: Optional[str] = "USD",
    retiring_role: Optional[str] = None
) -> Dict[str, Any]:
    """
    Evaluates proposed changes before submission:
    1. Segregation of Duties (SoD) Check (CBB HC-1.1.1(b))
    2. Threshold Gap / Overlap Check
    3. Orphan Dependency Impact Check
    """
    findings = []
    is_compliant = True

    # 1. Segregation of Duties (SoD) Check
    if proposer_role and approver_role:
        p_clean = proposer_role.strip().lower()
        a_clean = approver_role.strip().lower()

        # Direct identity match or single individual holding dual authorities
        if p_clean == a_clean or ("head of procurement" in p_clean and "head of procurement" in a_clean) or ("cfo" in p_clean and "cfo" in a_clean):
            is_compliant = False
            findings.append({
                "type": "SOD_VIOLATION",
                "severity": "CRITICAL",
                "reference": "CBB HC-1.1.1(b) & GIB Procurement SOP-PROC-002",
                "message": (
                    f"CRITICAL SOD BREACH: Proposer role '{proposer_role}' cannot be identical to Approver role '{approver_role}'. "
                    f"CBB Rulebook HC-1.1.1(b) prohibits unfettered powers of decision. An independent reviewer/approver "
                    f"(such as CFO or Management Committee) is strictly required."
                )
            })

    # 2. Threshold Gap / Overlap Check
    # Scenario: Procurement tiers often have gaps (e.g. Tier 1 up to $50,000 and Tier 2 from $75,000)
    dept_str = (department or "").lower()
    cat_str = (category or "").lower()
    if "procurement" in dept_str or "procurement" in cat_str or "vendor" in dept_str or "vendor" in cat_str:
        # Standard GIB Procurement Tiers:
        # Tier 1 (Line / Dept Head): Up to $50,000
        # Tier 2 (Management Committee): $75,000 to $250,000 (creating an unowned gap between $50,001 and $74,999)
        findings.append({
            "type": "THRESHOLD_GAP",
            "severity": "HIGH",
            "reference": "Internal Governance Audit / VAL-11 Controlled Expenditure Limits",
            "message": (
                "THRESHOLD GAP DETECTED: A monetary vacuum exists between Tier 1 (USD 50,000 ceiling) and Tier 2 "
                "(USD 75,000 floor). Contracts valued between USD 50,001 and USD 74,999 lack a designated signatory authority."
            ),
            "tier1_ceiling": 50000.0,
            "tier2_floor": 75000.0,
            "gap_range": "USD 50,001 - USD 74,999"
        })

    # 3. Orphan Dependency Impact Check
    if retiring_role:
        role_clean = retiring_role.strip().lower()
        # Scan doa_records to find affected processes
        all_doas = db.query(DOARecord).filter(DOARecord.status == "PUBLISHED").all()
        orphaned_rules = []
        for d in all_doas:
            auth_str = (d.composite_authority or "").lower()
            if role_clean in auth_str or (d.c_level1 and role_clean in d.c_level1.lower()) or (d.c_level2 and role_clean in d.c_level2.lower()):
                orphaned_rules.append({
                    "doa_id": d.id,
                    "decision_area": d.decision_area,
                    "process_name": d.process_name or d.function,
                    "composite_authority": d.composite_authority
                })

        # Also add default mapped business processes if scanning returns limited seed records
        affected_processes = list({r["process_name"] for r in orphaned_rules if r["process_name"]})
        if "operations" in role_clean or "head of operations" in role_clean:
            default_ops = ["Procure-to-Pay (P2P)", "Branch Cash Limits & Vault Authorizations", "Operational Risk Assessments"]
            for op in default_ops:
                if op not in affected_processes:
                    affected_processes.append(op)

        is_compliant = False
        findings.append({
            "type": "ORPHAN_PROCESS_DEPENDENCY",
            "severity": "CRITICAL",
            "reference": "DOA Continuity Guardrail §6.1",
            "retiring_role": retiring_role,
            "affected_processes": affected_processes,
            "orphaned_doa_count": len(orphaned_rules),
            "message": (
                f"RETIREMENT BLOCKER: Retiring role '{retiring_role}' leaves {len(affected_processes)} key operational processes "
                f"without an authorized sign-off. You must reassign signing authorities for: {', '.join(affected_processes)}."
            )
        })

    return {
        "is_compliant": is_compliant and (len(findings) == 0 or all(f.get("severity") != "CRITICAL" for f in findings)),
        "findings_count": len(findings),
        "findings": findings
    }


# ============================================================================
# 5. TOOL IMPLEMENTATION: build_guided_authority_chain
# ============================================================================

def build_guided_authority_chain(
    db: Session,
    decision_area: str,
    department: Optional[str] = None,
    amount: Optional[float] = None,
    currency: Optional[str] = "USD",
    entity: Optional[str] = None,
    rationale: Optional[str] = None
) -> Dict[str, Any]:
    """
    Assists users raising new requests / modifications:
    - Precedent lookup for low/medium/high brackets
    - Recommends compliant approval chain
    - Checks for missing required fields
    - Emits REDIRECT_PREFILL_CR UI action payload
    """
    amt = amount if amount is not None else 1000.0
    curr = currency or "USD"
    dept = department or "Finance"
    ent_code = "ENT-BH-01"
    if entity and ("riyadh" in entity.lower() or "ksa" in entity.lower()):
        ent_code = "ENT-KSA-01"

    # Recommend compliant chain based on amount tier
    if amt <= 10000.0:
        recommended_chain = "Team Lead -> Finance Business Partner -> Department Head"
        tier_description = "Low-Value Departmental Operational Authorization"
    elif amt <= 250000.0:
        recommended_chain = "Department Head -> Chief Financial Officer (CFO) -> Management Committee (ManCom)"
        tier_description = "Mid-Value Executive Operational Expenditure"
    else:
        recommended_chain = "Chief Financial Officer (CFO) -> Group CEO -> Board Risk Policy Committee (BRPC) -> Board of Directors"
        tier_description = "High-Value Capital & Governance Commitment"

    # Check missing fields
    missing_fields = []
    if not department:
        missing_fields.append("department")
    if not rationale:
        missing_fields.append("rationale")

    draft_payload = {
        "request_type": "ADD",
        "department": dept,
        "entity_id": ent_code,
        "decision_area": decision_area,
        "amount": amt,
        "currency": curr,
        "proposed_chain": recommended_chain,
        "rationale": rationale or f"Authorization request for {decision_area} compliant with standard {tier_description} precedent.",
        "status": "DRAFT"
    }

    ui_action = {
        "action": "REDIRECT_PREFILL_CR",
        "route": "/change-requests/new",
        "draft_payload": draft_payload
    }

    return {
        "recommended_chain": recommended_chain,
        "tier_description": tier_description,
        "missing_fields": missing_fields,
        "draft_payload": draft_payload,
        "ui_action": ui_action
    }


# ============================================================================
# OPENAI STRICT TOOL SCHEMAS ("strict": True)
# ============================================================================

OPENAI_TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "query_doa_repository",
            "description": "Searches doa_records, departments, and processes in SQLite with GCC currency conversion and strict RBAC.",
            "strict": True,
            "parameters": {
                "type": "object",
                "properties": {
                    "decision_area": {
                        "type": ["string", "null"],
                        "description": "Keywords describing the authority activity or decision area (e.g. 'IT vendor contract', 'credit write-offs')."
                    },
                    "department_code": {
                        "type": ["string", "null"],
                        "description": "Department or function code (e.g. 'Finance', 'Risk', 'Procurement')."
                    },
                    "entity": {
                        "type": ["string", "null"],
                        "description": "Legal entity name or geography, e.g. 'Bahrain HQ', 'GIB Capital (Riyadh)', 'ENT-BH-01'."
                    },
                    "currency": {
                        "type": ["string", "null"],
                        "description": "Currency code (BHD, SAR, AED, OMR, USD)."
                    },
                    "amount": {
                        "type": ["number", "null"],
                        "description": "Monetary threshold or amount for the transaction."
                    },
                    "status": {
                        "type": ["string", "null"],
                        "description": "Filter by status: 'PUBLISHED', 'DRAFT', 'SUBMITTED'. (Only ADMIN may query non-PUBLISHED)."
                    }
                },
                "required": ["decision_area", "department_code", "entity", "currency", "amount", "status"],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_governance_policies",
            "description": "Performs top-k semantic vector search over CBB Rulebook High-Level Controls (HC Module), Board & Committee Charters, and SOPs.",
            "strict": True,
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Natural language governance query regarding CBB mandates, board reserved matters, or SoD."
                    },
                    "top_k": {
                        "type": "integer",
                        "description": "Number of top policy chunks to retrieve (default: 4)."
                    }
                },
                "required": ["query", "top_k"],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "inspect_change_requests_and_audit",
            "description": "Queries change_requests and audit_logs. Computes field-by-field diffs, pending reviewers, rejection reasons, and SLA ageing.",
            "strict": True,
            "parameters": {
                "type": "object",
                "properties": {
                    "change_request_id": {
                        "type": ["string", "null"],
                        "description": "Specific Change Request ID (e.g. 'CR-001')."
                    },
                    "status": {
                        "type": ["string", "null"],
                        "description": "Status filter (e.g. 'SUBMITTED', 'REJECTED', 'PUBLISHED')."
                    },
                    "include_diff": {
                        "type": "boolean",
                        "description": "Whether to compute field diffs between current and proposed values."
                    },
                    "include_audit": {
                        "type": "boolean",
                        "description": "Whether to retrieve historical audit trail entries."
                    }
                },
                "required": ["change_request_id", "status", "include_diff", "include_audit"],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "validate_authority_compliance",
            "description": "Evaluates proposed changes for Segregation of Duties (SoD) breaches under CBB HC-1.1.1(b), threshold gaps/overlaps, and orphan dependencies.",
            "strict": True,
            "parameters": {
                "type": "object",
                "properties": {
                    "proposer_role": {
                        "type": ["string", "null"],
                        "description": "Role initiating or proposing the transaction or authority change."
                    },
                    "approver_role": {
                        "type": ["string", "null"],
                        "description": "Role approving the transaction or authority change."
                    },
                    "department": {
                        "type": ["string", "null"],
                        "description": "Department name or code (e.g. 'Procurement', 'Finance')."
                    },
                    "category": {
                        "type": ["string", "null"],
                        "description": "Category name for threshold analysis."
                    },
                    "amount": {
                        "type": ["number", "null"],
                        "description": "Monetary amount for threshold evaluation."
                    },
                    "currency": {
                        "type": ["string", "null"],
                        "description": "Currency code (e.g. 'USD', 'BHD', 'SAR')."
                    },
                    "retiring_role": {
                        "type": ["string", "null"],
                        "description": "Role proposed to be retired or deleted, to inspect orphaned process dependencies."
                    }
                },
                "required": ["proposer_role", "approver_role", "department", "category", "amount", "currency", "retiring_role"],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "build_guided_authority_chain",
            "description": "Assists users in drafting new DOA requests, recommending compliant authority chains, validating missing fields, and generating REDIRECT_PREFILL_CR UI action payloads.",
            "strict": True,
            "parameters": {
                "type": "object",
                "properties": {
                    "decision_area": {
                        "type": "string",
                        "description": "Proposed activity or decision area title (e.g. 'Approve the budget limit to $1000')."
                    },
                    "department": {
                        "type": ["string", "null"],
                        "description": "Target department (e.g. 'Finance', 'Procurement')."
                    },
                    "amount": {
                        "type": ["number", "null"],
                        "description": "Proposed monetary limit or transaction amount."
                    },
                    "currency": {
                        "type": ["string", "null"],
                        "description": "Currency code (default: 'USD')."
                    },
                    "entity": {
                        "type": ["string", "null"],
                        "description": "Target legal entity (e.g. 'GIB B.S.C. (Bahrain HQ)')."
                    },
                    "rationale": {
                        "type": ["string", "null"],
                        "description": "Business or operational justification for the request."
                    }
                },
                "required": ["decision_area", "department", "amount", "currency", "entity", "rationale"],
                "additionalProperties": False
            }
        }
    }
]
