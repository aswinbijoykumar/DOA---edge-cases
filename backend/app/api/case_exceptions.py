import hashlib
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.core.dependencies import (
    get_current_user,
    require_doa_admin_maker,
    require_governance_admin_checker,
    require_ledger_verifier,
)
from app.database.database import get_db
from app.database.exception_engine_models import CaseException
from app.database.models import User
from app.schemas.exception_engine_schemas import (
    CaseExceptionIntakeRequest,
    CaseExceptionRead,
    CheckerDecisionRequest,
    EvaluateCaseRequest,
    EvaluateCaseResponse,
    ExecuteExceptionStepRequest,
    LedgerVerificationResponse,
    MakerDraftSubmitRequest,
)
from app.services import case_exception_service
from app.services.audit_service import verify_audit_ledger
from app.services.exception_guardrails import get_tier_table

router = APIRouter(prefix="/exceptions", tags=["DOA Exceptional Workflow Engine"])


@router.get("/tiers")
def list_governance_tier_ranks(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return ordered institutional governance hierarchy ranks from governance_tier_ranks."""
    return get_tier_table(db)


@router.get("/eligible-candidates")
def get_eligible_candidates(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return active non-admin business users eligible to appear in DOA override chains."""
    return case_exception_service.list_eligible_business_candidates(db)


@router.get("/ledger/verify", response_model=LedgerVerificationResponse)
def verify_cryptographic_ledger(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_ledger_verifier),
):
    """
    Recompute the entire SHA-256 hash chain over audit_logs and flag the exact
    log_id if any record has been tampered with.
    Accessible to Governance Admin, Sys Admin, and Internal Audit Read-Only.
    """
    return verify_audit_ledger(db)


@router.post("/upload-evidence")
async def upload_supporting_evidence(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """Compute SHA-256 digest over uploaded supporting documentation for Guardrail 4."""
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded supporting evidence file cannot be empty.")
    sha256_hex = hashlib.sha256(content).hexdigest()
    return {
        "filename": file.filename,
        "size_bytes": len(content),
        "evidence_sha256": sha256_hex,
    }


@router.post("/evaluate-case", response_model=EvaluateCaseResponse)
def evaluate_case_rules(
    payload: EvaluateCaseRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Stage 1: Evaluate a business case against DOA rules, limits, and HR OOO state."""
    return case_exception_service.evaluate_case_against_doa(db, payload, current_user)


@router.post("/intake", response_model=CaseExceptionRead)
def intake_exception_request(
    payload: CaseExceptionIntakeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Stage 1 -> 2: Submit Exception Request with breach tag & justification into Admin Triage Queue."""
    exc = case_exception_service.intake_case_exception(db, payload, current_user)
    return case_exception_service.format_case_exception(exc, db)


@router.get("/queue", response_model=List[CaseExceptionRead])
def list_exception_queue(
    status_filter: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    List case exceptions sorted by SLA urgency.
    Sys Admin is allowed read-only audit/ledger telemetry but blocked from operational exception actions.
    """
    return case_exception_service.list_case_exceptions(db, status_filter=status_filter, triage_sort=True)


@router.get("/resolve/{case_id}")
def resolve_case_authority_chain(
    case_id: str,
    decision_area_id: str = Query(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Stage 5 Runtime Workflow Resolver Hook:
    Checks for a live, non-expired EXCEPTION_ACTIVE / IN_APPROVAL override for case_id
    before falling back to the master DOA matrix.
    """
    return case_exception_service.resolve_effective_authority_chain(db, case_id, decision_area_id)


@router.get("/{exc_id}", response_model=CaseExceptionRead)
def get_case_exception(
    exc_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    case_exception_service.expire_stale_exceptions(db)
    exc = db.query(CaseException).filter(CaseException.id == exc_id).first()
    if not exc:
        raise HTTPException(status_code=404, detail=f"Case Exception {exc_id} not found.")
    return case_exception_service.format_case_exception(exc, db)


@router.get("/{exc_id}/diff")
def get_case_exception_diff(
    exc_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Side-by-side Baseline DOA Chain vs. Override Chain inspection for Checker review."""
    return case_exception_service.get_exception_diff(db, exc_id)


@router.post("/{exc_id}/maker-draft", response_model=CaseExceptionRead)
def maker_submit_exception_draft(
    exc_id: str,
    payload: MakerDraftSubmitRequest,
    db: Session = Depends(get_db),
    maker_user: User = Depends(require_doa_admin_maker),
):
    """
    Stage 3 (Maker Step): Restricted exclusively to DOA_ADMIN.
    Configures temporary override_chain, TTL (1-72h), SHA-256 evidence, and moves to PENDING_CHECKER.
    """
    exc = case_exception_service.submit_maker_draft(db, exc_id, payload, maker_user)
    return case_exception_service.format_case_exception(exc, db)


@router.post("/{exc_id}/checker-review", response_model=CaseExceptionRead)
def checker_review_exception_draft(
    exc_id: str,
    payload: CheckerDecisionRequest,
    db: Session = Depends(get_db),
    checker_user: User = Depends(require_governance_admin_checker),
):
    """
    Stage 4 (Checker Step): Restricted exclusively to GOVERNANCE_ADMIN.
    Enforces maker_id != checker_id and transitions to EXCEPTION_ACTIVE or REJECTED.
    """
    exc = case_exception_service.review_checker_decision(db, exc_id, payload, checker_user)
    return case_exception_service.format_case_exception(exc, db)


@router.post("/{exc_id}/execute-step", response_model=CaseExceptionRead)
def execute_case_exception_step(
    exc_id: str,
    payload: ExecuteExceptionStepRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Stage 5 & 6: Execute sequential override step (P -> R -> E -> A).
    Enforces TTL expiry check, excludes Admins/Maker/Checker, and atomically marks CONSUMED on final A.
    """
    exc = case_exception_service.execute_override_step(db, exc_id, current_user, payload.comment)
    return case_exception_service.format_case_exception(exc, db)
