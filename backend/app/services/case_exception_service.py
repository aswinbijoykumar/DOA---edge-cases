from datetime import datetime, timedelta, timezone
import json
from typing import Any, Dict, List, Optional
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.rbac import is_admin_role, normalize_admin_role
from app.database.exception_engine_models import CaseException, SystemParameter
from app.database.models import DOARecord, HREmployee, InternalEmail, User
from app.database.supplementary_models import ControlledExpenditureLimit
from app.schemas.exception_engine_schemas import (
    CaseExceptionIntakeRequest,
    CheckerDecisionRequest,
    EvaluateCaseRequest,
    MakerDraftSubmitRequest,
)
from app.services.audit_service import log_audit
from app.services.exception_guardrails import (
    VALID_BREACH_REASONS,
    normalize_and_validate_override_chain,
    parse_doa_baseline_chain,
    validate_evidence_and_ttl,
    validate_regulatory_mandate_lock,
)

ACTIVE_EXCEPTION_STATUSES = {"EXCEPTION_ACTIVE", "ACTIVE", "IN_APPROVAL"}
SLA_PRIORITY_ORDER = {"CRITICAL": 0, "HIGH": 1, "NORMAL": 2}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _get_sys_param_int(db: Session, key: str, default_val: int) -> int:
    row = db.query(SystemParameter).filter(SystemParameter.param_key == key).first()
    if not row:
        return default_val
    try:
        return int(row.param_value)
    except Exception:
        return default_val


def _generate_case_exception_id(db: Session) -> str:
    existing_ids = [r[0] for r in db.query(CaseException.id).all()]
    max_num = 0
    for eid in existing_ids:
        if eid and eid.startswith("CE-"):
            try:
                num = int(eid.split("-")[1])
                if num > max_num:
                    max_num = num
            except Exception:
                pass
    return f"CE-{max_num + 1:04d}"


def _send_exception_email(
    db: Session,
    recipient_email: str,
    subject: str,
    message: str,
    stage: str,
    stage_label: str,
    exc_id: str,
) -> None:
    if not recipient_email:
        return
    db.add(
        InternalEmail(
            recipient_email=recipient_email,
            sender_name="DOA Exceptional Workflow Engine",
            sender_email="exceptions-engine@pronexus-governance.com",
            subject=subject,
            message=message,
            body=message,
            stage=stage,
            step_label=stage,
            stage_label=stage_label,
            cta_label="Open Exception Workbench",
            target_tab="exceptions",
            cr_id=exc_id,
            is_read=False,
            created_at=utcnow(),
        )
    )


def format_case_exception(exc: CaseException, db: Optional[Session] = None) -> Dict[str, Any]:
    now = utcnow()
    expires = _as_utc(exc.ttl_expires_at)
    remaining_seconds: Optional[int] = None
    if expires is not None:
        remaining_seconds = max(0, int((expires - now).total_seconds()))

    title = None
    parent_fn = None
    if db is not None:
        doa = db.query(DOARecord).filter(DOARecord.id == exc.decision_area_id).first()
        if doa:
            title = doa.decision_area
            parent_fn = doa.parent_function

    return {
        "id": exc.id,
        "case_id": exc.case_id,
        "decision_area_id": exc.decision_area_id,
        "decision_area_title": title,
        "parent_function": parent_fn,
        "requester_id": exc.requester_id,
        "requester_email": exc.requester_email,
        "breach_reason": exc.breach_reason,
        "breach_details": json.loads(exc.breach_details) if exc.breach_details else {},
        "requested_amount": exc.requested_amount,
        "currency": exc.currency,
        "sla_priority": exc.sla_priority,
        "sla_due_at": _as_utc(exc.sla_due_at),
        "regulatory_mandated": exc.regulatory_mandated,
        "baseline_chain": json.loads(exc.baseline_chain) if exc.baseline_chain else [],
        "override_chain": json.loads(exc.override_chain) if exc.override_chain else [],
        "justification": exc.justification,
        "evidence_filename": exc.evidence_filename,
        "evidence_sha256": exc.evidence_sha256,
        "ttl_hours": exc.ttl_hours,
        "ttl_expires_at": expires,
        "remaining_seconds": remaining_seconds,
        "maker_id": exc.maker_id,
        "maker_email": exc.maker_email,
        "maker_submitted_at": _as_utc(exc.maker_submitted_at),
        "checker_id": exc.checker_id,
        "checker_email": exc.checker_email,
        "checker_decided_at": _as_utc(exc.checker_decided_at),
        "checker_notes": exc.checker_notes,
        "status": exc.status,
        "current_step_index": exc.current_step_index,
        "post_audit_tasks": json.loads(exc.post_audit_tasks) if exc.post_audit_tasks else [],
        "created_at": _as_utc(exc.created_at),
        "updated_at": _as_utc(exc.updated_at),
    }


def expire_stale_exceptions(db: Session) -> List[CaseException]:
    """
    Stage 6 & Guardrail 3 Auto-Expiry:
    Checks all active/in-approval exceptions against ttl_expires_at and immediately
    transitions any stale record to EXPIRED, recording an audit log and notifying
    the requester and DOA Admin (Maker).
    """
    now = utcnow()
    active_list = (
        db.query(CaseException)
        .filter(CaseException.status.in_(list(ACTIVE_EXCEPTION_STATUSES)))
        .all()
    )
    expired_records: List[CaseException] = []
    for exc in active_list:
        expires = _as_utc(exc.ttl_expires_at)
        if expires is not None and now > expires:
            old_status = exc.status
            exc.status = "EXPIRED"
            exc.updated_at = now
            db.flush()

            log_audit(
                db=db,
                user_id=None,
                user_email="ttl-scheduler@doa.local",
                role="SYSTEM_TTL_WORKER",
                action="EXCEPTION_EXPIRED",
                entity="CASE_EXCEPTION",
                record_id=exc.id,
                old_value={"status": old_status, "ttl_expires_at": expires.isoformat()},
                new_value={"status": "EXPIRED", "case_id": exc.case_id, "decision_area_id": exc.decision_area_id},
                comment=f"Exception {exc.id} for case {exc.case_id} automatically EXPIRED past TTL ({expires.isoformat()}).",
            )
            _send_exception_email(
                db=db,
                recipient_email=exc.requester_email,
                subject=f"[EXPIRED] Exception Route {exc.id} ({exc.case_id}) Halted",
                message=f"Exception {exc.id} for Case {exc.case_id} (Decision Area #{exc.decision_area_id}) exceeded its TTL and transitioned to EXPIRED.",
                stage="EXPIRED",
                stage_label="TTL Expired — Execution Halted",
                exc_id=exc.id,
            )
            if exc.maker_email:
                _send_exception_email(
                    db=db,
                    recipient_email=exc.maker_email,
                    subject=f"[EXPIRED] Maker Alert: Exception {exc.id} ({exc.case_id})",
                    message=f"Your crafted exception route {exc.id} expired before final approval (A) sign-off.",
                    stage="EXPIRED",
                    stage_label="TTL Expired",
                    exc_id=exc.id,
                )
            expired_records.append(exc)

    if expired_records:
        db.commit()
        for exc in expired_records:
            db.refresh(exc)
    return expired_records


def evaluate_case_against_doa(
    db: Session,
    payload: EvaluateCaseRequest,
    current_user: User,
) -> Dict[str, Any]:
    """
    Stage 1 — Automated Rule Rejection & Intake:
    Evaluates a case against baseline DOA monetary caps, HR Out-of-Office / vacancy status,
    and policy conflicts, checking first if a live non-expired exception already governs this case.
    """
    expire_stale_exceptions(db)

    doa = db.query(DOARecord).filter(DOARecord.id == payload.decision_area_id).first()
    if not doa:
        raise HTTPException(status_code=404, detail=f"DOA Decision Area #{payload.decision_area_id} not found.")

    baseline_info = parse_doa_baseline_chain(doa, db)
    case_id = payload.case_id or f"CASE-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"

    active_exc = (
        db.query(CaseException)
        .filter(
            CaseException.case_id == case_id,
            CaseException.decision_area_id == doa.id,
            CaseException.status.in_(list(ACTIVE_EXCEPTION_STATUSES)),
        )
        .first()
    )

    breaches: List[str] = []
    breach_details: Dict[str, Any] = {}

    # 1. Monetary limit check
    effective_limit = payload.monetary_limit
    if effective_limit is None and payload.requested_amount is not None:
        cat_match = "Capex" if "capital" in (doa.business_line or "").lower() else "Procurement"
        lim_row = (
            db.query(ControlledExpenditureLimit)
            .filter(ControlledExpenditureLimit.category == cat_match, ControlledExpenditureLimit.is_active == True)
            .first()
        )
        effective_limit = lim_row.amount if lim_row else 500000.0

    if payload.requested_amount is not None and effective_limit is not None and payload.requested_amount > effective_limit:
        breaches.append("THRESHOLD_EXCEEDED")
        breach_details["threshold_breach"] = {
            "requested_amount": payload.requested_amount,
            "currency": payload.currency,
            "baseline_limit": effective_limit,
            "excess_amount": round(payload.requested_amount - effective_limit, 2),
        }

    # 2. HR / Active Directory Out-of-Office or vacant approver check without active delegate
    if payload.approver_email:
        hr_emp = db.query(HREmployee).filter(HREmployee.email.ilike(payload.approver_email.strip())).first()
        if hr_emp and (getattr(hr_emp, "is_ooo", False) or hr_emp.is_vacant) and not hr_emp.acting_authority_email:
            breaches.append("APPROVER_UNAVAILABLE")
            breach_details["unavailable_approver"] = {
                "email": hr_emp.email,
                "designation": hr_emp.designation,
                "is_ooo": bool(getattr(hr_emp, "is_ooo", False)),
                "is_vacant": bool(hr_emp.is_vacant),
                "reason": getattr(hr_emp, "ooo_reason", None) or "Out of Office / Vacant without active delegate",
            }
    else:
        # Also auto-check if any OOO/vacant C-Level/CEO/GCEO affects this DOA without acting delegate
        ooo_emps = db.query(HREmployee).filter((HREmployee.is_ooo == True) | (HREmployee.is_vacant == True)).all()
        for emp in ooo_emps:
            if emp.acting_authority_email:
                continue
            key_attr = (emp.doa_designation_key or "").strip()
            has_role_in_doa = bool(key_attr and getattr(doa, key_attr, ""))
            if has_role_in_doa and "APPROVER_UNAVAILABLE" not in breaches:
                breaches.append("APPROVER_UNAVAILABLE")
                breach_details["unavailable_approver"] = {
                    "email": emp.email,
                    "designation": emp.designation,
                    "doa_key": key_attr,
                    "reason": getattr(emp, "ooo_reason", None) or "OOO / Vacant without active delegate",
                }

    # 3. Emergency / policy conflict check
    if payload.policy_conflict_reason and payload.policy_conflict_reason.strip():
        breaches.append("EMERGENCY_CONTINGENCY")
        breach_details["policy_conflict"] = payload.policy_conflict_reason.strip()

    breach_detected = len(breaches) > 0
    return {
        "case_id": case_id,
        "decision_area_id": doa.id,
        "decision_area_title": doa.decision_area,
        "regulatory_mandated": doa.regulatory or "N",
        "allowed_standard_route": (not breach_detected) or (active_exc is not None),
        "breach_detected": breach_detected,
        "breach_reasons": breaches,
        "primary_breach_reason": breaches[0] if breaches else None,
        "breach_details": breach_details,
        "baseline_chain": baseline_info["steps"],
        "active_exception_id": active_exc.id if active_exc else None,
        "active_exception_status": active_exc.status if active_exc else None,
    }


def intake_case_exception(
    db: Session,
    payload: CaseExceptionIntakeRequest,
    current_user: User,
) -> CaseException:
    """
    Stage 1 & 2 — Intake -> Pre-Validation & Admin Triage Queue:
    Proposer submits an Exception Request with structured breach tag and justification.
    Admins (including SYS_ADMIN, GOVERNANCE_ADMIN, DOA_ADMIN) cannot submit business requests
    as a proposer unless business role; specifically SYS_ADMIN & READONLY are strictly blocked.
    """
    canon = normalize_admin_role(current_user.role)
    persona = (getattr(current_user, "persona_type", None) or "FRONTEND_USER").upper()
    if canon == "SYS_ADMIN" or persona == "AUDIT_READONLY":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="RBAC Violation: Sys Admin and Internal Audit Read-Only cannot initiate business exception requests.",
        )

    if payload.breach_reason not in VALID_BREACH_REASONS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid breach_reason '{payload.breach_reason}'. Must be one of {sorted(VALID_BREACH_REASONS)}.",
        )
    if not payload.justification or len(payload.justification.strip()) < 10:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Business justification (minimum 10 characters) is required for Exception Intake.",
        )

    doa = db.query(DOARecord).filter(DOARecord.id == payload.decision_area_id).first()
    if not doa:
        raise HTTPException(status_code=404, detail=f"Decision Area #{payload.decision_area_id} not found.")

    existing_open = (
        db.query(CaseException)
        .filter(
            CaseException.case_id == payload.case_id,
            CaseException.decision_area_id == doa.id,
            CaseException.status.in_(["EXCEPTION_REQUESTED", "ADMIN_TRIAGE", "PENDING_CHECKER", "EXCEPTION_ACTIVE", "IN_APPROVAL"]),
        )
        .first()
    )
    if existing_open:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"An open exception ({existing_open.id}) already exists for Case {payload.case_id} on Decision Area #{doa.id}.",
        )

    baseline_info = parse_doa_baseline_chain(doa, db)
    sla_priority = (payload.sla_priority or "HIGH").upper()
    if sla_priority not in SLA_PRIORITY_ORDER:
        sla_priority = "HIGH"

    sla_hours = {
        "CRITICAL": _get_sys_param_int(db, "sla_critical_hours", 4),
        "HIGH": _get_sys_param_int(db, "sla_high_hours", 12),
        "NORMAL": _get_sys_param_int(db, "sla_normal_hours", 24),
    }[sla_priority]
    default_ttl = _get_sys_param_int(db, "default_ttl_hours", 48)
    now = utcnow()
    exc_id = _generate_case_exception_id(db)

    exc = CaseException(
        id=exc_id,
        case_id=payload.case_id.strip(),
        decision_area_id=doa.id,
        requester_id=current_user.id,
        requester_email=current_user.email,
        breach_reason=payload.breach_reason,
        breach_details=json.dumps(payload.breach_details or {}),
        requested_amount=payload.requested_amount,
        currency=payload.currency or "USD",
        sla_priority=sla_priority,
        sla_due_at=now + timedelta(hours=sla_hours),
        regulatory_mandated=(doa.regulatory or "N").upper(),
        baseline_chain=json.dumps(baseline_info["steps"]),
        override_chain=json.dumps([]),
        justification=payload.justification.strip(),
        evidence_filename=payload.evidence_filename,
        evidence_sha256=payload.evidence_sha256,
        ttl_hours=default_ttl,
        status="ADMIN_TRIAGE",
        created_at=now,
        updated_at=now,
    )
    db.add(exc)
    db.flush()

    log_audit(
        db=db,
        user_id=current_user.id,
        user_email=current_user.email,
        role=current_user.role,
        action="EXCEPTION_REQUESTED",
        entity="CASE_EXCEPTION",
        record_id=exc.id,
        new_value={
            "case_id": exc.case_id,
            "decision_area_id": exc.decision_area_id,
            "breach_reason": exc.breach_reason,
            "regulatory_mandated": exc.regulatory_mandated,
            "status": exc.status,
        },
        comment=f"Exception {exc.id} requested for Case {exc.case_id} (Rule #{doa.id}) and routed to ADMIN_TRIAGE.",
    )
    _send_exception_email(
        db=db,
        recipient_email="doaadmin@doa.local",
        subject=f"[{sla_priority}] New Exception Triage Ticket {exc.id} ({exc.case_id})",
        message=f"Requester {current_user.email} flagged {exc.breach_reason} for Decision Area #{doa.id}. Ready for DOA Admin routing.",
        stage="ADMIN_TRIAGE",
        stage_label="Admin Triage Required",
        exc_id=exc.id,
    )

    db.commit()
    db.refresh(exc)
    return exc


def submit_maker_draft(
    db: Session,
    exc_id: str,
    payload: MakerDraftSubmitRequest,
    maker_user: User,
) -> CaseException:
    """
    Stage 3 — Exception Route Configuration (Maker Step):
    Strictly limited to DOA_ADMIN. Validates SoD, Anti-Self-Elevation, Regulatory Lock,
    evidence SHA-256 integrity, and TTL window (1-72h) before setting PENDING_CHECKER.
    """
    if normalize_admin_role(maker_user.role) != "DOA_ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Three-Way SoD Violation: Only DOA Admin (Maker) may draft single-case exception routes.",
        )

    exc = db.query(CaseException).filter(CaseException.id == exc_id).first()
    if not exc:
        raise HTTPException(status_code=404, detail=f"Case Exception {exc_id} not found.")

    if exc.status not in {"EXCEPTION_REQUESTED", "ADMIN_TRIAGE", "REJECTED"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot draft exception route when status is '{exc.status}'.",
        )

    if exc.requester_id == maker_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Maker cannot configure an exception route for their own business request.",
        )

    doa = db.query(DOARecord).filter(DOARecord.id == exc.decision_area_id).first()
    if not doa:
        raise HTTPException(status_code=404, detail=f"Linked Decision Area #{exc.decision_area_id} not found.")

    validate_evidence_and_ttl(
        breach_reason=payload.breach_reason,
        justification=payload.justification,
        evidence_sha256=payload.evidence_sha256,
        ttl_hours=payload.ttl_hours,
    )

    baseline_info = parse_doa_baseline_chain(doa, db)
    raw_steps = [s.model_dump() for s in payload.override_chain]
    normalized_override = normalize_and_validate_override_chain(
        raw_chain=raw_steps,
        maker_user=maker_user,
        checker_user=None,
        db=db,
    )
    validate_regulatory_mandate_lock(
        doa_record=doa,
        baseline_info=baseline_info,
        override_steps=normalized_override,
    )

    old_status = exc.status
    now = utcnow()
    exc.breach_reason = payload.breach_reason
    exc.justification = payload.justification.strip()
    exc.evidence_filename = payload.evidence_filename or exc.evidence_filename or "Supporting_Waiver_Evidence.pdf"
    exc.evidence_sha256 = payload.evidence_sha256.strip().lower()
    exc.ttl_hours = payload.ttl_hours
    exc.ttl_expires_at = now + timedelta(hours=payload.ttl_hours)
    exc.override_chain = json.dumps(normalized_override)
    exc.maker_id = maker_user.id
    exc.maker_email = maker_user.email
    exc.maker_submitted_at = now
    exc.checker_id = None
    exc.checker_email = None
    exc.checker_decided_at = None
    exc.checker_notes = None
    exc.status = "PENDING_CHECKER"
    exc.updated_at = now

    db.flush()
    log_audit(
        db=db,
        user_id=maker_user.id,
        user_email=maker_user.email,
        role=maker_user.role,
        action="EXCEPTION_DRAFTED",
        entity="CASE_EXCEPTION",
        record_id=exc.id,
        old_value={"status": old_status},
        new_value={
            "status": exc.status,
            "case_id": exc.case_id,
            "ttl_hours": exc.ttl_hours,
            "evidence_sha256": exc.evidence_sha256,
            "override_steps": len(normalized_override),
        },
        comment=f"DOA Admin (Maker) {maker_user.email} configured override route for {exc.id} (TTL {exc.ttl_hours}h).",
    )
    _send_exception_email(
        db=db,
        recipient_email="governance@doa.local",
        subject=f"[CHECKER REVIEW] Exception Draft {exc.id} ({exc.case_id})",
        message=f"DOA Admin {maker_user.email} submitted exception route {exc.id} for Governance Admin Checker sign-off.",
        stage="PENDING_CHECKER",
        stage_label="Governance Checker Review Required",
        exc_id=exc.id,
    )

    db.commit()
    db.refresh(exc)
    return exc


def review_checker_decision(
    db: Session,
    exc_id: str,
    payload: CheckerDecisionRequest,
    checker_user: User,
) -> CaseException:
    """
    Stage 4 — Governance Validation (Checker Step):
    Strictly limited to GOVERNANCE_ADMIN. Enforces maker_id != checker_id, Anti-Self-Elevation,
    and activates EXCEPTION_ACTIVE (starting TTL countdown) or REJECTED.
    """
    if normalize_admin_role(checker_user.role) != "GOVERNANCE_ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Three-Way SoD Violation: Only Governance Admin (Checker) may approve or reject exception routes.",
        )

    exc = db.query(CaseException).filter(CaseException.id == exc_id).first()
    if not exc:
        raise HTTPException(status_code=404, detail=f"Case Exception {exc_id} not found.")

    if exc.status != "PENDING_CHECKER":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot perform Checker review when exception status is '{exc.status}' (must be PENDING_CHECKER).",
        )

    if exc.maker_id == checker_user.id or (exc.maker_email and exc.maker_email.lower() == checker_user.email.lower()):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Maker-Checker Dual Control Violation: The Maker who drafted this exception cannot approve or reject it as Checker.",
        )

    decision_upper = (payload.decision or "").strip().upper()
    if decision_upper not in {"APPROVE", "REJECT"}:
        raise HTTPException(status_code=400, detail="Checker decision must be 'APPROVE' or 'REJECT'.")
    if not payload.notes or not payload.notes.strip():
        raise HTTPException(status_code=400, detail="Mandatory Checker review notes are required.")

    now = utcnow()
    old_status = exc.status

    if decision_upper == "REJECT":
        exc.status = "REJECTED"
        exc.checker_id = checker_user.id
        exc.checker_email = checker_user.email
        exc.checker_decided_at = now
        exc.checker_notes = payload.notes.strip()
        exc.updated_at = now
        db.flush()

        log_audit(
            db=db,
            user_id=checker_user.id,
            user_email=checker_user.email,
            role=checker_user.role,
            action="EXCEPTION_REJECTED",
            entity="CASE_EXCEPTION",
            record_id=exc.id,
            old_value={"status": old_status},
            new_value={"status": "REJECTED", "checker_notes": exc.checker_notes},
            comment=f"Governance Admin (Checker) {checker_user.email} rejected {exc.id}: {exc.checker_notes}",
        )
        _send_exception_email(
            db=db,
            recipient_email=exc.maker_email or exc.requester_email,
            subject=f"[REJECTED] Exception Route {exc.id} ({exc.case_id})",
            message=f"Governance Admin rejected {exc.id}. Notes: {exc.checker_notes}",
            stage="REJECTED",
            stage_label="Exception Rejected",
            exc_id=exc.id,
        )
        db.commit()
        db.refresh(exc)
        return exc

    # Re-validate override chain against Maker AND Checker + Regulatory Mandate Lock at activation time
    doa = db.query(DOARecord).filter(DOARecord.id == exc.decision_area_id).first()
    maker_user = db.query(User).filter(User.id == exc.maker_id).first() if exc.maker_id else None
    override_steps = json.loads(exc.override_chain or "[]")
    normalized_override = normalize_and_validate_override_chain(
        raw_chain=override_steps,
        maker_user=maker_user,
        checker_user=checker_user,
        db=db,
    )
    if doa:
        baseline_info = parse_doa_baseline_chain(doa, db)
        validate_regulatory_mandate_lock(doa, baseline_info, normalized_override)

    exc.override_chain = json.dumps(normalized_override)
    exc.checker_id = checker_user.id
    exc.checker_email = checker_user.email
    exc.checker_decided_at = now
    exc.checker_notes = payload.notes.strip()
    exc.status = "EXCEPTION_ACTIVE"
    exc.current_step_index = 0
    # Start TTL countdown from Checker activation
    exc.ttl_expires_at = now + timedelta(hours=exc.ttl_hours)
    exc.updated_at = now
    db.flush()

    log_audit(
        db=db,
        user_id=checker_user.id,
        user_email=checker_user.email,
        role=checker_user.role,
        action="EXCEPTION_APPROVED",
        entity="CASE_EXCEPTION",
        record_id=exc.id,
        old_value={"status": old_status},
        new_value={
            "status": "EXCEPTION_ACTIVE",
            "ttl_expires_at": exc.ttl_expires_at.isoformat(),
            "checker_notes": exc.checker_notes,
        },
        comment=f"Governance Admin (Checker) {checker_user.email} activated {exc.id}. TTL expires at {exc.ttl_expires_at.isoformat()}.",
    )
    _send_exception_email(
        db=db,
        recipient_email=exc.requester_email,
        subject=f"[ACTIVE] Exception Route {exc.id} Activated ({exc.ttl_hours}h TTL)",
        message=f"Governance Admin {checker_user.email} approved your single-case exception route {exc.id} for Case {exc.case_id}.",
        stage="EXCEPTION_ACTIVE",
        stage_label="Exception Route Active",
        exc_id=exc.id,
    )

    db.commit()
    db.refresh(exc)
    return exc


def resolve_effective_authority_chain(
    db: Session,
    case_id: str,
    decision_area_id: str,
) -> Dict[str, Any]:
    """
    Stage 5 — Runtime Workflow Resolver Hook:
    Runs runtime TTL expiration check, inspects case_exceptions for a valid non-expired
    EXCEPTION_ACTIVE / IN_APPROVAL override bound strictly to (case_id, decision_area_id),
    and falls back cleanly to the immutable Master DOA Matrix when none exists.
    """
    expire_stale_exceptions(db)

    doa = db.query(DOARecord).filter(DOARecord.id == decision_area_id).first()
    if not doa:
        raise HTTPException(status_code=404, detail=f"Decision Area #{decision_area_id} not found.")

    active_exc = (
        db.query(CaseException)
        .filter(
            CaseException.case_id == case_id,
            CaseException.decision_area_id == decision_area_id,
            CaseException.status.in_(list(ACTIVE_EXCEPTION_STATUSES)),
        )
        .order_by(CaseException.created_at.desc())
        .first()
    )

    if active_exc:
        formatted = format_case_exception(active_exc, db)
        return {
            "case_id": case_id,
            "decision_area_id": decision_area_id,
            "decision_area_title": doa.decision_area,
            "source": "EXCEPTION_OVERRIDE",
            "exception_active": True,
            "exception": formatted,
            "effective_chain": formatted["override_chain"],
        }

    baseline_info = parse_doa_baseline_chain(doa, db)
    return {
        "case_id": case_id,
        "decision_area_id": decision_area_id,
        "decision_area_title": doa.decision_area,
        "source": "MASTER_DOA_MATRIX",
        "exception_active": False,
        "exception": None,
        "effective_chain": baseline_info["steps"],
    }


def execute_override_step(
    db: Session,
    exc_id: str,
    actor: User,
    comment: Optional[str] = None,
) -> CaseException:
    """
    Stage 5 & 6 — Sequential Execution on Modified Chain & Atomic Closure:
    Executes the next pending step (P -> R -> E -> A) strictly in order.
    Halts immediately if TTL expired.
    When final Approver (A) completes sign-off, atomically transitions status to CONSUMED
    and queues post-facto Board ratification (Y) / regulatory notification (N) tasks.
    """
    expire_stale_exceptions(db)

    exc = db.query(CaseException).filter(CaseException.id == exc_id).first()
    if not exc:
        raise HTTPException(status_code=404, detail=f"Case Exception {exc_id} not found.")

    if exc.status == "EXPIRED":
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail=f"Exception {exc.id} has EXPIRED (TTL elapsed at {exc.ttl_expires_at}). Approval progression is halted.",
        )

    if exc.status not in ACTIVE_EXCEPTION_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Exception {exc.id} is not active (current status: {exc.status}).",
        )

    # Runtime TTL double-check
    now = utcnow()
    expires = _as_utc(exc.ttl_expires_at)
    if expires is not None and now > expires:
        expire_stale_exceptions(db)
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail=f"Exception {exc.id} exceeded TTL ({expires.isoformat()}) and transitioned to EXPIRED.",
        )

    if is_admin_role(actor.role) or actor.id in {exc.maker_id, exc.checker_id}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Three-Way SoD Lock: Administrators, Maker, and Checker are prohibited from signing off business approval steps.",
        )

    steps = json.loads(exc.override_chain or "[]")
    if not steps or exc.current_step_index >= len(steps):
        raise HTTPException(status_code=400, detail="All executable override steps have already been completed.")

    step = steps[exc.current_step_index]
    assigned_id = step.get("user_id")
    assigned_email = (step.get("user_email") or "").lower()
    if assigned_id is not None and assigned_id != actor.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Sequential Execution Lock: Step {step['step']} ({step['code']}) is assigned exclusively to {assigned_email}.",
        )
    if assigned_id is None and assigned_email and assigned_email != actor.email.lower():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Sequential Execution Lock: Step {step['step']} ({step['code']}) is assigned exclusively to {assigned_email}.",
        )

    # Mark step completed
    old_status = exc.status
    step["completed"] = True
    step["completed_at"] = now.isoformat()
    step["completed_by"] = actor.email
    step["decision_comment"] = comment or f"{step['code']} sign-off completed by {actor.full_name}"
    steps[exc.current_step_index] = step

    # Determine if final 'A' step was just completed
    remaining_pre_a_or_a = [
        s for idx, s in enumerate(steps)
        if idx > exc.current_step_index and s["code"] in {"P", "R", "E", "A"}
    ]

    exc.override_chain = json.dumps(steps)
    exc.current_step_index += 1
    exc.updated_at = now

    if step["code"] == "A" and not remaining_pre_a_or_a:
        # Atomic transition to CONSUMED + queue post-facto Y/N tasks
        post_tasks = json.loads(exc.post_audit_tasks or "[]")
        for s in steps[exc.current_step_index:]:
            if s["code"] in {"Y", "N"}:
                post_tasks.append(
                    {
                        "code": s["code"],
                        "task_type": "BOARD_RATIFICATION" if s["code"] == "Y" else "REGULATORY_NOTIFICATION",
                        "target_body": s.get("body"),
                        "assigned_email": s.get("user_email") or "board.secretariat@doa.local",
                        "status": "QUEUED_POST_FACTO",
                        "queued_at": now.isoformat(),
                    }
                )
        exc.post_audit_tasks = json.dumps(post_tasks)
        exc.status = "CONSUMED"
        db.flush()

        log_audit(
            db=db,
            user_id=actor.id,
            user_email=actor.email,
            role=actor.role,
            action="EXCEPTION_CONSUMED",
            entity="CASE_EXCEPTION",
            record_id=exc.id,
            old_value={"status": old_status, "step": step["step"], "code": step["code"]},
            new_value={
                "status": "CONSUMED",
                "final_approver": actor.email,
                "post_audit_tasks": post_tasks,
            },
            comment=f"Final approval (A) completed by {actor.email}. Exception {exc.id} marked CONSUMED with {len(post_tasks)} post-audit task(s) queued.",
        )
        _send_exception_email(
            db=db,
            recipient_email=exc.requester_email,
            subject=f"[CONSUMED] Case {exc.case_id} Approved Under Exception {exc.id}",
            message=f"Final approver {actor.email} signed off Case {exc.case_id}. Exception {exc.id} is now CONSUMED.",
            stage="CONSUMED",
            stage_label="Exception Consumed",
            exc_id=exc.id,
        )
    else:
        exc.status = "IN_APPROVAL"
        db.flush()
        log_audit(
            db=db,
            user_id=actor.id,
            user_email=actor.email,
            role=actor.role,
            action="EXCEPTION_STEP_EXECUTED",
            entity="CASE_EXCEPTION",
            record_id=exc.id,
            old_value={"status": old_status, "step": step["step"]},
            new_value={"status": exc.status, "completed_code": step["code"], "next_step_index": exc.current_step_index},
            comment=f"Step {step['step']} ({step['code']}) signed off by {actor.email}.",
        )

    db.commit()
    db.refresh(exc)
    return exc


def list_case_exceptions(
    db: Session,
    status_filter: Optional[str] = None,
    triage_sort: bool = True,
) -> List[Dict[str, Any]]:
    expire_stale_exceptions(db)
    q = db.query(CaseException)
    if status_filter and status_filter.upper() != "ALL":
        q = q.filter(CaseException.status == status_filter.upper())
    rows = q.all()
    if triage_sort:
        rows.sort(
            key=lambda r: (
                0 if r.status in {"ADMIN_TRIAGE", "PENDING_CHECKER", "EXCEPTION_ACTIVE", "IN_APPROVAL"} else 1,
                SLA_PRIORITY_ORDER.get(r.sla_priority or "NORMAL", 9),
                _as_utc(r.sla_due_at) or utcnow(),
            )
        )
    return [format_case_exception(r, db) for r in rows]


def get_exception_diff(db: Session, exc_id: str) -> Dict[str, Any]:
    expire_stale_exceptions(db)
    exc = db.query(CaseException).filter(CaseException.id == exc_id).first()
    if not exc:
        raise HTTPException(status_code=404, detail=f"Case Exception {exc_id} not found.")
    doa = db.query(DOARecord).filter(DOARecord.id == exc.decision_area_id).first()
    formatted = format_case_exception(exc, db)
    baseline_steps = formatted["baseline_chain"]
    override_steps = formatted["override_chain"]

    base_a = [s for s in baseline_steps if s.get("code") == "A"]
    over_a = [s for s in override_steps if s.get("code") == "A"]

    base_rank = max((s.get("tier_rank", 0) for s in base_a), default=0)
    over_rank = max((s.get("tier_rank", 0) for s in over_a), default=0)

    return {
        "exception": formatted,
        "decision_area_title": doa.decision_area if doa else f"DOA #{exc.decision_area_id}",
        "regulatory_mandated": exc.regulatory_mandated,
        "baseline_final_a_rank": base_rank,
        "override_final_a_rank": over_rank,
        "tier_delta": over_rank - base_rank,
        "baseline_steps": baseline_steps,
        "override_steps": override_steps,
    }


def list_eligible_business_candidates(db: Session) -> List[Dict[str, Any]]:
    """Return active non-admin business users eligible to appear in DOA override chains."""
    users = db.query(User).filter(User.is_active == True).order_by(User.full_name.asc()).all()
    candidates = []
    for u in users:
        if is_admin_role(u.role):
            continue
        if (getattr(u, "persona_type", "") or "").upper() == "AUDIT_READONLY":
            continue
        candidates.append(
            {
                "id": u.id,
                "email": u.email,
                "full_name": u.full_name,
                "role": u.role,
                "persona_type": u.persona_type,
                "designation": u.designation or u.persona_type,
                "department": u.department,
            }
        )
    return candidates
