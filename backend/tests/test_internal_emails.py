import pytest
from tests.conftest import TestingSessionLocal
from app.database.models import User, InternalEmail
from app.core.security import get_password_hash


def _get_or_create_user(db, email, full_name, role, persona_type, designation, department, allowed_domains="Finance"):
    u = db.query(User).filter(User.email == email).first()
    if not u:
        u = User(
            email=email,
            hashed_password=get_password_hash("TestPass@123"),
            full_name=full_name,
            role=role,
            persona_type=persona_type,
            designation=designation,
            department=department,
            entity_id="ENT-BH-01",
            allowed_domains=allowed_domains,
            is_active=True,
        )
        db.add(u)
        db.commit()
        db.refresh(u)
    return u


def _login(client, email, password):
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_four_stage_internal_email_workflow(client, user_token, admin_token):
    """Verify all 4 action-triggered email stages + rejection + read/isolation endpoints."""
    db = TestingSessionLocal()
    try:
        db.query(InternalEmail).delete()
        db.commit()

        _get_or_create_user(
            db,
            email="email.po@doa.local",
            full_name="Elena Rostova",
            role="NORMAL_USER",
            persona_type="PROCESS_OWNER",
            designation="P2P Process Owner",
            department="Supply Chain & Operations",
            allowed_domains="Finance",
        )
        _get_or_create_user(
            db,
            email="email.dept@doa.local",
            full_name="Marcus Vance",
            role="NORMAL_USER",
            persona_type="DEPT_OWNER",
            designation="Head of Finance",
            department="Finance",
            allowed_domains="Finance",
        )
        _get_or_create_user(
            db,
            email="email.approver@doa.local",
            full_name="Julian Hayes",
            role="NORMAL_USER",
            persona_type="APPROVER",
            designation="VP Finance",
            department="Finance",
            allowed_domains="ALL",
        )
        _get_or_create_user(
            db,
            email="email.gov@doa.local",
            full_name="Claire Governance",
            role="GOVERNANCE_TEAM",
            persona_type="REVIEWER",
            designation="Governance Secretariat",
            department="Enterprise Governance",
            allowed_domains="ALL",
        )
    finally:
        db.close()

    po_token = _login(client, "email.po@doa.local", "TestPass@123")
    approver_token = _login(client, "email.approver@doa.local", "TestPass@123")
    gov_token = _login(client, "email.gov@doa.local", "TestPass@123")

    # 1. Submit CR -> triggers Stage 1 Email to next reviewers/approvers/governance (NOT requester)
    submit_payload = {
        "request_type": "ADD",
        "department": "Finance",
        "process": "Bank Capital and Capital Management",
        "rationale": "Introduce new capital approval decision area for Q4",
        "base_version": 1,
        "proposed_value": {
            "parent_function": "Finance",
            "function": "Finance",
            "business_line": "Bank Capital and Capital Management",
            "decision_area": "Approve emergency liquidity standby facility",
            "composite_authority": "Shareholders (A) -> BoD (E2) -> AC (E1) -> GCFO (R) -> CFO (P)",
            "final_approver": "Shareholders",
            "proposer": "user@doa.local",
            "reviewer": "Marcus Vance",
            "endorser": "Audit Committee",
            "comments": "Created for email notification workflow test",
            "regulatory": "N",
        },
        "attachments": [{"filename": "Board_Resolution_Test.pdf"}],
    }

    res_submit = client.post(
        "/api/user/proposals",
        json=submit_payload,
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert res_submit.status_code == 200, res_submit.text
    cr_id = res_submit.json()["id"]

    # Process Owner, Approver, and Governance received Stage 1 email; Requestor did NOT
    po_inbox = client.get("/api/emails", headers={"Authorization": f"Bearer {po_token}"}).json()
    assert any(
        e["cr_id"] == cr_id
        and e["stage"] == "STAGE_1_SUBMITTED"
        and e["message"] == "A decision area has been added with your role in it - click here to view and action"
        for e in po_inbox["emails"]
    )
    user_inbox_after_submit = client.get("/api/emails", headers={"Authorization": f"Bearer {user_token}"}).json()
    assert not any(
        e["cr_id"] == cr_id and e["stage"] == "STAGE_1_SUBMITTED"
        for e in user_inbox_after_submit["emails"]
    )

    # 2. Process Owner Endorses -> triggers Stage 2 Email to requester & chain with actor name + outcome
    res_endorse = client.post(
        f"/api/process-owner/requests/{cr_id}/endorse",
        json={"operational_impact": "Controls verified cleanly."},
        headers={"Authorization": f"Bearer {po_token}"},
    )
    assert res_endorse.status_code == 200, res_endorse.text

    user_inbox_after_endorse = client.get("/api/emails", headers={"Authorization": f"Bearer {user_token}"}).json()
    assert any(
        e["cr_id"] == cr_id
        and e["stage"] == "STAGE_2_CHAIN_UPDATE"
        and "Elena Rostova" in e["message"]
        and "approved" in e["message"]
        for e in user_inbox_after_endorse["emails"]
    )

    # 3. Final Authority Approval -> triggers Stage 2 + Stage 3 Emails
    res_approve = client.post(
        f"/api/change-requests/{cr_id}/approve",
        json={"comment": "Executive sign-off granted."},
        headers={"Authorization": f"Bearer {approver_token}"},
    )
    assert res_approve.status_code == 200, res_approve.text

    user_inbox_after_approve = client.get("/api/emails", headers={"Authorization": f"Bearer {user_token}"}).json()
    assert any(
        e["cr_id"] == cr_id
        and e["stage"] == "STAGE_3_ALL_APPROVED"
        and e["message"] == "All people in the authority chain have approved"
        for e in user_inbox_after_approve["emails"]
    )
    gov_inbox_after_approve = client.get("/api/emails", headers={"Authorization": f"Bearer {gov_token}"}).json()
    assert any(
        e["cr_id"] == cr_id and e["stage"] == "STAGE_3_ALL_APPROVED"
        for e in gov_inbox_after_approve["emails"]
    )

    # 4. Governance Publish -> triggers Stage 4 Email for all participants with target_tab='search'
    res_publish = client.post(
        f"/api/governance/requests/{cr_id}/publish",
        headers={"Authorization": f"Bearer {gov_token}"},
    )
    assert res_publish.status_code == 200, res_publish.text

    for tok in (user_token, po_token, gov_token):
        inbox = client.get("/api/emails", headers={"Authorization": f"Bearer {tok}"}).json()
        assert any(
            e["cr_id"] == cr_id
            and e["stage"] == "STAGE_4_PUBLISHED"
            and "approved by Governance and published to the final DOA" in e["message"]
            and e["target_tab"] == "search"
            for e in inbox["emails"]
        )

    # 5. Rejection Flow -> triggers Stage 2 Email with 'rejected'
    res_submit_2 = client.post(
        "/api/user/proposals",
        json=submit_payload,
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert res_submit_2.status_code == 200, res_submit_2.text
    cr_id_2 = res_submit_2.json()["id"]

    res_reject = client.post(
        f"/api/change-requests/{cr_id_2}/reject",
        json={"comment": "Insufficient Board supporting documentation."},
        headers={"Authorization": f"Bearer {approver_token}"},
    )
    assert res_reject.status_code == 200, res_reject.text

    user_inbox_after_reject = client.get("/api/emails", headers={"Authorization": f"Bearer {user_token}"}).json()
    assert any(
        e["cr_id"] == cr_id_2
        and e["stage"] == "STAGE_2_CHAIN_UPDATE"
        and "Julian Hayes" in e["message"]
        and "rejected" in e["message"]
        for e in user_inbox_after_reject["emails"]
    )

    # 6. Read / Mark-All-Read / Cross-user isolation
    before_unread = user_inbox_after_reject["unread_count"]
    assert before_unread >= 2
    first_email_id = user_inbox_after_reject["emails"][0]["id"]

    # Another user cannot mark someone else's email as read
    cross_read = client.post(
        f"/api/emails/{first_email_id}/read",
        headers={"Authorization": f"Bearer {po_token}"},
    )
    assert cross_read.status_code == 404

    own_read = client.post(
        f"/api/emails/{first_email_id}/read",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert own_read.status_code == 200
    assert own_read.json()["is_read"] is True

    mark_all = client.post(
        "/api/emails/read-all",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert mark_all.status_code == 200

    final_user_inbox = client.get("/api/emails", headers={"Authorization": f"Bearer {user_token}"}).json()
    assert final_user_inbox["unread_count"] == 0
