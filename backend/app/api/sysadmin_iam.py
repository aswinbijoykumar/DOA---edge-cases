from datetime import datetime, timezone
from typing import Any, Dict, List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.dependencies import (
    get_current_user,
    require_governance_admin_checker,
    require_sys_admin_custodian,
)
from app.core.rbac import ALL_ADMIN_ROLES, normalize_admin_role
from app.core.security import get_password_hash
from app.database.database import get_db
from app.database.exception_engine_models import IAMRoleRequest, SystemParameter
from app.database.models import HREmployee, User
from app.schemas.exception_engine_schemas import (
    HROOOSyncUpdateRequest,
    IAMRoleAssignRequest,
    IAMRoleSignoffRequest,
    IAMUserCreateRequest,
    SystemParameterUpdateRequest,
)
from app.services.audit_service import log_audit
from app.services.ttl_scheduler import get_scheduler_health, run_ttl_sweep_once

router = APIRouter(prefix="/sysadmin", tags=["Sys Admin Platform, IAM & Infrastructure"])

PRIVILEGED_ROLES_REQUIRING_SIGNOFF = {"DOA_ADMIN", "DOA_ADMINISTRATOR", "GOVERNANCE_ADMIN", "GOVERNANCE_TEAM"}
VALID_PLATFORM_ROLES = {
    "NORMAL_USER",
    "DOA_ADMIN",
    "DOA_ADMINISTRATOR",
    "GOVERNANCE_ADMIN",
    "GOVERNANCE_TEAM",
    "SYS_ADMIN",
    "SYSTEM_ADMINISTRATOR",
}


def _generate_iam_req_id(db: Session) -> str:
    count = db.query(IAMRoleRequest).count() + 1
    return f"IAM-{count:04d}"


@router.get("/iam/users")
def list_iam_users(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List provisioned users with their strict single RBAC role and persona metadata."""
    canon = normalize_admin_role(current_user.role)
    if canon not in {"SYS_ADMIN", "GOVERNANCE_ADMIN"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="IAM Directory access restricted to Sys Admin and Governance Admin.",
        )
    users = db.query(User).order_by(User.id.asc()).all()
    return [
        {
            "id": u.id,
            "email": u.email,
            "full_name": u.full_name,
            "role": u.role,
            "canonical_role": normalize_admin_role(u.role),
            "persona_type": u.persona_type,
            "designation": u.designation,
            "department": u.department,
            "entity_id": u.entity_id,
            "is_active": u.is_active,
        }
        for u in users
    ]


@router.post("/iam/users")
def provision_iam_user(
    payload: IAMUserCreateRequest,
    db: Session = Depends(get_db),
    sys_admin: User = Depends(require_sys_admin_custodian),
):
    """
    Sys Admin user provisioning.
    Granting DOA_ADMIN or GOVERNANCE_ADMIN directly is blocked — must use Governance Admin dual sign-off.
    """
    requested_role = (payload.role or "NORMAL_USER").strip().upper()
    if requested_role not in VALID_PLATFORM_ROLES:
        raise HTTPException(status_code=400, detail=f"Unsupported role '{requested_role}'.")

    if requested_role in PRIVILEGED_ROLES_REQUIRING_SIGNOFF:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Dual-Control IAM Lock: Provisioning or granting '{requested_role}' requires "
                f"Governance Admin dual-sign-off via /api/sysadmin/iam/role-requests."
            ),
        )

    existing = db.query(User).filter(User.email.ilike(payload.email.strip())).first()
    if existing:
        raise HTTPException(status_code=409, detail=f"User with email '{payload.email}' already exists.")

    new_user = User(
        email=payload.email.strip().lower(),
        hashed_password=get_password_hash(payload.password),
        full_name=payload.full_name.strip(),
        role=requested_role,
        persona_type=payload.persona_type or ("AUDIT_READONLY" if requested_role in {"SYS_ADMIN", "SYSTEM_ADMINISTRATOR"} else "FRONTEND_USER"),
        designation=payload.designation or "",
        department=payload.department or "Operations",
        entity_id=payload.entity_id or "ENT-BH-01",
        allowed_domains=payload.allowed_domains or "Finance",
        is_active=True,
    )
    db.add(new_user)
    db.flush()

    log_audit(
        db=db,
        user_id=sys_admin.id,
        user_email=sys_admin.email,
        role=sys_admin.role,
        action="IAM_USER_PROVISIONED",
        entity="USER",
        record_id=str(new_user.id),
        new_value={"email": new_user.email, "role": new_user.role, "persona_type": new_user.persona_type},
        comment=f"Sys Admin {sys_admin.email} provisioned user {new_user.email} with role {new_user.role}.",
    )
    db.commit()
    db.refresh(new_user)
    return {
        "id": new_user.id,
        "email": new_user.email,
        "full_name": new_user.full_name,
        "role": new_user.role,
        "persona_type": new_user.persona_type,
        "is_active": new_user.is_active,
    }


@router.get("/iam/role-requests")
def list_iam_role_requests(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    canon = normalize_admin_role(current_user.role)
    if canon not in {"SYS_ADMIN", "GOVERNANCE_ADMIN"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access forbidden: IAM role requests are restricted to Sys Admin and Governance Admin.",
        )
    reqs = db.query(IAMRoleRequest).order_by(IAMRoleRequest.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "target_user_id": r.target_user_id,
            "target_email": r.target_email,
            "current_role": r.current_role,
            "requested_role": r.requested_role,
            "requested_by_id": r.requested_by_id,
            "requested_by_email": r.requested_by_email,
            "justification": r.justification,
            "status": r.status,
            "approved_by_id": r.approved_by_id,
            "approved_by_email": r.approved_by_email,
            "decision_notes": r.decision_notes,
            "created_at": r.created_at,
            "decided_at": r.decided_at,
        }
        for r in reqs
    ]


@router.post("/iam/role-requests")
def request_iam_role_assignment(
    payload: IAMRoleAssignRequest,
    db: Session = Depends(get_db),
    sys_admin: User = Depends(require_sys_admin_custodian),
):
    """
    Sys Admin submits an RBAC role assignment request.
    - Enforces single administrative role policy (no user can hold multiple admin roles simultaneously).
    - Grants of DOA_ADMIN or GOVERNANCE_ADMIN stay PENDING_GOVERNANCE_SIGNOFF until Governance Admin signs off.
    - Non-privileged assignments apply immediately and log IAM_ROLE_CHANGED.
    """
    req_role = (payload.requested_role or "").strip().upper()
    if req_role not in VALID_PLATFORM_ROLES:
        raise HTTPException(status_code=400, detail=f"Invalid target role '{req_role}'.")

    # Reject multi-role comma strings attempting to hold >1 admin role simultaneously
    if "," in req_role:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Three-Way SoD Lock: A user cannot hold multiple administrative roles simultaneously.",
        )

    target = db.query(User).filter(User.id == payload.target_user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail=f"Target user #{payload.target_user_id} not found.")

    if target.id == sys_admin.id and req_role in PRIVILEGED_ROLES_REQUIRING_SIGNOFF:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Anti-Self-Elevation Lock: Sys Admin cannot request privileged DOA/Governance admin role for themselves.",
        )

    # Disallow switching directly from one admin role to another without Governance Admin dual-control review
    old_role = target.role
    if req_role in PRIVILEGED_ROLES_REQUIRING_SIGNOFF or old_role in ALL_ADMIN_ROLES:
        req_id = _generate_iam_req_id(db)
        iam_req = IAMRoleRequest(
            id=req_id,
            target_user_id=target.id,
            target_email=target.email,
            current_role=old_role,
            requested_role=req_role,
            requested_by_id=sys_admin.id,
            requested_by_email=sys_admin.email,
            justification=payload.justification.strip(),
            status="PENDING_GOVERNANCE_SIGNOFF",
            created_at=datetime.now(timezone.utc),
        )
        db.add(iam_req)
        db.flush()
        log_audit(
            db=db,
            user_id=sys_admin.id,
            user_email=sys_admin.email,
            role=sys_admin.role,
            action="IAM_ROLE_REQUESTED",
            entity="IAM_ROLE_REQUEST",
            record_id=req_id,
            old_value={"role": old_role, "target_email": target.email},
            new_value={"requested_role": req_role, "status": "PENDING_GOVERNANCE_SIGNOFF"},
            comment=f"Sys Admin requested role change {old_role} -> {req_role} for {target.email} (awaiting Governance Admin dual sign-off).",
        )
        db.commit()
        db.refresh(iam_req)
        return {
            "id": iam_req.id,
            "status": iam_req.status,
            "requires_governance_signoff": True,
            "target_email": target.email,
            "requested_role": req_role,
        }

    # Immediate update for non-privileged role changes
    target.role = req_role
    db.flush()
    log_audit(
        db=db,
        user_id=sys_admin.id,
        user_email=sys_admin.email,
        role=sys_admin.role,
        action="IAM_ROLE_CHANGED",
        entity="USER",
        record_id=str(target.id),
        old_value={"role": old_role},
        new_value={"role": req_role},
        comment=f"Sys Admin updated {target.email} role from {old_role} to {req_role}.",
    )
    db.commit()
    return {
        "status": "APPLIED",
        "requires_governance_signoff": False,
        "target_email": target.email,
        "new_role": req_role,
    }


@router.post("/iam/role-requests/{req_id}/signoff")
def governance_signoff_iam_role(
    req_id: str,
    payload: IAMRoleSignoffRequest,
    db: Session = Depends(get_db),
    gov_admin: User = Depends(require_governance_admin_checker),
):
    """Governance Admin dual-sign-off on privileged DOA_ADMIN / GOVERNANCE_ADMIN role assignments."""
    iam_req = db.query(IAMRoleRequest).filter(IAMRoleRequest.id == req_id).first()
    if not iam_req:
        raise HTTPException(status_code=404, detail=f"IAM Role Request {req_id} not found.")
    if iam_req.status != "PENDING_GOVERNANCE_SIGNOFF":
        raise HTTPException(status_code=400, detail=f"IAM request {req_id} is already '{iam_req.status}'.")
    if iam_req.requested_by_id == gov_admin.id:
        raise HTTPException(status_code=403, detail="Dual-Control Violation: Requester cannot sign off their own IAM request.")

    decision = (payload.decision or "").strip().upper()
    if decision not in {"APPROVE", "REJECT"}:
        raise HTTPException(status_code=400, detail="Decision must be 'APPROVE' or 'REJECT'.")
    if not payload.notes or not payload.notes.strip():
        raise HTTPException(status_code=400, detail="Mandatory sign-off notes are required.")

    now = datetime.now(timezone.utc)
    iam_req.approved_by_id = gov_admin.id
    iam_req.approved_by_email = gov_admin.email
    iam_req.decision_notes = payload.notes.strip()
    iam_req.decided_at = now

    if decision == "REJECT":
        iam_req.status = "REJECTED"
        db.flush()
        log_audit(
            db=db,
            user_id=gov_admin.id,
            user_email=gov_admin.email,
            role=gov_admin.role,
            action="IAM_ROLE_REJECTED",
            entity="IAM_ROLE_REQUEST",
            record_id=iam_req.id,
            old_value={"status": "PENDING_GOVERNANCE_SIGNOFF"},
            new_value={"status": "REJECTED", "requested_role": iam_req.requested_role},
            comment=payload.notes.strip(),
        )
        db.commit()
        return {"id": iam_req.id, "status": iam_req.status}

    target = db.query(User).filter(User.id == iam_req.target_user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target user no longer exists.")

    old_role = target.role
    target.role = iam_req.requested_role
    # Ensure persona_type reflects admin status cleanly without giving business proposer rights
    if normalize_admin_role(target.role) == "GOVERNANCE_ADMIN":
        target.persona_type = "REVIEWER"
    elif normalize_admin_role(target.role) == "DOA_ADMIN":
        target.persona_type = "APPROVER"
    iam_req.status = "APPROVED"
    db.flush()

    log_audit(
        db=db,
        user_id=gov_admin.id,
        user_email=gov_admin.email,
        role=gov_admin.role,
        action="IAM_ROLE_CHANGED",
        entity="USER",
        record_id=str(target.id),
        old_value={"role": old_role, "iam_request_id": iam_req.id},
        new_value={"role": target.role, "co_signed_by": gov_admin.email, "requested_by": iam_req.requested_by_email},
        comment=f"Governance Admin dual-sign-off activated role '{target.role}' for {target.email}. Notes: {payload.notes.strip()}",
    )
    db.commit()
    return {
        "id": iam_req.id,
        "status": iam_req.status,
        "target_email": target.email,
        "new_role": target.role,
    }


@router.get("/hr-ooo")
def list_hr_ooo_directory(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List HR / Active Directory Out-of-Office and vacancy routing status."""
    canon = normalize_admin_role(current_user.role)
    if canon not in {"SYS_ADMIN", "DOA_ADMIN", "GOVERNANCE_ADMIN"}:
        raise HTTPException(status_code=403, detail="HR Directory OOO view restricted to platform/governance administrators.")
    emps = db.query(HREmployee).order_by(HREmployee.emp_code.asc()).all()
    return [
        {
            "emp_code": e.emp_code,
            "full_name": e.full_name,
            "email": e.email,
            "designation": e.designation,
            "doa_designation_key": e.doa_designation_key,
            "department": e.department,
            "is_vacant": bool(e.is_vacant),
            "is_ooo": bool(getattr(e, "is_ooo", False)),
            "ooo_reason": getattr(e, "ooo_reason", None),
            "acting_authority_name": e.acting_authority_name,
            "acting_authority_email": e.acting_authority_email,
            "acting_valid_until": e.acting_valid_until,
            "last_synced_at": e.last_synced_at,
        }
        for e in emps
    ]


@router.post("/hr-ooo/sync")
def sync_hr_ooo_status(
    payload: HROOOSyncUpdateRequest,
    db: Session = Depends(get_db),
    sys_admin: User = Depends(require_sys_admin_custodian),
):
    """Sys Admin synchronizes HR / Active Directory OOO flag & acting delegate status."""
    emp = db.query(HREmployee).filter(HREmployee.emp_code == payload.emp_code).first()
    if not emp:
        raise HTTPException(status_code=404, detail=f"HR Employee '{payload.emp_code}' not found.")

    old_ooo = bool(getattr(emp, "is_ooo", False))
    emp.is_ooo = payload.is_ooo
    emp.ooo_reason = payload.ooo_reason
    emp.acting_authority_name = payload.acting_authority_name
    emp.acting_authority_email = payload.acting_authority_email
    emp.acting_valid_until = payload.acting_valid_until
    emp.last_synced_at = datetime.now(timezone.utc)
    db.flush()

    log_audit(
        db=db,
        user_id=sys_admin.id,
        user_email=sys_admin.email,
        role=sys_admin.role,
        action="HR_OOO_SYNCED",
        entity="HR_EMPLOYEE",
        record_id=emp.emp_code,
        old_value={"is_ooo": old_ooo},
        new_value={"is_ooo": emp.is_ooo, "acting_authority_email": emp.acting_authority_email},
        comment=f"Sys Admin synced HR/AD OOO state for {emp.full_name} ({emp.emp_code}): is_ooo={emp.is_ooo}.",
    )
    db.commit()
    return {"emp_code": emp.emp_code, "is_ooo": emp.is_ooo, "synced": True}


@router.get("/ttl-scheduler")
def get_ttl_scheduler_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    canon = normalize_admin_role(current_user.role)
    if canon not in {"SYS_ADMIN", "GOVERNANCE_ADMIN", "DOA_ADMIN"}:
        raise HTTPException(status_code=403, detail="Scheduler telemetry restricted to administrators.")
    return get_scheduler_health(db)


@router.post("/ttl-scheduler/sweep")
def trigger_manual_ttl_sweep(
    db: Session = Depends(get_db),
    sys_admin: User = Depends(require_sys_admin_custodian),
):
    """Sys Admin triggers an immediate TTL expiration sweep across active exceptions."""
    expired_count = run_ttl_sweep_once()
    return {
        "swept": True,
        "expired_count": expired_count,
        "health": get_scheduler_health(db),
    }


@router.get("/system-parameters")
def get_system_parameters(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    canon = normalize_admin_role(current_user.role)
    if canon not in {"SYS_ADMIN", "GOVERNANCE_ADMIN", "DOA_ADMIN"}:
        raise HTTPException(status_code=403, detail="System parameters restricted to administrators.")
    rows = db.query(SystemParameter).all()
    return {r.param_key: r.param_value for r in rows}


@router.put("/system-parameters")
def update_system_parameters(
    payload: SystemParameterUpdateRequest,
    db: Session = Depends(get_db),
    sys_admin: User = Depends(require_sys_admin_custodian),
):
    """Sys Admin updates platform-wide TTL and SLA thresholds."""
    updates = {k: v for k, v in payload.model_dump().items() if v is not None}
    if not updates:
        raise HTTPException(status_code=400, detail="No parameters supplied.")

    old_vals = {}
    for key, val in updates.items():
        row = db.query(SystemParameter).filter(SystemParameter.param_key == key).first()
        if row:
            old_vals[key] = row.param_value
            row.param_value = str(val)
            row.updated_by = sys_admin.email
            row.updated_at = datetime.now(timezone.utc)
        else:
            db.add(SystemParameter(param_key=key, param_value=str(val), updated_by=sys_admin.email))

    db.flush()
    log_audit(
        db=db,
        user_id=sys_admin.id,
        user_email=sys_admin.email,
        role=sys_admin.role,
        action="SYSTEM_PARAMETERS_UPDATED",
        entity="SYSTEM_PARAMETER",
        record_id="GLOBAL",
        old_value=old_vals,
        new_value=updates,
        comment=f"Sys Admin {sys_admin.email} updated SLA/TTL parameters.",
    )
    db.commit()
    rows = db.query(SystemParameter).all()
    return {r.param_key: r.param_value for r in rows}
