from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, EmailStr, Field

# Auth Schemas
class LoginRequest(BaseModel):
    email: str
    password: str

class ForgotPasswordRequest(BaseModel):
    email: str

class ForgotPasswordResponse(BaseModel):
    message: str
    email: str
    dev_otp: Optional[str] = None

class VerifyOtpRequest(BaseModel):
    email: str
    otp: str

class VerifyOtpResponse(BaseModel):
    message: str
    reset_token: str

class ResetPasswordRequest(BaseModel):
    email: str
    reset_token: str
    new_password: str

class ResetPasswordResponse(BaseModel):
    message: str
    success: bool



class Token(BaseModel):
    access_token: str
    token_type: str
    user_id: int
    email: str
    full_name: str
    role: str
    persona_type: Optional[str] = "FRONTEND_USER"
    designation: Optional[str] = None
    department: Optional[str] = None
    entity_id: Optional[str] = "ENT-BH-01"
    allowed_domains: Optional[str] = None
    permissions: Optional[Dict[str, Any]] = None

class UserResponse(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    persona_type: Optional[str] = "FRONTEND_USER"
    designation: Optional[str] = None
    department: Optional[str] = None
    reports_to: Optional[str] = None
    entity_id: Optional[str] = "ENT-BH-01"
    allowed_domains: Optional[str] = None
    permissions: Optional[Dict[str, Any]] = None
    is_active: bool

    class Config:
        from_attributes = True

# DOA Schemas
class DOABase(BaseModel):
    id: str
    parent_function: str
    function: str
    business_line: str
    category: str
    key_non_key: str = "Key"
    decision_area: str
    entity_id: Optional[str] = "ENT-BH-01"
    classification: Optional[str] = "Board-level DOA"
    shareholders: Optional[str] = ""
    board_of_directors: Optional[str] = ""
    subsidiary_board: Optional[str] = ""
    chairman: Optional[str] = ""
    board_committees: Optional[str] = ""
    board_committees_op: Optional[str] = ""
    board_committees2: Optional[str] = ""
    board_committees2_op: Optional[str] = ""
    gceo: Optional[str] = ""
    ceo: Optional[str] = ""
    mgmt_committees: Optional[str] = ""
    mgmt_committees_op: Optional[str] = ""
    mgmt_committees2: Optional[str] = ""
    mgmt_committees2_op: Optional[str] = ""
    c_level1: Optional[str] = ""
    c_level1_op: Optional[str] = ""
    c_level2: Optional[str] = ""
    c_level2_op: Optional[str] = ""
    comments: Optional[str] = ""
    regulatory: str = "N"
    composite_authority: str
    rationale: Optional[str] = ""
    status: str = "PUBLISHED"
    effective_date: Optional[str] = "2026-01-01"
    review_date: Optional[str] = "2027-01-01"
    policy_reference: Optional[str] = ""
    charter_section: Optional[str] = ""
    regulatory_requirement: Optional[str] = ""
    process_name: Optional[str] = ""
    attachments: Optional[str] = "[]"

class DOACreate(DOABase):
    pass

class DOARead(DOABase):
    current_version: int
    created_by: Optional[str] = "System"
    created_at: Optional[datetime] = None
    modified_by: Optional[str] = None
    modified_at: Optional[datetime] = None

    class Config:
        from_attributes = True

class DOAVersionRead(BaseModel):
    id: int
    doa_id: str
    version_number: int
    status: str
    effective_date: Optional[str]
    snapshot: Dict[str, Any]
    change_request_id: Optional[str]
    created_by: Optional[str]
    created_at: Optional[datetime]
    policy_reference: Optional[str] = ""
    charter_section: Optional[str] = ""
    regulatory_requirement: Optional[str] = ""

    class Config:
        from_attributes = True

# Change Request Schemas
class ChangeRequestCreate(BaseModel):
    request_type: str # ADD, MODIFY, DELETE, RETIRE
    doa_id: Optional[str] = None
    department: Optional[str] = None
    process: Optional[str] = None
    rationale: Optional[str] = None
    base_version: int = 1
    proposed_value: Dict[str, Any] = Field(default_factory=dict) # Contains fields proposed
    operational_impact: Optional[str] = None
    attachments: Optional[List[Dict[str, Any]]] = None
    # Supplementary BRD fields
    entity_id: Optional[str] = "ENT-BH-01"
    classification: Optional[str] = "Board-level DOA"
    exception_id: Optional[str] = None
    authoritative_source_ids: Optional[List[str]] = None
    linked_expenditure_limit_id: Optional[str] = None

class ActionDecision(BaseModel):
    comment: Optional[str] = None
    operational_impact: Optional[str] = None

class ChangeRequestRead(BaseModel):
    id: str
    request_type: str
    doa_id: Optional[str]
    requester_id: int
    requester_email: str
    department: Optional[str]
    process: Optional[str]
    rationale: Optional[str]
    base_version: int
    current_value: Optional[Dict[str, Any]] = None
    proposed_value: Dict[str, Any]
    status: str # DRAFT, SUBMITTED, APPROVED, REJECTED, PUBLISHED
    entity_id: Optional[str] = "ENT-BH-01"
    classification: Optional[str] = "Board-level DOA"
    exception_id: Optional[str] = None
    reviewer_id: Optional[int] = None
    reviewer_email: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    decision_comment: Optional[str] = None
    operational_impact: Optional[str] = None
    attachments: Optional[List[Dict[str, Any]]] = []
    created_at: Optional[datetime]
    submitted_at: Optional[datetime] = None
    published_at: Optional[datetime] = None

    class Config:
        from_attributes = True

# Diff Schemas
class FieldDiff(BaseModel):
    field: str
    field_label: str
    current_value: Any
    proposed_value: Any
    change_type: str # ADDED, MODIFIED, REMOVED, UNCHANGED

class DiffResponse(BaseModel):
    change_request_id: str
    request_type: str
    doa_id: Optional[str]
    base_version: int
    current_doa_version: Optional[int]
    is_stale: bool
    diffs: List[FieldDiff]

# Audit Log Schemas
class AuditLogRead(BaseModel):
    id: int
    user_id: Optional[int]
    user_email: str
    role: str
    action: str
    entity: str
    record_id: str
    timestamp: datetime
    old_value: Optional[Dict[str, Any]] = None
    new_value: Optional[Dict[str, Any]] = None
    comment: Optional[str] = None
    prev_hash: Optional[str] = None
    current_hash: Optional[str] = None

    class Config:
        from_attributes = True

# Dashboard Summary
class DashboardSummary(BaseModel):
    total_published: int
    total_doa_records: int
    key_decisions_count: int
    regulatory_mandated_count: int
    risk_records_count: int
    finance_records_count: int
    pending_requests: int
    approved_requests: int
    rejected_requests: int
    published_requests: int
    total_change_requests: int

# Governance Action Schemas
class GovernanceActionPayload(BaseModel):
    comment: Optional[str] = None
    stakeholders: Optional[List[str]] = None
    target_committee: Optional[str] = None
    reason: Optional[str] = None

# Chatbot Schemas
class ChatbotHistoryMessage(BaseModel):
    role: str
    content: str

class ChatbotContext(BaseModel):
    current_route: Optional[str] = None
    role: Optional[str] = None
    persona_type: Optional[str] = None

class ChatbotQueryRequest(BaseModel):
    message: str
    context: Optional[ChatbotContext] = None
    history: Optional[List[ChatbotHistoryMessage]] = None

class ChatbotSource(BaseModel):
    id: str
    title: str
    function: Optional[str] = None
    decision_area: Optional[str] = None
    details: Optional[str] = None
    authority_chain: Optional[str] = None
    regulatory: Optional[str] = None

class ChatbotAction(BaseModel):
    label: str
    action_type: str # "navigate" or "suggest_prompt"
    target: str

class ChatbotQueryResponse(BaseModel):
    response: str
    sources: List[ChatbotSource] = []
    suggested_actions: List[ChatbotAction] = []
    is_guardrail_triggered: bool = False


# Internal Company Email Notification Schemas
class InternalEmailRead(BaseModel):
    id: int
    recipient_email: str
    sender_name: str
    sender_email: str
    subject: str
    message: str
    body: Optional[str] = ""
    stage: str
    step_label: str
    stage_label: str
    cta_label: str
    target_tab: str
    cr_id: Optional[str] = None
    is_read: bool
    created_at: datetime

    class Config:
        from_attributes = True


class InternalEmailListResponse(BaseModel):
    emails: List[InternalEmailRead]
    unread_count: int
    total_count: int
