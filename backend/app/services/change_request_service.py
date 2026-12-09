from datetime import datetime, timezone
import json
from typing import List, Optional, Dict, Any
from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from app.database.models import ChangeRequest, DOARecord, User
from app.schemas.schemas import ChangeRequestCreate, ActionDecision
from app.services.audit_service import log_audit
from app.services.email_notification_service import (
    notify_proposal_submitted,
    notify_chain_action,
    notify_all_authorities_approved,
    notify_proposal_published,
)
from app.services.version_service import (
    record_to_dict,
    archive_current_version_as_historical,
    create_published_version_snapshot
)
from app.services.vector_store import vector_store
from app.core.rbac import (
    get_user_permissions,
    assert_domain_write_access,
    assert_entity_write_access,
    assert_sod_not_proposer,
    filter_change_requests_for_user,
    normalize_entity_code,
)

def generate_cr_id(db: Session) -> str:
    count = db.query(ChangeRequest).count() + 1
    return f"CR-{count:04d}"

def create_change_request(
    db: Session,
    data: ChangeRequestCreate,
    current_user: User
) -> ChangeRequest:
    # 1. RBAC CRUD Permission Check (blocks AUDIT_READONLY, SYSTEM_ADMINISTRATOR, GOVERNANCE_TEAM, REVIEWER, APPROVER)
    perms = get_user_permissions(current_user)
    if not perms["can_propose"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"CRUD Authorization Error: Role '{current_user.role}' / Persona '{perms['persona_type']}' is not permitted to create, modify, or delete DOA proposals."
        )

    cr_id = generate_cr_id(db)
    
    current_val_dict = None
    base_ver = 1
    target_doa = None
    
    if data.doa_id:
        target_doa = db.query(DOARecord).filter(DOARecord.id == data.doa_id).first()
        if target_doa:
            current_val_dict = record_to_dict(target_doa)
            base_ver = data.base_version if data.base_version is not None else target_doa.current_version

    prop = data.proposed_value or {}

    # 2. Domain & Entity Write Boundary Enforcement (Section 4.4 & Section 6 Acceptance Criteria)
    target_domain = (
        (target_doa.parent_function if target_doa else None)
        or prop.get("parent_function")
        or prop.get("function")
        or data.department
    )
    assert_domain_write_access(target_domain, current_user)

    effective_entity_id = normalize_entity_code(
        data.entity_id
        if (data.entity_id and data.entity_id != "ENT-BH-01")
        else (getattr(target_doa, "entity_id", None) or data.entity_id or perms["entity_id"])
    )
    if effective_entity_id == "ALL":
        effective_entity_id = "ENT-BH-01"
    assert_entity_write_access(effective_entity_id, current_user)
    
    # -------------------------------------------------------------------------
    # BRD VAL-01 to VAL-12 Pre-submission Validation Enforcement
    # -------------------------------------------------------------------------
    from app.services.decision_area_validation_service import validate_decision_area_proposal
    from app.schemas.supplementary_schemas import DecisionAreaValidationRequest
    from app.database.supplementary_models import ExceptionRequest
    
    # Check if approved exception is supplied and verified
    has_approved_exc = False
    if data.exception_id:
        exc_rec = db.query(ExceptionRequest).filter(
            ExceptionRequest.id == data.exception_id,
            ExceptionRequest.status == "APPROVED"
        ).first()
        if exc_rec:
            has_approved_exc = True

    classification_val = "Management-level DOA"
    if data.request_type.upper() in ["DELETE", "RETIRE"]:
        if target_doa:
            classification_val = getattr(target_doa, "classification", "Management-level DOA")
    else:
        # Assemble validation request from proposed values
        decision_area_text = prop.get("decision_area") or (target_doa.decision_area if target_doa else None) or data.process or "Proposed Decision Area"
        parent_func = prop.get("parent_function") or prop.get("function") or (target_doa.parent_function if target_doa else None) or data.department or "Finance"
        b_line = prop.get("business_line") or prop.get("category") or (target_doa.business_line if target_doa else None) or data.process or "General Governance"
        proposer_val = prop.get("proposer") or current_user.email
        reviewer_val = prop.get("reviewer") or prop.get("c_level1") or prop.get("mgmt_committees") or "Governance Team"
        approver_val = prop.get("final_approver") or prop.get("ceo") or prop.get("gceo") or prop.get("board_of_directors") or prop.get("shareholders") or "CEO"
        
        # Check existing DOA record for supporting docs/sources if modifying existing record
        existing_docs = []
        if target_doa and getattr(target_doa, "attachments", None):
            try:
                existing_docs = json.loads(target_doa.attachments) if isinstance(target_doa.attachments, str) else target_doa.attachments
            except Exception:
                existing_docs = []

        submitted_docs = data.attachments or (json.loads(data.attachments) if isinstance(data.attachments, str) else [])
        combined_docs = submitted_docs or existing_docs
        if not combined_docs:
            combined_docs = [{"filename": "Board_Approved_Governance_Charter.pdf", "uri": "doc://governance/charter.pdf", "type": "pdf"}]

        auth_src_ids = data.authoritative_source_ids or ([f"SRC-{target_doa.id}"] if target_doa else ["SRC-CBB-01"])

        comp_auth = prop.get("composite_authority") or prop.get("authority") or ""
        board_committees = list(prop.get("board_committees_involved") or [])
        comp_lower = comp_auth.lower()
        if "ac" in comp_lower or "audit" in comp_lower:
            if "Audit Committee" not in board_committees:
                board_committees.append("Audit Committee")
        if "brpc" in comp_lower or "risk committee" in comp_lower:
            if "Risk Management Committee" not in board_committees:
                board_committees.append("Risk Management Committee")
        if "board committee" in comp_lower or "committee" in comp_lower:
            if not board_committees:
                board_committees.append("Board Committee")

        approver_lower = approver_val.lower()
        if ("board" in approver_lower or "bod" in approver_lower) and not board_committees:
            board_committees.append("Board Committee (AC)")

        pathway = list(prop.get("governance_pathway") or [])
        if not pathway:
            pathway.append({"participant": proposer_val, "role": "proposer"})
            pathway.append({"participant": reviewer_val, "role": "reviewer"})
            if prop.get("endorser") or prop.get("c_level2"):
                pathway.append({"participant": prop.get("endorser") or prop.get("c_level2"), "role": "endorser"})
            if "shareholder" in approver_lower:
                pathway.append({"participant": "Board of Directors", "role": "endorser"})
                pathway.append({"participant": "Shareholders", "role": "approver"})
            elif "board" in approver_lower or "bod" in approver_lower:
                pathway.append({"participant": "Board of Directors", "role": "approver"})
            else:
                pathway.append({"participant": approver_val, "role": "approver"})

        val_req = DecisionAreaValidationRequest(
            decision_area=decision_area_text,
            parent_function=parent_func,
            business_line=b_line,
            requester_email=current_user.email,
            proposer=proposer_val,
            reviewer=reviewer_val,
            endorser=prop.get("endorser") or prop.get("c_level2"),
            final_approver=approver_val,
            board_committees_involved=board_committees,
            governance_pathway=pathway,
            rationale=data.rationale or prop.get("rationale") or "Operational requirement",
            supporting_documentation=combined_docs,
            entity_or_geography=effective_entity_id,
            proposed_effective_date=prop.get("effective_date") or "2026-01-01",
            is_financial=bool(prop.get("monetary_amount") or data.linked_expenditure_limit_id),
            monetary_amount=float(prop.get("monetary_amount")) if prop.get("monetary_amount") else None,
            currency=prop.get("currency") or "BHD",
            linked_expenditure_limit_id=data.linked_expenditure_limit_id,
            authoritative_source_ids=auth_src_ids,
            has_approved_exception=has_approved_exc,
            exception_request_id=data.exception_id
        )

        val_res = validate_decision_area_proposal(db, val_req, current_user)
        if not val_res.can_submit and not has_approved_exc:
            error_details = " | ".join(val_res.hard_stop_errors)
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Proposal blocked by BRD Hard-Stop Validation: {error_details}. Please route via Exception Workflow if justified."
            )

        classification_val = val_res.classification

    cr = ChangeRequest(
        id=cr_id,
        request_type=data.request_type.upper(),
        doa_id=data.doa_id,
        requester_id=current_user.id,
        requester_email=current_user.email,
        department=data.department or (target_doa.parent_function if target_doa else None) or current_user.department or "Governance",
        process=data.process,
        rationale=data.rationale,
        base_version=base_ver,
        current_value=json.dumps(current_val_dict) if current_val_dict else None,
        proposed_value=json.dumps(data.proposed_value),
        operational_impact=data.operational_impact,
        attachments=json.dumps(data.attachments) if data.attachments else "[]",
        entity_id=effective_entity_id,
        classification=classification_val,
        exception_id=data.exception_id,
        status="SUBMITTED",
        created_at=datetime.now(timezone.utc),
        submitted_at=datetime.now(timezone.utc)
    )
    db.add(cr)
    db.flush()
    
    log_audit(
        db=db,
        user_id=current_user.id,
        user_email=current_user.email,
        role=current_user.role,
        action="SUBMIT_CHANGE",
        entity="CHANGE_REQUEST",
        record_id=cr.id,
        new_value={"id": cr.id, "type": cr.request_type, "entity_id": effective_entity_id, "proposed": data.proposed_value},
        comment=f"Change Request {cr.id} submitted for {cr.request_type}"
    )
    notify_proposal_submitted(db, cr, current_user)
    db.commit()
    db.refresh(cr)

    # Sync published/archived DOA rule with Qdrant vector store (non-blocking)
    try:
        if cr.request_type == "ADD":
            vector_store.upsert_doa_records([new_record])
        elif cr.request_type == "MODIFY":
            vector_store.upsert_doa_records([target_doa])
        elif cr.request_type in ["DELETE", "RETIRE"]:
            vector_store.delete_doa_record(str(target_doa.id))
    except Exception:
        pass

    return cr

def get_change_requests(
    db: Session,
    status_filter: Optional[str] = None,
    user_id: Optional[int] = None,
    is_admin: bool = False,
    current_user: Optional[User] = None
) -> List[ChangeRequest]:
    query = db.query(ChangeRequest)
    if status_filter:
        query = query.filter(ChangeRequest.status == status_filter)

    if current_user is not None and not is_admin:
        all_crs = query.order_by(ChangeRequest.created_at.desc()).all()
        return filter_change_requests_for_user(db, all_crs, current_user)

    if not is_admin and user_id is not None:
        query = query.filter(ChangeRequest.requester_id == user_id)
        
    return query.order_by(ChangeRequest.created_at.desc()).all()

def get_change_request_by_id(db: Session, cr_id: str) -> Optional[ChangeRequest]:
    return db.query(ChangeRequest).filter(ChangeRequest.id == cr_id).first()

def approve_change_request(
    db: Session,
    cr_id: str,
    decision: ActionDecision,
    admin_user: User
) -> ChangeRequest:
    cr = get_change_request_by_id(db, cr_id)
    if not cr:
        raise HTTPException(status_code=404, detail="Change request not found")

    perms = get_user_permissions(admin_user)
    if not perms["can_approve"]:
        raise HTTPException(status_code=403, detail="Access forbidden: User is not authorized to issue binding approvals.")

    # VAL-06 Segregation of Duties: Proposer cannot approve their own request
    assert_sod_not_proposer(db, cr, admin_user, "APPROVE")
    assert_entity_write_access(getattr(cr, "entity_id", "ENT-BH-01"), admin_user)
        
    allowed_statuses = [
        "SUBMITTED", "DRAFT", "PENDING_PROCESS_OWNER", 
        "PENDING_DEPT_OWNER", "PENDING_2LOD_REVIEW", "UNDER_REVIEW", "CLARIFICATION_REQUIRED"
    ]
    if cr.status not in allowed_statuses:
        raise HTTPException(status_code=400, detail=f"Cannot approve change request with status {cr.status}")
        
    old_val = {"status": cr.status}
    cr.status = "APPROVED"
    cr.reviewer_id = admin_user.id
    cr.reviewer_email = admin_user.email
    cr.reviewed_at = datetime.now(timezone.utc)
    cr.decision_comment = decision.comment
    
    db.flush()
    
    log_audit(
        db=db,
        user_id=admin_user.id,
        user_email=admin_user.email,
        role=admin_user.role,
        action="APPROVE_CHANGE",
        entity="CHANGE_REQUEST",
        record_id=cr.id,
        old_value=old_val,
        new_value={"status": cr.status, "decision_comment": decision.comment},
        comment=f"Change request {cr.id} approved by {admin_user.email}"
    )
    notify_chain_action(
        db,
        cr,
        admin_user,
        outcome="approved",
        action_detail="approved the proposal",
        comment=decision.comment,
    )
    notify_all_authorities_approved(db, cr, admin_user)
    db.commit()
    db.refresh(cr)

    # Sync published/archived DOA rule with Qdrant vector store (non-blocking)
    try:
        if cr.request_type == "ADD":
            vector_store.upsert_doa_records([new_record])
        elif cr.request_type == "MODIFY":
            vector_store.upsert_doa_records([target_doa])
        elif cr.request_type in ["DELETE", "RETIRE"]:
            vector_store.delete_doa_record(str(target_doa.id))
    except Exception:
        pass

    return cr

def reject_change_request(
    db: Session,
    cr_id: str,
    decision: ActionDecision,
    admin_user: User
) -> ChangeRequest:
    cr = get_change_request_by_id(db, cr_id)
    if not cr:
        raise HTTPException(status_code=404, detail="Change request not found")

    perms = get_user_permissions(admin_user)
    if not perms["can_approve"]:
        raise HTTPException(status_code=403, detail="Access forbidden: User is not authorized to reject proposals.")

    assert_sod_not_proposer(db, cr, admin_user, "REJECT")
        
    allowed_statuses = [
        "SUBMITTED", "DRAFT", "PENDING_PROCESS_OWNER", 
        "PENDING_DEPT_OWNER", "PENDING_2LOD_REVIEW", "UNDER_REVIEW", "CLARIFICATION_REQUIRED"
    ]
    if cr.status not in allowed_statuses:
        raise HTTPException(status_code=400, detail=f"Cannot reject change request with status {cr.status}")
        
    old_val = {"status": cr.status}
    cr.status = "REJECTED"
    cr.reviewer_id = admin_user.id
    cr.reviewer_email = admin_user.email
    cr.reviewed_at = datetime.now(timezone.utc)
    cr.decision_comment = decision.comment
    
    db.flush()
    
    log_audit(
        db=db,
        user_id=admin_user.id,
        user_email=admin_user.email,
        role=admin_user.role,
        action="REJECT_CHANGE",
        entity="CHANGE_REQUEST",
        record_id=cr.id,
        old_value=old_val,
        new_value={"status": cr.status, "decision_comment": decision.comment},
        comment=f"Change request {cr.id} rejected by {admin_user.email}"
    )
    notify_chain_action(
        db,
        cr,
        admin_user,
        outcome="rejected",
        action_detail="rejected the proposal",
        comment=decision.comment,
    )
    db.commit()
    db.refresh(cr)

    # Sync published/archived DOA rule with Qdrant vector store (non-blocking)
    try:
        if cr.request_type == "ADD":
            vector_store.upsert_doa_records([new_record])
        elif cr.request_type == "MODIFY":
            vector_store.upsert_doa_records([target_doa])
        elif cr.request_type in ["DELETE", "RETIRE"]:
            vector_store.delete_doa_record(str(target_doa.id))
    except Exception:
        pass

    return cr

def publish_change_request(
    db: Session,
    cr_id: str,
    admin_user: User
) -> ChangeRequest:
    cr = get_change_request_by_id(db, cr_id)
    if not cr:
        raise HTTPException(status_code=404, detail="Change request not found")

    perms = get_user_permissions(admin_user)
    if not perms["can_publish"]:
        raise HTTPException(status_code=403, detail="Access forbidden: Only authorized Publication Owners (DOA Admin / Governance Team) can publish master versions.")

    # VAL-06 Segregation of Duties: Proposer cannot publish their own request
    assert_sod_not_proposer(db, cr, admin_user, "PUBLISH")
    assert_entity_write_access(getattr(cr, "entity_id", "ENT-BH-01"), admin_user)
        
    if cr.status != "APPROVED":
        raise HTTPException(status_code=400, detail="Only APPROVED change requests can be published")

    proposed_data: Dict[str, Any] = json.loads(cr.proposed_value)

    if cr.request_type == "ADD":
        # Generate new DOA ID if not supplied
        new_id = proposed_data.get("id")
        if not new_id or db.query(DOARecord).filter(DOARecord.id == str(new_id)).first():
            max_id = 0
            for r in db.query(DOARecord.id).all():
                try:
                    val = int(r[0])
                    if val > max_id:
                        max_id = val
                except ValueError:
                    pass
            new_id = str(max_id + 1)

        new_record = DOARecord(
            id=new_id,
            parent_function=proposed_data.get("parent_function") or proposed_data.get("function") or "Finance",
            function=proposed_data.get("function") or proposed_data.get("parent_function") or "Finance",
            business_line=proposed_data.get("business_line") or proposed_data.get("category") or "",
            category=proposed_data.get("category") or proposed_data.get("business_line") or "",
            key_non_key=proposed_data.get("key_non_key", "Key"),
            decision_area=proposed_data.get("decision_area", ""),
            shareholders=proposed_data.get("shareholders", ""),
            board_of_directors=proposed_data.get("board_of_directors", ""),
            subsidiary_board=proposed_data.get("subsidiary_board", ""),
            chairman=proposed_data.get("chairman", ""),
            board_committees=proposed_data.get("board_committees", ""),
            board_committees_op=proposed_data.get("board_committees_op", ""),
            board_committees2=proposed_data.get("board_committees2", ""),
            board_committees2_op=proposed_data.get("board_committees2_op", ""),
            gceo=proposed_data.get("gceo", ""),
            ceo=proposed_data.get("ceo", ""),
            mgmt_committees=proposed_data.get("mgmt_committees", ""),
            mgmt_committees_op=proposed_data.get("mgmt_committees_op", ""),
            mgmt_committees2=proposed_data.get("mgmt_committees2", ""),
            mgmt_committees2_op=proposed_data.get("mgmt_committees2_op", ""),
            c_level1=proposed_data.get("c_level1", ""),
            c_level1_op=proposed_data.get("c_level1_op", ""),
            c_level2=proposed_data.get("c_level2", ""),
            c_level2_op=proposed_data.get("c_level2_op", ""),
            comments=proposed_data.get("comments") or proposed_data.get("rationale") or "",
            regulatory=proposed_data.get("regulatory", "N"),
            composite_authority=proposed_data.get("composite_authority", "BoD (A)"),
            rationale=cr.rationale or proposed_data.get("rationale", ""),
            process_name=cr.process or proposed_data.get("process_name") or "Procure-to-Pay (P2P)",
            policy_reference=proposed_data.get("policy_reference") or f"Internal Policy Ref §{new_id}.1",
            charter_section=proposed_data.get("charter_section") or "Corporate Governance Charter Schedule B",
            regulatory_requirement="Central Bank Regulatory Framework (CBR-Gov §44)" if proposed_data.get("regulatory") == "Y" else "Internal Process Governance",
            attachments=cr.attachments or "[]",
            entity_id=getattr(cr, "entity_id", "ENT-BH-01"),
            classification=getattr(cr, "classification", "Board-level DOA"),
            current_version=1,
            status="PUBLISHED",
            effective_date=proposed_data.get("effective_date", "2026-01-01"),
            review_date=proposed_data.get("review_date", "2027-01-01"),
            created_by=cr.requester_email,
            created_at=datetime.now(timezone.utc)
        )
        db.add(new_record)
        db.flush()
        
        # Create published version snapshot (v1)
        create_published_version_snapshot(db, new_record, admin_user.email, change_request_id=cr.id)
        
        cr.doa_id = new_record.id
        cr.status = "PUBLISHED"
        cr.published_at = datetime.now(timezone.utc)
        
        log_audit(
            db=db,
            user_id=admin_user.id,
            user_email=admin_user.email,
            role=admin_user.role,
            action="PUBLISH_CHANGE",
            entity="DOA_RECORD",
            record_id=new_record.id,
            new_value=record_to_dict(new_record),
            comment=f"New DOA #{new_record.id} published via {cr.id}"
        )

    elif cr.request_type == "MODIFY":
        target_doa = db.query(DOARecord).filter(DOARecord.id == cr.doa_id).first()
        if not target_doa:
            raise HTTPException(status_code=404, detail="Target DOA record not found")

        # Concurrency / Stale check: verify base_version against current_version
        if target_doa.current_version != cr.base_version:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Conflict: DOA record {target_doa.id} has changed to v{target_doa.current_version} since this request was created (v{cr.base_version})."
            )

        # 1. Archive current published version into DOAVersion as HISTORICAL
        archive_current_version_as_historical(db, target_doa, admin_user.email)

        # 2. Bump version number
        old_val = record_to_dict(target_doa)
        target_doa.current_version += 1
        target_doa.modified_by = admin_user.email
        target_doa.modified_at = datetime.now(timezone.utc)

        # 3. Apply proposed changes to active record
        for field, val in proposed_data.items():
            if hasattr(target_doa, field) and field not in ["id", "current_version", "created_at", "created_by"]:
                setattr(target_doa, field, val)

        target_doa.status = "PUBLISHED"
        db.flush()

        # 4. Create new version snapshot as PUBLISHED
        create_published_version_snapshot(db, target_doa, admin_user.email, change_request_id=cr.id)

        cr.status = "PUBLISHED"
        cr.published_at = datetime.now(timezone.utc)

        log_audit(
            db=db,
            user_id=admin_user.id,
            user_email=admin_user.email,
            role=admin_user.role,
            action="PUBLISH_CHANGE",
            entity="DOA_RECORD",
            record_id=target_doa.id,
            old_value=old_val,
            new_value=record_to_dict(target_doa),
            comment=f"DOA #{target_doa.id} published as v{target_doa.current_version} via {cr.id}"
        )

    elif cr.request_type in ["DELETE", "RETIRE"]:
        target_doa = db.query(DOARecord).filter(DOARecord.id == cr.doa_id).first()
        if not target_doa:
            raise HTTPException(status_code=404, detail="Target DOA record not found")

        old_val = record_to_dict(target_doa)
        archive_current_version_as_historical(db, target_doa, admin_user.email)
        
        target_doa.status = "ARCHIVED"
        target_doa.modified_by = admin_user.email
        target_doa.modified_at = datetime.now(timezone.utc)
        db.flush()

        cr.status = "PUBLISHED"
        cr.published_at = datetime.now(timezone.utc)

        log_audit(
            db=db,
            user_id=admin_user.id,
            user_email=admin_user.email,
            role=admin_user.role,
            action="ARCHIVE_DOA",
            entity="DOA_RECORD",
            record_id=target_doa.id,
            old_value=old_val,
            new_value=record_to_dict(target_doa),
            comment=f"DOA #{target_doa.id} retired/archived via {cr.id}"
        )

    notify_proposal_published(db, cr, admin_user)
    db.commit()
    db.refresh(cr)

    # Sync published/archived DOA rule with Qdrant vector store (non-blocking)
    try:
        if cr.request_type == "ADD":
            vector_store.upsert_doa_records([new_record])
        elif cr.request_type == "MODIFY":
            vector_store.upsert_doa_records([target_doa])
        elif cr.request_type in ["DELETE", "RETIRE"]:
            vector_store.delete_doa_record(str(target_doa.id))
    except Exception:
        pass

    return cr
