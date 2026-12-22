from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class OverrideStepInput(BaseModel):
    step: Optional[int] = None
    code: str  # P, R, E, A, Y, N
    user_id: Optional[int] = None
    user_email: Optional[str] = None
    user_name: Optional[str] = None
    body: Optional[str] = None
    tier_code: Optional[str] = None


class EvaluateCaseRequest(BaseModel):
    case_id: Optional[str] = None
    decision_area_id: str
    requested_amount: Optional[float] = None
    currency: str = "USD"
    monetary_limit: Optional[float] = None
    approver_email: Optional[str] = None
    policy_conflict_reason: Optional[str] = None


class EvaluateCaseResponse(BaseModel):
    case_id: str
    decision_area_id: str
    decision_area_title: str
    regulatory_mandated: str
    allowed_standard_route: bool
    breach_detected: bool
    breach_reasons: List[str]
    primary_breach_reason: Optional[str] = None
    breach_details: Dict[str, Any] = Field(default_factory=dict)
    baseline_chain: List[Dict[str, Any]] = Field(default_factory=list)
    active_exception_id: Optional[str] = None
    active_exception_status: Optional[str] = None


class CaseExceptionIntakeRequest(BaseModel):
    case_id: str
    decision_area_id: str
    breach_reason: str  # THRESHOLD_EXCEEDED, APPROVER_UNAVAILABLE, EMERGENCY_CONTINGENCY, ENTITY_CARVEOUT
    breach_details: Optional[Dict[str, Any]] = None
    requested_amount: Optional[float] = None
    currency: str = "USD"
    justification: str
    evidence_filename: Optional[str] = None
    evidence_sha256: Optional[str] = None
    sla_priority: str = "HIGH"  # CRITICAL, HIGH, NORMAL


class MakerDraftSubmitRequest(BaseModel):
    breach_reason: str
    justification: str
    evidence_filename: Optional[str] = None
    evidence_sha256: str
    ttl_hours: int = Field(default=48, ge=1, le=72)
    override_chain: List[OverrideStepInput]


class CheckerDecisionRequest(BaseModel):
    decision: str  # APPROVE or REJECT
    notes: str


class ExecuteExceptionStepRequest(BaseModel):
    comment: Optional[str] = None


class CaseExceptionRead(BaseModel):
    id: str
    case_id: str
    decision_area_id: str
    decision_area_title: Optional[str] = None
    parent_function: Optional[str] = None
    requester_id: int
    requester_email: str
    breach_reason: str
    breach_details: Dict[str, Any] = Field(default_factory=dict)
    requested_amount: Optional[float] = None
    currency: str = "USD"
    sla_priority: str
    sla_due_at: Optional[datetime] = None
    regulatory_mandated: str
    baseline_chain: List[Dict[str, Any]] = Field(default_factory=list)
    override_chain: List[Dict[str, Any]] = Field(default_factory=list)
    justification: str
    evidence_filename: Optional[str] = None
    evidence_sha256: Optional[str] = None
    ttl_hours: int
    ttl_expires_at: Optional[datetime] = None
    remaining_seconds: Optional[int] = None
    maker_id: Optional[int] = None
    maker_email: Optional[str] = None
    maker_submitted_at: Optional[datetime] = None
    checker_id: Optional[int] = None
    checker_email: Optional[str] = None
    checker_decided_at: Optional[datetime] = None
    checker_notes: Optional[str] = None
    status: str
    current_step_index: int = 0
    post_audit_tasks: List[Dict[str, Any]] = Field(default_factory=list)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class LedgerVerificationResponse(BaseModel):
    valid: bool
    total_records: int
    verified_records: int
    tampered_log_id: Optional[int] = None
    tamper_reason: Optional[str] = None
    head_hash: str
    verified_at: str


class IAMUserCreateRequest(BaseModel):
    email: str
    full_name: str
    password: str = "User@123"
    role: str = "NORMAL_USER"  # Direct provisioning blocked for DOA_ADMIN/GOVERNANCE_ADMIN -> must use dual signoff
    persona_type: str = "FRONTEND_USER"
    designation: Optional[str] = ""
    department: Optional[str] = "Operations"
    entity_id: str = "ENT-BH-01"
    allowed_domains: Optional[str] = "Finance"


class IAMRoleAssignRequest(BaseModel):
    target_user_id: int
    requested_role: str
    justification: str


class IAMRoleSignoffRequest(BaseModel):
    decision: str  # APPROVE or REJECT
    notes: str


class HROOOSyncUpdateRequest(BaseModel):
    emp_code: str
    is_ooo: bool
    ooo_reason: Optional[str] = None
    acting_authority_name: Optional[str] = None
    acting_authority_email: Optional[str] = None
    acting_valid_until: Optional[str] = None


class SystemParameterUpdateRequest(BaseModel):
    default_ttl_hours: Optional[int] = Field(default=None, ge=1, le=72)
    sla_critical_hours: Optional[int] = Field(default=None, ge=1, le=72)
    sla_high_hours: Optional[int] = Field(default=None, ge=1, le=168)
    sla_normal_hours: Optional[int] = Field(default=None, ge=1, le=336)
    ttl_sweep_interval_seconds: Optional[int] = Field(default=None, ge=5, le=3600)
