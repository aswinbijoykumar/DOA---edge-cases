from datetime import datetime, timezone
from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    CheckConstraint,
    event,
    DDL,
)
from app.database.database import Base


def utcnow():
    return datetime.now(timezone.utc)


class GovernanceTierRank(Base):
    """
    Explicit ordered institutional governance hierarchy rank table
    used to enforce Hard-Stop Regulatory Mandate Lock (Regulatory Mandated = Y).
    Higher rank = higher institutional authority.
    """
    __tablename__ = "governance_tier_ranks"

    id = Column(Integer, primary_key=True, index=True)
    tier_code = Column(String(50), unique=True, nullable=False, index=True)
    tier_name = Column(String(120), nullable=False)
    rank_order = Column(Integer, nullable=False, index=True)
    aliases = Column(Text, nullable=False, default="[]")  # JSON list of designation/body keywords
    is_board_or_committee = Column(Boolean, default=False, nullable=False)
    description = Column(Text, nullable=True)


class CaseException(Base):
    """
    Single-case DOA Exception Override isolated from master DOA matrix tables.
    Strictly bound to one case_id and one decision_area_id with Maker-Checker dual control
    and Time-to-Live (TTL) auto-expiry.
    """
    __tablename__ = "case_exceptions"
    __table_args__ = (
        CheckConstraint(
            "maker_id IS NULL OR checker_id IS NULL OR maker_id != checker_id",
            name="ck_case_exceptions_maker_ne_checker",
        ),
        CheckConstraint(
            "ttl_hours >= 1 AND ttl_hours <= 72",
            name="ck_case_exceptions_ttl_range",
        ),
        CheckConstraint(
            "breach_reason IN ('THRESHOLD_EXCEEDED', 'APPROVER_UNAVAILABLE', 'EMERGENCY_CONTINGENCY', 'ENTITY_CARVEOUT')",
            name="ck_case_exceptions_breach_reason",
        ),
    )

    id = Column(String(50), primary_key=True, index=True)  # e.g. "CE-0001"
    case_id = Column(String(80), nullable=False, index=True)  # e.g. "CASE-2026-0001"
    decision_area_id = Column(String(50), ForeignKey("doa_records.id"), nullable=False, index=True)

    requester_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    requester_email = Column(String(255), nullable=False)

    breach_reason = Column(String(50), nullable=False)
    breach_details = Column(Text, nullable=True, default="{}")  # JSON details of breach
    requested_amount = Column(Float, nullable=True)
    currency = Column(String(10), nullable=False, default="USD")

    sla_priority = Column(String(20), nullable=False, default="HIGH")  # CRITICAL, HIGH, NORMAL
    sla_due_at = Column(DateTime(timezone=True), nullable=True)

    regulatory_mandated = Column(String(5), nullable=False, default="N")  # Y or N snapshot
    baseline_chain = Column(Text, nullable=False, default="[]")  # JSON ordered list of baseline steps
    override_chain = Column(Text, nullable=True, default="[]")  # JSON ordered list of override steps

    justification = Column(Text, nullable=False)
    evidence_filename = Column(String(255), nullable=True)
    evidence_sha256 = Column(String(64), nullable=True)  # Required before Maker submission

    ttl_hours = Column(Integer, nullable=False, default=48)
    ttl_expires_at = Column(DateTime(timezone=True), nullable=True)

    maker_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    maker_email = Column(String(255), nullable=True)
    maker_submitted_at = Column(DateTime(timezone=True), nullable=True)

    checker_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    checker_email = Column(String(255), nullable=True)
    checker_decided_at = Column(DateTime(timezone=True), nullable=True)
    checker_notes = Column(Text, nullable=True)

    # 6-Stage State Machine:
    # EXCEPTION_REQUESTED -> ADMIN_TRIAGE -> PENDING_CHECKER -> EXCEPTION_ACTIVE -> IN_APPROVAL -> CONSUMED / EXPIRED / REJECTED
    status = Column(String(40), nullable=False, default="ADMIN_TRIAGE", index=True)
    current_step_index = Column(Integer, nullable=False, default=0)
    post_audit_tasks = Column(Text, nullable=False, default="[]")  # JSON list of queued Y/N post-facto tasks

    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class IAMRoleRequest(Base):
    """
    Sys Admin IAM RBAC assignment request requiring Governance Admin dual-sign-off
    when granting DOA_ADMIN (DOA_ADMINISTRATOR) or GOVERNANCE_ADMIN (GOVERNANCE_TEAM).
    """
    __tablename__ = "iam_role_requests"
    __table_args__ = (
        CheckConstraint(
            "approved_by_id IS NULL OR requested_by_id != approved_by_id",
            name="ck_iam_role_req_dual_control",
        ),
    )

    id = Column(String(50), primary_key=True, index=True)  # e.g. "IAM-0001"
    target_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    target_email = Column(String(255), nullable=False)
    current_role = Column(String(50), nullable=False)
    requested_role = Column(String(50), nullable=False)
    requested_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    requested_by_email = Column(String(255), nullable=False)
    justification = Column(Text, nullable=False)
    status = Column(String(40), nullable=False, default="PENDING_GOVERNANCE_SIGNOFF")  # PENDING_GOVERNANCE_SIGNOFF, APPROVED, REJECTED
    approved_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    approved_by_email = Column(String(255), nullable=True)
    decision_notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    decided_at = Column(DateTime(timezone=True), nullable=True)


class SystemParameter(Base):
    """
    Configurable platform SLA & TTL parameters managed by Sys Admin.
    """
    __tablename__ = "system_parameters"

    param_key = Column(String(100), primary_key=True, index=True)
    param_value = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    updated_by = Column(String(255), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


# SQLite triggers enforcing maker_id != checker_id even against raw SQL mutations
_case_exc_insert_trigger = DDL(
    """
    CREATE TRIGGER IF NOT EXISTS trg_case_exceptions_maker_ne_checker_insert
    BEFORE INSERT ON case_exceptions
    FOR EACH ROW
    WHEN NEW.maker_id IS NOT NULL AND NEW.checker_id IS NOT NULL AND NEW.maker_id = NEW.checker_id
    BEGIN
        SELECT RAISE(ABORT, 'SOD_VIOLATION: maker_id cannot equal checker_id');
    END;
    """
)

_case_exc_update_trigger = DDL(
    """
    CREATE TRIGGER IF NOT EXISTS trg_case_exceptions_maker_ne_checker_update
    BEFORE UPDATE ON case_exceptions
    FOR EACH ROW
    WHEN NEW.maker_id IS NOT NULL AND NEW.checker_id IS NOT NULL AND NEW.maker_id = NEW.checker_id
    BEGIN
        SELECT RAISE(ABORT, 'SOD_VIOLATION: maker_id cannot equal checker_id');
    END;
    """
)

event.listen(
    CaseException.__table__,
    "after_create",
    _case_exc_insert_trigger.execute_if(dialect="sqlite"),
)
event.listen(
    CaseException.__table__,
    "after_create",
    _case_exc_update_trigger.execute_if(dialect="sqlite"),
)
