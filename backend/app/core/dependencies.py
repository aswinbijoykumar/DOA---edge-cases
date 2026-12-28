from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import jwt, JWTError
from sqlalchemy.orm import Session
from app.core.config import settings
from app.database.database import get_db
from app.database.models import User
from app.core.rbac import (
    assert_entity_write_access,
    DOA_ADMIN_ROLES,
    GOVERNANCE_ADMIN_ROLES,
    SYS_ADMIN_ROLES,
    normalize_admin_role,
)

security = HTTPBearer()

def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
) -> User:
    token = credentials.credentials
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        email: str = payload.get("sub")
        if email is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    user = db.query(User).filter(User.email == email).first()
    if user is None:
        raise credentials_exception
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Inactive user")
    return user

def require_roles(allowed_roles: list[str]):
    def role_checker(current_user: User = Depends(get_current_user)) -> User:
        # Keep backward compatibility: legacy "ADMIN" role has full admin rights.
        # Strict RBAC separation: SYSTEM_ADMINISTRATOR / SYS_ADMIN does NOT inherit DOA_ADMINISTRATOR or ADMIN!
        effective_roles = [current_user.role]
        canon = normalize_admin_role(current_user.role)
        if canon != current_user.role:
            effective_roles.append(canon)
        if current_user.persona_type:
            effective_roles.append(current_user.persona_type)
        if current_user.role == "ADMIN":
            effective_roles.extend(["SYSTEM_ADMINISTRATOR", "SYS_ADMIN", "DOA_ADMINISTRATOR", "DOA_ADMIN", "GOVERNANCE_TEAM", "GOVERNANCE_ADMIN", "NORMAL_USER"])
        elif current_user.role in DOA_ADMIN_ROLES:
            effective_roles.extend(["ADMIN", "DOA_ADMINISTRATOR", "DOA_ADMIN"])
        elif current_user.role in GOVERNANCE_ADMIN_ROLES:
            effective_roles.extend(["GOVERNANCE_TEAM", "GOVERNANCE_ADMIN"])
        elif current_user.role in SYS_ADMIN_ROLES:
            effective_roles.extend(["SYSTEM_ADMINISTRATOR", "SYS_ADMIN"])

        if not any(r in allowed_roles for r in effective_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access forbidden: required role in {allowed_roles}"
            )
        return current_user
    return role_checker


# Strict Three-Way Administrative Segregation of Duties Dependencies (Zero Cross-Inheritance)
def require_doa_admin_maker(current_user: User = Depends(get_current_user)) -> User:
    """Only DOA Admin (Maker) may draft exception routes or inspect Admin Triage Queue."""
    if normalize_admin_role(current_user.role) != "DOA_ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Three-Way SoD Violation: Only DOA Admin (Maker) is permitted to construct exception routes."
        )
    return current_user


def require_governance_admin_checker(current_user: User = Depends(get_current_user)) -> User:
    """Only Governance Admin (Checker) may approve/reject exception drafts or co-sign privileged IAM role grants."""
    if normalize_admin_role(current_user.role) != "GOVERNANCE_ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Three-Way SoD Violation: Only Governance Admin (Checker) is permitted to approve or reject exception routes."
        )
    return current_user


def require_sys_admin_custodian(current_user: User = Depends(get_current_user)) -> User:
    """Only Sys Admin (Custodian) may manage IAM provisioning, HR OOO sync, and TTL/SLA infrastructure."""
    if normalize_admin_role(current_user.role) != "SYS_ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Three-Way SoD Violation: Only Sys Admin is permitted to perform platform/IAM administration."
        )
    return current_user


def require_ledger_verifier(current_user: User = Depends(get_current_user)) -> User:
    """Governance Admin, Sys Admin, and Internal Audit Read-Only may verify cryptographic audit ledger integrity."""
    canon = normalize_admin_role(current_user.role)
    persona = (getattr(current_user, "persona_type", None) or "").upper()
    if canon in ["GOVERNANCE_ADMIN", "SYS_ADMIN"] or persona == "AUDIT_READONLY":
        return current_user
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Access forbidden: Ledger integrity verification requires Governance Admin, Sys Admin, or Internal Audit."
    )


def require_policy_manager(current_user: User = Depends(get_current_user)) -> User:
    """Governance Admin, DOA Admin, and Sys Admin may upload, update, or delete Policy Repository files."""
    canon = normalize_admin_role(current_user.role)
    if canon in {"GOVERNANCE_ADMIN", "DOA_ADMIN", "SYS_ADMIN", "ADMIN"}:
        return current_user
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Access forbidden: Policy Repository management requires Governance, DOA, or System Admin."
    )


def require_persona(allowed_personas: list[str]):
    def persona_checker(current_user: User = Depends(get_current_user)) -> User:
        # DOA_ADMINISTRATOR / ADMIN can oversee persona workflows; SYSTEM_ADMINISTRATOR / SYS_ADMIN cannot execute business workflows
        if current_user.role in ["ADMIN", "DOA_ADMIN", "DOA_ADMINISTRATOR"]:
            return current_user
        if current_user.role in ["SYS_ADMIN", "SYSTEM_ADMINISTRATOR"]:
            if "AUDIT_READONLY" in allowed_personas:
                return current_user
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access forbidden: System Administrator cannot execute business persona workflows"
            )
        user_persona = getattr(current_user, "persona_type", "FRONTEND_USER")
        if user_persona in allowed_personas:
            return current_user
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access forbidden: requires persona in {allowed_personas}"
        )
    return persona_checker

# Helper role dependencies (Strict Segregation of Duties)
require_admin = require_roles(["ADMIN", "DOA_ADMIN", "DOA_ADMINISTRATOR"])
require_doa_admin = require_roles(["ADMIN", "DOA_ADMIN", "DOA_ADMINISTRATOR"])
require_publisher = require_roles(["ADMIN", "DOA_ADMIN", "DOA_ADMINISTRATOR", "GOVERNANCE_ADMIN", "GOVERNANCE_TEAM"])
require_governance_or_admin = require_roles(["ADMIN", "DOA_ADMIN", "DOA_ADMINISTRATOR", "GOVERNANCE_ADMIN", "GOVERNANCE_TEAM", "REVIEWER"])
require_audit_viewer = require_roles(["ADMIN", "DOA_ADMIN", "DOA_ADMINISTRATOR", "SYS_ADMIN", "SYSTEM_ADMINISTRATOR", "GOVERNANCE_ADMIN", "GOVERNANCE_TEAM", "AUDIT_READONLY", "REVIEWER"])
require_system_admin = require_roles(["ADMIN", "SYS_ADMIN", "SYSTEM_ADMINISTRATOR"])

def require_approver_or_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role in ["ADMIN", "DOA_ADMIN", "DOA_ADMINISTRATOR"]:
        return current_user
    if current_user.role == "NORMAL_USER" and current_user.persona_type == "APPROVER":
        return current_user
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Access forbidden: requires Executive Approver or DOA Administrator authorization"
    )

def check_entity_write_access(target_entity_id: str, current_user: User) -> bool:
    """
    Acceptance Criteria (Section 6 & 4.4):
    Entity ownership prevents unauthorised cross-geography changes while permitting agreed read-only access.
    """
    assert_entity_write_access(target_entity_id, current_user)
    return True
