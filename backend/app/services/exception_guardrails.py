import json
import re
from typing import Any, Dict, List, Optional, Tuple
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.rbac import is_admin_role, normalize_admin_role
from app.database.exception_engine_models import GovernanceTierRank
from app.database.models import DOARecord, User


VALID_BREACH_REASONS = {
    "THRESHOLD_EXCEEDED",
    "APPROVER_UNAVAILABLE",
    "EMERGENCY_CONTINGENCY",
    "ENTITY_CARVEOUT",
}

AUTHORITY_CODE_PREFIXES = ("P", "R", "E", "A", "Y", "N")
EXECUTION_STAGE_ORDER = {"P": 1, "R": 2, "E": 3, "A": 4, "Y": 5, "N": 5}
SHA256_HEX_RE = re.compile(r"^[a-fA-F0-9]{64}$")


def normalize_authority_code(raw_code: Optional[str]) -> str:
    """Normalize codes like 'E2', 'R1', 'A*', 'P' into canonical base code in {P,R,E,A,Y,N}."""
    cleaned = re.sub(r"[^A-Za-z]", "", str(raw_code or "")).upper()
    if not cleaned:
        return ""
    for prefix in AUTHORITY_CODE_PREFIXES:
        if cleaned.startswith(prefix):
            return prefix
    return ""


def get_tier_table(db: Session) -> List[Dict[str, Any]]:
    """Load ordered institutional authority hierarchy from governance_tier_ranks table."""
    rows = db.query(GovernanceTierRank).order_by(GovernanceTierRank.rank_order.asc()).all()
    if not rows:
        from app.database.migrations import seed_governance_tiers_and_params
        seed_governance_tiers_and_params(db)
        rows = db.query(GovernanceTierRank).order_by(GovernanceTierRank.rank_order.asc()).all()
    tiers: List[Dict[str, Any]] = []
    for r in rows:
        try:
            aliases = json.loads(r.aliases or "[]")
        except Exception:
            aliases = []
        tiers.append(
            {
                "tier_code": r.tier_code,
                "tier_name": r.tier_name,
                "rank_order": r.rank_order,
                "aliases": [str(a).lower() for a in aliases],
                "is_board_or_committee": bool(r.is_board_or_committee),
            }
        )
    return tiers


def resolve_tier_info(
    body_or_tier: Optional[str],
    db: Session,
    explicit_tier_code: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Resolve an authority body name or tier code against the database governance_tier_ranks table.
    """
    tiers = get_tier_table(db)
    if explicit_tier_code:
        code_upper = explicit_tier_code.strip().upper()
        for t in tiers:
            if t["tier_code"].upper() == code_upper:
                return t

    text = (body_or_tier or "").strip().lower()
    if not text:
        return {
            "tier_code": "PROPOSER_STAFF",
            "tier_name": "Operational Staff / Proposer",
            "rank_order": 10,
            "is_board_or_committee": False,
        }

    # Exact alias match first, then substring match from highest rank down to avoid 'ceo' matching 'gceo'
    for t in sorted(tiers, key=lambda x: x["rank_order"], reverse=True):
        if text == t["tier_code"].lower() or text in t["aliases"]:
            return t

    for t in sorted(tiers, key=lambda x: x["rank_order"], reverse=True):
        # Check word boundaries so "ceo" does not match "gceo"
        for alias in sorted(t["aliases"], key=len, reverse=True):
            if re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", text):
                return t

    return {
        "tier_code": "C_LEVEL",
        "tier_name": "C-Level Management",
        "rank_order": 20,
        "is_board_or_committee": False,
    }


def _extract_codes_from_token(raw_op: str) -> List[str]:
    """Extract base authority codes from strings like 'Y, A1' or 'E2' or 'N*'."""
    if not raw_op:
        return []
    parts = [p.strip() for p in re.split(r"[,;/]+", str(raw_op)) if p.strip()]
    codes: List[str] = []
    for p in parts:
        c = normalize_authority_code(p)
        if c and c not in codes:
            codes.append(c)
    return codes


def parse_doa_baseline_chain(doa_record: DOARecord, db: Session) -> Dict[str, Any]:
    """
    Parse a DOARecord's governance columns and composite_authority into an ordered
    baseline chain (P -> R -> E -> A -> Y/N) annotated with governance tier ranks.
    """
    raw_items: List[Dict[str, Any]] = []

    # 1. Inspect composite_authority if rich multi-token string exists
    comp = (getattr(doa_record, "composite_authority", None) or "").strip()
    if comp:
        segments = [s.strip() for s in re.split(r"[➔→←]|->", comp) if s.strip()]
        # composite_authority in seed is ordered highest->lowest (e.g. Shareholders (A) -> ... -> CFO (P))
        for seg in reversed(segments):
            m = re.match(r"^(.*?)\s*\(([^)]+)\)\s*$", seg)
            if m:
                body = m.group(1).strip()
                op_raw = m.group(2).strip()
            else:
                body = seg.strip()
                op_raw = "A"
            for code in _extract_codes_from_token(op_raw):
                tier = resolve_tier_info(body, db)
                raw_items.append(
                    {
                        "body": body,
                        "code": code,
                        "raw_code": op_raw,
                        "tier_code": tier["tier_code"],
                        "tier_name": tier["tier_name"],
                        "tier_rank": tier["rank_order"],
                        "is_board_or_committee": tier["is_board_or_committee"],
                    }
                )

    # 2. Fallback to structured columns if composite_authority produced nothing
    if not raw_items:
        col_specs = [
            (getattr(doa_record, "c_level2", ""), getattr(doa_record, "c_level2_op", "")),
            (getattr(doa_record, "c_level1", ""), getattr(doa_record, "c_level1_op", "")),
            (getattr(doa_record, "mgmt_committees2", ""), getattr(doa_record, "mgmt_committees2_op", "")),
            (getattr(doa_record, "mgmt_committees", ""), getattr(doa_record, "mgmt_committees_op", "")),
            ("CEO", getattr(doa_record, "ceo", "")),
            ("GCEO", getattr(doa_record, "gceo", "")),
            (getattr(doa_record, "board_committees2", ""), getattr(doa_record, "board_committees2_op", "")),
            (getattr(doa_record, "board_committees", ""), getattr(doa_record, "board_committees_op", "")),
            ("Chairman", getattr(doa_record, "chairman", "")),
            ("Subsidiary Board", getattr(doa_record, "subsidiary_board", "")),
            ("BoD", getattr(doa_record, "board_of_directors", "")),
            ("Shareholders", getattr(doa_record, "shareholders", "")),
        ]
        for body_name, op_val in col_specs:
            if not op_val or not str(op_val).strip():
                continue
            b_label = body_name.strip() if body_name and str(body_name).strip() else "Committee"
            for code in _extract_codes_from_token(str(op_val)):
                tier = resolve_tier_info(b_label, db)
                raw_items.append(
                    {
                        "body": b_label,
                        "code": code,
                        "raw_code": str(op_val).strip(),
                        "tier_code": tier["tier_code"],
                        "tier_name": tier["tier_name"],
                        "tier_rank": tier["rank_order"],
                        "is_board_or_committee": tier["is_board_or_committee"],
                    }
                )

    # Check statutory Central Bank / regulatory notification implied by Regulatory Mandated = Y
    has_explicit_n = any(it["code"] == "N" for it in raw_items)
    reg_req = (getattr(doa_record, "regulatory_requirement", None) or "").strip()
    reg_comments = (getattr(doa_record, "comments", None) or "").strip()
    if getattr(doa_record, "regulatory", "N") == "Y" and not has_explicit_n:
        combined_notes = f"{reg_req} {reg_comments}".lower()
        if any(kw in combined_notes for kw in ["central bank", "cbb", "notify", "notification", "statutory"]):
            raw_items.append(
                {
                    "body": "Central Bank / Statutory Regulator",
                    "code": "N",
                    "raw_code": "N",
                    "tier_code": "BOARD_COMMITTEE",
                    "tier_name": "Regulatory Statutory Notification",
                    "tier_rank": 70,
                    "is_board_or_committee": True,
                }
            )

    # Sort canonically: P -> R -> E -> A -> Y/N, preserving relative rank order
    raw_items.sort(key=lambda it: (EXECUTION_STAGE_ORDER.get(it["code"], 9), it["tier_rank"]))
    steps: List[Dict[str, Any]] = []
    for idx, it in enumerate(raw_items, start=1):
        steps.append(
            {
                "step": idx,
                "code": it["code"],
                "raw_code": it["raw_code"],
                "body": it["body"],
                "tier_code": it["tier_code"],
                "tier_name": it["tier_name"],
                "tier_rank": it["tier_rank"],
                "is_board_or_committee": it["is_board_or_committee"],
                "locked_by_regulation": (
                    getattr(doa_record, "regulatory", "N") == "Y"
                    and ((it["code"] == "E" and it["is_board_or_committee"]) or it["code"] == "N")
                ),
            }
        )

    a_steps = [s for s in steps if s["code"] == "A"]
    if a_steps:
        highest_a = max(a_steps, key=lambda s: s["tier_rank"])
        baseline_final_a_rank = highest_a["tier_rank"]
        baseline_final_a_tier = highest_a["tier_code"]
        baseline_final_a_body = highest_a["body"]
    else:
        baseline_final_a_rank = 40
        baseline_final_a_tier = "CEO"
        baseline_final_a_body = "CEO"

    mandatory_endorsements = [
        {"body": s["body"], "tier_code": s["tier_code"], "tier_rank": s["tier_rank"]}
        for s in steps
        if s["code"] == "E" and s["is_board_or_committee"]
    ]
    mandatory_notifications = [
        {"body": s["body"], "tier_code": s["tier_code"], "tier_rank": s["tier_rank"]}
        for s in steps
        if s["code"] == "N"
    ]
    mandatory_ratifications = [
        {"body": s["body"], "tier_code": s["tier_code"], "tier_rank": s["tier_rank"]}
        for s in steps
        if s["code"] == "Y"
    ]

    return {
        "steps": steps,
        "regulatory_mandated": getattr(doa_record, "regulatory", "N") or "N",
        "baseline_final_a_rank": baseline_final_a_rank,
        "baseline_final_a_tier": baseline_final_a_tier,
        "baseline_final_a_body": baseline_final_a_body,
        "mandatory_endorsements": mandatory_endorsements,
        "mandatory_notifications": mandatory_notifications,
        "mandatory_ratifications": mandatory_ratifications,
    }


def validate_evidence_and_ttl(
    breach_reason: str,
    justification: str,
    evidence_sha256: Optional[str],
    ttl_hours: int,
) -> None:
    """Guardrail 3 & 4: Validate breach tag, justification, SHA-256 digest, and TTL (1..72h)."""
    if breach_reason not in VALID_BREACH_REASONS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid breach_reason '{breach_reason}'. Must be one of {sorted(VALID_BREACH_REASONS)}.",
        )
    if not justification or len(justification.strip()) < 10:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Detailed business justification (at least 10 characters) is mandatory.",
        )
    if not evidence_sha256 or not SHA256_HEX_RE.match(evidence_sha256.strip()):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Evidence integrity failure: a valid 64-character SHA-256 file digest of supporting documentation is required.",
        )
    if ttl_hours is None or ttl_hours < 1 or ttl_hours > 72:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="TTL configuration must be between 1 and 72 hours.",
        )


def normalize_and_validate_override_chain(
    raw_chain: List[Dict[str, Any]],
    maker_user: User,
    checker_user: Optional[User],
    db: Session,
) -> List[Dict[str, Any]]:
    """
    Guardrail 1:
    - Enforces Anti-Self-Elevation lock: rejects any step assigning (P, R, E, A, Y, N) to
      the Maker, Checker, or any user holding DOA_ADMIN / GOVERNANCE_ADMIN / SYS_ADMIN.
    - Enforces Intra-Case Segregation of Duties: rejects any override where the same
      business user holds both P (Propose) and E (Endorse) or A (Approve).
    - Enforces valid sequence ordering (P -> R -> E -> A -> Y/N) and presence of Final Approver (A).
    """
    if not raw_chain or not isinstance(raw_chain, list):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Override chain must contain at least one approval step.",
        )

    normalized_steps: List[Dict[str, Any]] = []
    p_actors: set[str] = set()
    e_actors: set[str] = set()
    a_actors: set[str] = set()
    has_approver = False
    last_stage_rank = 0

    for idx, step in enumerate(raw_chain, start=1):
        code = normalize_authority_code(step.get("code"))
        if code not in {"P", "R", "E", "A", "Y", "N"}:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Step {idx}: Invalid authority code '{step.get('code')}'. Must be one of P, R, E, A, Y, N.",
            )

        stage_order = EXECUTION_STAGE_ORDER[code]
        if stage_order < last_stage_rank:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Workflow sequence violation: override chain must follow P -> R -> E -> A -> Y/N ordering.",
            )
        last_stage_rank = stage_order

        if code == "A":
            has_approver = True

        user_id = step.get("user_id")
        user_email = (step.get("user_email") or "").strip().lower()
        body = (step.get("body") or step.get("tier_name") or "").strip()

        # Resolve user record if user_id or user_email supplied
        assigned_user: Optional[User] = None
        if user_id is not None:
            assigned_user = db.query(User).filter(User.id == int(user_id)).first()
        elif user_email:
            assigned_user = db.query(User).filter(User.email.ilike(user_email)).first()

        # Post-facto statutory notifications (N to regulator/CBB) may target an external regulator body without a local user account;
        # all other steps (or any step referencing a local user) must resolve to an active non-admin business actor.
        if assigned_user is not None:
            user_id = assigned_user.id
            user_email = assigned_user.email.lower()
            if not assigned_user.is_active:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Step {idx}: Assigned user '{assigned_user.email}' is inactive.",
                )
            # Anti-Self-Elevation: No Maker, Checker, or ANY Admin may hold authority in override chain
            if maker_user and assigned_user.id == maker_user.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Anti-Self-Elevation Lock: Maker ({maker_user.email}) cannot be assigned '{code}' authority inside the override chain.",
                )
            if checker_user and assigned_user.id == checker_user.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Anti-Self-Elevation Lock: Checker ({checker_user.email}) cannot be assigned '{code}' authority inside the override chain.",
                )
            if is_admin_role(assigned_user.role):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=(
                        f"Anti-Self-Elevation Lock: User '{assigned_user.email}' holds administrative role "
                        f"'{normalize_admin_role(assigned_user.role)}' and is strictly prohibited from holding '{code}' authority in any DOA chain."
                    ),
                )
        else:
            # Even if user wasn't looked up, reject email match against Maker/Checker or admin keywords in user_email/user_id
            if maker_user and user_email and user_email == maker_user.email.lower():
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Anti-Self-Elevation Lock: Maker ({maker_user.email}) cannot hold '{code}' authority.",
                )
            if checker_user and user_email and user_email == checker_user.email.lower():
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Anti-Self-Elevation Lock: Checker ({checker_user.email}) cannot hold '{code}' authority.",
                )
            if code in {"P", "R", "E", "A"}:
                if not user_email and not user_id:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail=f"Step {idx} ({code}): An eligible business user must be assigned to execute '{code}'.",
                    )
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Step {idx} ({code}): Business user '{user_email or user_id}' was not found in IAM directory.",
                )

        actor_key = f"id:{user_id}" if user_id is not None else f"email:{user_email}"
        if code == "P":
            p_actors.add(actor_key)
        elif code == "E":
            e_actors.add(actor_key)
        elif code == "A":
            a_actors.add(actor_key)

        tier = resolve_tier_info(
            body or (assigned_user.designation if assigned_user else ""),
            db,
            explicit_tier_code=step.get("tier_code"),
        )
        normalized_steps.append(
            {
                "step": idx,
                "code": code,
                "user_id": user_id,
                "user_email": user_email,
                "user_name": assigned_user.full_name if assigned_user else (step.get("user_name") or body),
                "body": body or (assigned_user.designation if assigned_user else tier["tier_name"]),
                "tier_code": tier["tier_code"],
                "tier_name": tier["tier_name"],
                "tier_rank": tier["rank_order"],
                "is_board_or_committee": tier["is_board_or_committee"],
                "completed": False,
                "completed_at": None,
                "decision_comment": None,
            }
        )

    if not has_approver:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Override chain must designate a Final Approver (A).",
        )

    # Intra-Case SoD: Same business user cannot hold P and (E or A)
    p_e_overlap = p_actors.intersection(e_actors)
    p_a_overlap = p_actors.intersection(a_actors)
    if p_e_overlap or p_a_overlap:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Intra-Case Segregation of Duties Violation: The same business user cannot hold both "
                "Propose (P) and Endorse (E) or Approve (A) within the same exception route."
            ),
        )

    return normalized_steps


def validate_regulatory_mandate_lock(
    doa_record: DOARecord,
    baseline_info: Dict[str, Any],
    override_steps: List[Dict[str, Any]],
) -> None:
    """
    Guardrail 2: Hard-Stop Regulatory Mandate Lock (Regulatory Mandated = Y).
    When flagged Y:
    - Blocks any downgrade of final approval (A) to a lower governance tier rank than baseline.
    - Blocks removing any mandatory Board/Board Committee endorsement (E).
    - Blocks removing any mandatory statutory notification (N).
    - Permits peer delegation (same tier rank) or upward escalation (higher tier rank).
    """
    if (getattr(doa_record, "regulatory", "N") or "N").upper() != "Y":
        return

    a_steps = [s for s in override_steps if s["code"] == "A"]
    if not a_steps:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="REGULATORY_MANDATE_LOCK: Regulatory-mandated Decision Areas must preserve Final Approval (A).",
        )

    highest_override_a = max(a_steps, key=lambda s: s["tier_rank"])
    base_rank = baseline_info["baseline_final_a_rank"]
    base_tier = baseline_info["baseline_final_a_tier"]

    if highest_override_a["tier_rank"] < base_rank:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"REGULATORY_MANDATE_LOCK: Decision Area #{doa_record.id} is Regulatory Mandated (Y). "
                f"Cannot downgrade Final Approval (A) from baseline tier '{base_tier}' (rank {base_rank}) "
                f"to lower tier '{highest_override_a['tier_code']}' (rank {highest_override_a['tier_rank']}). "
                f"Only peer delegation (rank {base_rank}) or upward escalation is permitted."
            ),
        )

    # Check mandatory Board/Committee endorsements (E)
    override_e_or_higher = [
        s for s in override_steps
        if s["code"] in {"E", "A"} and s.get("is_board_or_committee")
    ]
    override_e_tiers = {s["tier_code"] for s in override_e_or_higher}
    override_e_bodies = {(s.get("body") or "").lower() for s in override_e_or_higher}

    for mand_e in baseline_info.get("mandatory_endorsements", []):
        mand_tier = mand_e["tier_code"]
        mand_body = (mand_e["body"] or "").lower()
        # Allow exact tier/body match OR an escalated Board/Committee step at >= mandatory rank
        preserved = (
            mand_tier in override_e_tiers
            or any(mand_body in ob or ob in mand_body for ob in override_e_bodies if ob)
            or any(s["code"] == "E" and s["tier_rank"] >= mand_e["tier_rank"] for s in override_e_or_higher)
        )
        if not preserved:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"REGULATORY_MANDATE_LOCK: Cannot remove mandatory Board/Committee endorsement (E) "
                    f"for '{mand_e['body']}' ({mand_tier}) on a Regulatory Mandated (Y) Decision Area."
                ),
            )

    # Check mandatory statutory notifications (N)
    override_n_steps = [s for s in override_steps if s["code"] == "N"]
    for mand_n in baseline_info.get("mandatory_notifications", []):
        if not override_n_steps:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"REGULATORY_MANDATE_LOCK: Cannot remove mandatory statutory notification (N) "
                    f"for '{mand_n['body']}' on a Regulatory Mandated (Y) Decision Area."
                ),
            )
