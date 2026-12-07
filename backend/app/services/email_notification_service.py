from datetime import datetime, timedelta, timezone
import json
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.core.rbac import get_allowed_domains
from app.database.models import ChangeRequest, InternalEmail, User


def _parse_proposed(cr: ChangeRequest) -> Dict[str, Any]:
    if not getattr(cr, "proposed_value", None):
        return {}
    if isinstance(cr.proposed_value, dict):
        return cr.proposed_value
    try:
        parsed = json.loads(cr.proposed_value)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def _get_cr_domain(cr: ChangeRequest) -> str:
    proposed = _parse_proposed(cr)
    raw = (
        proposed.get("parent_function")
        or proposed.get("function")
        or getattr(cr, "department", None)
        or "Finance"
    )
    return "Risk" if "risk" in str(raw).lower() else "Finance"


def _get_cr_decision_label(cr: ChangeRequest) -> str:
    proposed = _parse_proposed(cr)
    base = (
        proposed.get("decision_area")
        or proposed.get("decisionArea")
        or getattr(cr, "process", None)
        or f"Change Request {cr.id}"
    )
    if getattr(cr, "doa_id", None):
        return f"{base} (#{cr.doa_id})"
    return str(base)


def _actor_display(actor: User) -> str:
    designation = getattr(actor, "designation", None)
    name = getattr(actor, "full_name", None) or getattr(actor, "email", "Governance User")
    if designation:
        return f"{name} ({designation})"
    return name


def _resolve_recipients(
    db: Session,
    cr: ChangeRequest,
    *,
    include_requester: bool,
    include_reviewers: bool,
    include_approvers: bool,
    include_governance: bool,
    exclude_email: Optional[str] = None,
) -> List[str]:
    domain = _get_cr_domain(cr).lower()
    excluded = exclude_email.strip().lower() if exclude_email else None
    requester_email = (getattr(cr, "requester_email", None) or "").strip()

    seen_lower = set()
    recipients: List[str] = []

    def add_email(raw_email: Optional[str]) -> None:
        if not raw_email:
            return
        clean = raw_email.strip()
        lower = clean.lower()
        if not clean or lower == excluded or lower in seen_lower:
            return
        seen_lower.add(lower)
        recipients.append(clean)

    if include_requester and requester_email:
        add_email(requester_email)

    users = db.query(User).filter(User.is_active == True).all()  # noqa: E712
    for user in users:
        role = getattr(user, "role", "NORMAL_USER") or "NORMAL_USER"
        persona = getattr(user, "persona_type", None) or "FRONTEND_USER"

        # Skip non-actionable roles unless already added as explicit requester above
        if role == "SYSTEM_ADMINISTRATOR" or persona == "AUDIT_READONLY":
            continue

        allowed = [str(d).strip().lower() for d in get_allowed_domains(user)]
        in_domain = domain in allowed or "all" in allowed

        should_include = False
        if include_reviewers and persona in [
            "PROCESS_OWNER",
            "DEPT_OWNER",
            "AUTHORITY_OWNER",
            "REVIEWER",
        ] and in_domain:
            should_include = True

        if include_approvers and (
            persona == "APPROVER" or role in ["DOA_ADMINISTRATOR", "ADMIN"]
        ) and in_domain:
            should_include = True

        if include_governance and role in ["GOVERNANCE_TEAM", "DOA_ADMINISTRATOR", "ADMIN"]:
            should_include = True

        if should_include:
            add_email(user.email)

    return recipients


def _enqueue_emails(
    db: Session,
    recipients: List[str],
    *,
    sender_name: str = "DOA Workflow Engine",
    sender_email: str = "noreply-doa@pronexus-governance.com",
    subject: str,
    message: str,
    body: str,
    stage: str,
    step_label: str,
    stage_label: str,
    cta_label: str,
    target_tab: str,
    cr_id: Optional[str],
) -> List[InternalEmail]:
    rows: List[InternalEmail] = []
    for recipient in recipients:
        row = InternalEmail(
            recipient_email=recipient,
            sender_name=sender_name,
            sender_email=sender_email,
            subject=subject,
            message=message,
            body=body,
            stage=stage,
            step_label=step_label,
            stage_label=stage_label,
            cta_label=cta_label,
            target_tab=target_tab,
            cr_id=cr_id,
            is_read=False,
        )
        db.add(row)
        rows.append(row)
    return rows


def notify_proposal_submitted(
    db: Session, cr: ChangeRequest, actor: User
) -> List[InternalEmail]:
    """Stage 1: Notify reviewers, approvers, and Governance Team when a proposal is submitted."""
    try:
        domain = _get_cr_domain(cr)
        decision_label = _get_cr_decision_label(cr)
        recipients = _resolve_recipients(
            db,
            cr,
            include_requester=False,
            include_reviewers=True,
            include_approvers=True,
            include_governance=True,
            exclude_email=actor.email,
        )
        return _enqueue_emails(
            db,
            recipients,
            subject=f"Decision Area Added With Your Role — {cr.id}",
            message="A decision area has been added with your role in it - click here to view and action",
            body=(
                f"A new {cr.request_type} proposal ({cr.id} · {decision_label}) in {domain} "
                f"was submitted by {_actor_display(actor)} and requires review/action from authorities in scope."
            ),
            stage="STAGE_1_SUBMITTED",
            step_label="1st Email",
            stage_label="Proposal Submitted",
            cta_label="Click here to view and action",
            target_tab="queue",
            cr_id=cr.id,
        )
    except Exception as exc:
        print(f"[EMAIL NOTIFICATION] Stage 1 dispatch error for {getattr(cr, 'id', '?')}: {exc}")
        return []


def notify_chain_action(
    db: Session,
    cr: ChangeRequest,
    actor: User,
    outcome: str = "approved",
    action_detail: str = "reviewed their role",
    comment: Optional[str] = None,
) -> List[InternalEmail]:
    """Stage 2: Notify requester and authority chain participants when an actor approves/rejects."""
    try:
        norm_outcome = "rejected" if str(outcome).lower() == "rejected" else "approved"
        decision_label = _get_cr_decision_label(cr)
        actor_label = _actor_display(actor)
        recipients = _resolve_recipients(
            db,
            cr,
            include_requester=True,
            include_reviewers=True,
            include_approvers=True,
            include_governance=False,
            exclude_email=actor.email,
        )
        body_text = (
            f"{actor_label} {action_detail} for {decision_label} ({cr.id})."
        )
        if comment and str(comment).strip():
            body_text += f"\n\nRemark: {str(comment).strip()}"

        return _enqueue_emails(
            db,
            recipients,
            subject=f"Authority Chain Update — {cr.id} ({norm_outcome.title()})",
            message=f"{actor_label} has {norm_outcome} their role in the decision area",
            body=body_text,
            stage="STAGE_2_CHAIN_UPDATE",
            step_label="2nd Email",
            stage_label="Proposal Rejected" if norm_outcome == "rejected" else "Authority Chain Update",
            cta_label="View in Change Queue",
            target_tab="queue",
            cr_id=cr.id,
        )
    except Exception as exc:
        print(f"[EMAIL NOTIFICATION] Stage 2 dispatch error for {getattr(cr, 'id', '?')}: {exc}")
        return []


def notify_all_authorities_approved(
    db: Session, cr: ChangeRequest, actor: User
) -> List[InternalEmail]:
    """Stage 3: Notify requester, authority chain, and Governance Team upon final authority approval."""
    try:
        decision_label = _get_cr_decision_label(cr)
        actor_label = _actor_display(actor)
        recipients = _resolve_recipients(
            db,
            cr,
            include_requester=True,
            include_reviewers=True,
            include_approvers=True,
            include_governance=True,
            exclude_email=None,
        )
        return _enqueue_emails(
            db,
            recipients,
            subject=f"All Authorities Approved — {cr.id}",
            message="All people in the authority chain have approved",
            body=(
                f"All required authorities in the chain have approved {decision_label} ({cr.id}), "
                f"finalized by {actor_label}. It is now routed to Governance for final publication."
            ),
            stage="STAGE_3_ALL_APPROVED",
            step_label="3rd Email",
            stage_label="All Approved",
            cta_label="Inspect Approved Proposal",
            target_tab="queue",
            cr_id=cr.id,
        )
    except Exception as exc:
        print(f"[EMAIL NOTIFICATION] Stage 3 dispatch error for {getattr(cr, 'id', '?')}: {exc}")
        return []


def notify_proposal_published(
    db: Session, cr: ChangeRequest, actor: User
) -> List[InternalEmail]:
    """Stage 4: Notify all participants when Governance publishes the decision area to the final DOA."""
    try:
        decision_label = _get_cr_decision_label(cr)
        actor_label = _actor_display(actor)
        recipients = _resolve_recipients(
            db,
            cr,
            include_requester=True,
            include_reviewers=True,
            include_approvers=True,
            include_governance=True,
            exclude_email=None,
        )
        return _enqueue_emails(
            db,
            recipients,
            sender_name="Governance Secretariat",
            sender_email="governance@pronexus-governance.com",
            subject=f"Final DOA Published — {decision_label}",
            message=f'The decision area "{decision_label}" has now been approved by Governance and published to the final DOA',
            body=(
                f"Governance ({actor_label}) has approved and published {decision_label} ({cr.id}) "
                f"to the active Delegation of Authority Matrix."
            ),
            stage="STAGE_4_PUBLISHED",
            step_label="4th Email",
            stage_label="Published to DOA",
            cta_label="View in Final DOA Matrix",
            target_tab="search",
            cr_id=cr.id,
        )
    except Exception as exc:
        print(f"[EMAIL NOTIFICATION] Stage 4 dispatch error for {getattr(cr, 'id', '?')}: {exc}")
        return []


def seed_internal_emails(db: Session) -> int:
    """Populate realistic synthesized Company Mail notifications when internal_emails is empty."""
    if db.query(InternalEmail).count() > 0:
        return 0

    users = db.query(User).filter(User.is_active == True).all()  # noqa: E712
    if not users:
        return 0

    now = datetime.now(timezone.utc)
    inserted = 0

    for user in users:
        user_name = getattr(user, "full_name", None) or user.email
        user_role = (
            getattr(user, "designation", None)
            or getattr(user, "persona_type", None)
            or user.role
            or "Authority Custodian"
        )
        domains = [str(d).strip().lower() for d in get_allowed_domains(user)]
        is_risk_only = domains == ["risk"]

        if is_risk_only:
            cr_ref = "CR-2026-002"
            decision_label = "Approve wholesale single obligor credit limit (#301)"
            domain = "Risk"
            actor_name = "Nadia Al-Khalifa (Head of Enterprise Credit & Risk)"
        else:
            cr_ref = "CR-2026-001"
            decision_label = "Approve increase or reduction of share capital (#225)"
            domain = "Finance"
            actor_name = "Marcus Vance (Head of Finance)"

        samples = [
            InternalEmail(
                recipient_email=user.email,
                sender_name="DOA Workflow Engine",
                sender_email="noreply-doa@pronexus-governance.com",
                subject=f"Decision Area Added With Your Role — {cr_ref}",
                message="A decision area has been added with your role in it - click here to view and action",
                body=(
                    f"Hi {user_name},\n\n"
                    f"A DOA proposal ({cr_ref} · {decision_label}) in {domain} includes your role "
                    f"({user_role}) in the authority chain and is awaiting review or action."
                ),
                stage="STAGE_1_SUBMITTED",
                step_label="1st Email",
                stage_label="Proposal Submitted",
                cta_label="Click here to view and action",
                target_tab="queue",
                cr_id=cr_ref,
                is_read=False,
                created_at=now - timedelta(minutes=18),
            ),
            InternalEmail(
                recipient_email=user.email,
                sender_name="DOA Workflow Engine",
                sender_email="noreply-doa@pronexus-governance.com",
                subject=f"Authority Chain Update — {cr_ref} (Approved)",
                message=f"{actor_name} has approved their role in the decision area",
                body=(
                    f"Hi {user_name},\n\n"
                    f"{actor_name} has approved their role for {decision_label} ({cr_ref}) "
                    f"and routed the proposal to the next authority in sequence."
                ),
                stage="STAGE_2_CHAIN_UPDATE",
                step_label="2nd Email",
                stage_label="Authority Chain Update",
                cta_label="View in Change Queue",
                target_tab="queue",
                cr_id=cr_ref,
                is_read=False,
                created_at=now - timedelta(hours=1, minutes=12),
            ),
            InternalEmail(
                recipient_email=user.email,
                sender_name="DOA Workflow Engine",
                sender_email="noreply-doa@pronexus-governance.com",
                subject="All Authorities Approved — CR-2026-004",
                message="All people in the authority chain have approved",
                body=(
                    f"Hi {user_name},\n\n"
                    f"All required authorities in the chain have approved Capital Expenditure & Asset "
                    f"Disposal Authority (#240) (CR-2026-004). It has been routed to Governance for final publication."
                ),
                stage="STAGE_3_ALL_APPROVED",
                step_label="3rd Email",
                stage_label="All Approved",
                cta_label="Inspect Approved Proposal",
                target_tab="queue",
                cr_id="CR-2026-004",
                is_read=True,
                created_at=now - timedelta(hours=4, minutes=30),
            ),
            InternalEmail(
                recipient_email=user.email,
                sender_name="Governance Secretariat",
                sender_email="governance@pronexus-governance.com",
                subject="Final DOA Published — Approval of Bank Mandates (#231)",
                message='The decision area "Approval of Bank Mandates (#231)" has now been approved by Governance and published to the final DOA',
                body=(
                    f"Hi {user_name},\n\n"
                    f"Governance has approved and published Approval of Bank Mandates (#231) "
                    f"to the live Master Delegation of Authority Matrix."
                ),
                stage="STAGE_4_PUBLISHED",
                step_label="4th Email",
                stage_label="Published to DOA",
                cta_label="View in Final DOA Matrix",
                target_tab="search",
                cr_id=None,
                is_read=True,
                created_at=now - timedelta(days=1, hours=2),
            ),
        ]

        for row in samples:
            db.add(row)
            inserted += 1

    db.commit()
    return inserted
