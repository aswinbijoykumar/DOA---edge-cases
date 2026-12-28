import hashlib
import json
from datetime import datetime, timedelta, timezone
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DatabaseError, IntegrityError

from app.core.security import get_password_hash
from app.database.exception_engine_models import CaseException
from app.database.models import AuditLog, DOARecord, HREmployee, User
from app.services.audit_service import verify_audit_ledger


@pytest.fixture
def exception_env(client, setup_db):
    """
    Create isolated test users across all three administrative roles (DOA_ADMIN, GOVERNANCE_ADMIN, SYS_ADMIN),
    plus business actors, HR OOO state, and both Regulatory (Y) and Non-Regulatory (N) DOARecords.
    """
    from tests.conftest import TestingSessionLocal

    db = TestingSessionLocal()
    try:
        users_spec = [
            {
                "email": "exc.requester@doa.local",
                "full_name": "Business Requester",
                "role": "NORMAL_USER",
                "persona_type": "FRONTEND_USER",
                "designation": "Finance Analyst",
                "department": "Finance",
            },
            {
                "email": "exc.proposer@doa.local",
                "full_name": "P2P Proposer",
                "role": "NORMAL_USER",
                "persona_type": "PROCESS_OWNER",
                "designation": "CFO Office Lead",
                "department": "Finance",
            },
            {
                "email": "exc.reviewer@doa.local",
                "full_name": "2LoD Reviewer",
                "role": "NORMAL_USER",
                "persona_type": "REVIEWER",
                "designation": "GCFO",
                "department": "Finance",
            },
            {
                "email": "exc.endorser@doa.local",
                "full_name": "Committee Endorser",
                "role": "NORMAL_USER",
                "persona_type": "DEPT_OWNER",
                "designation": "ExCom",
                "department": "Finance",
            },
            {
                "email": "exc.approver@doa.local",
                "full_name": "Board Approver",
                "role": "NORMAL_USER",
                "persona_type": "APPROVER",
                "designation": "Board of Directors",
                "department": "Executive Management",
            },
            {
                "email": "exc.doaadmin@doa.local",
                "full_name": "DOA Admin Maker",
                "role": "DOA_ADMIN",
                "persona_type": "APPROVER",
                "designation": "Chief Delegation Officer",
                "department": "DOA Office",
            },
            {
                "email": "exc.doaadmin2@doa.local",
                "full_name": "Second DOA Admin",
                "role": "DOA_ADMIN",
                "persona_type": "APPROVER",
                "designation": "Deputy DOA Admin",
                "department": "DOA Office",
            },
            {
                "email": "exc.govadmin@doa.local",
                "full_name": "Governance Admin Checker",
                "role": "GOVERNANCE_ADMIN",
                "persona_type": "REVIEWER",
                "designation": "Governance Gatekeeper",
                "department": "Compliance & Governance",
            },
            {
                "email": "exc.sysadmin@doa.local",
                "full_name": "Sys Admin Custodian",
                "role": "SYS_ADMIN",
                "persona_type": "AUDIT_READONLY",
                "designation": "Platform Custodian",
                "department": "IT Infrastructure",
            },
        ]

        user_objs = {}
        for u in users_spec:
            existing = db.query(User).filter(User.email == u["email"]).first()
            if not existing:
                obj = User(
                    email=u["email"],
                    hashed_password=get_password_hash("Pass@123"),
                    full_name=u["full_name"],
                    role=u["role"],
                    persona_type=u["persona_type"],
                    designation=u["designation"],
                    department=u["department"],
                    entity_id="ALL",
                    allowed_domains="ALL",
                    is_active=True,
                )
                db.add(obj)
                db.flush()
                user_objs[u["email"]] = obj
            else:
                user_objs[u["email"]] = existing

        # Seed DOA-REG-Y (Regulatory Mandated = Y, BoD (A) <- BRPC (E) <- ExCom (E) <- CEO (R) <- CFO (P) + CBB (N))
        doa_reg = db.query(DOARecord).filter(DOARecord.id == "DOA-REG-Y").first()
        if not doa_reg:
            doa_reg = DOARecord(
                id="DOA-REG-Y",
                parent_function="Finance",
                function="Finance",
                business_line="Bank Capital and Capital Management",
                category="Bank Capital and Capital Management",
                key_non_key="Key",
                decision_area="Approve Tier 1 / Tier 2 regulatory capital issuance",
                c_level2="CFO",
                c_level2_op="P",
                ceo="R",
                board_committees="BRPC",
                board_committees_op="E",
                board_of_directors="A",
                comments="Mandatory CBB Central Bank regulatory notification (N) required.",
                regulatory="Y",
                regulatory_requirement="Central Bank Statutory Notification",
                composite_authority="CBB (N) -> BoD (A) -> BRPC (E) -> CEO (R) -> CFO (P)",
                status="PUBLISHED",
            )
            db.add(doa_reg)

        # Seed DOA-NONREG-N (Regulatory Mandated = N, CEO (A) <- CFO (P))
        doa_nonreg = db.query(DOARecord).filter(DOARecord.id == "DOA-NONREG-N").first()
        if not doa_nonreg:
            doa_nonreg = DOARecord(
                id="DOA-NONREG-N",
                parent_function="Finance",
                function="Finance",
                business_line="Other Finance Processes",
                category="Other Finance Processes",
                key_non_key="Key",
                decision_area="Approve quarterly treasury capex facility",
                c_level2="CFO",
                c_level2_op="P",
                ceo="A",
                regulatory="N",
                composite_authority="CEO (A) -> CFO (P)",
                status="PUBLISHED",
            )
            db.add(doa_nonreg)

        # Seed HR Employee OOO entry for stage 1 check
        hr_ceo = db.query(HREmployee).filter(HREmployee.emp_code == "HR-CEO-01").first()
        if not hr_ceo:
            db.add(
                HREmployee(
                    emp_code="HR-CEO-01",
                    full_name="Chief Executive Officer",
                    email="ceo@doa.local",
                    designation="CEO",
                    doa_designation_key="ceo",
                    department="Executive",
                    is_vacant=False,
                    is_ooo=True,
                    ooo_reason="Annual Statutory Leave",
                )
            )

        db.commit()

        tokens = {}
        for email in user_objs:
            res = client.post("/api/auth/login", json={"email": email, "password": "Pass@123"})
            assert res.status_code == 200
            tokens[email] = res.json()["access_token"]

        return {
            "tokens": tokens,
            "users": {k: {"id": v.id, "email": v.email} for k, v in user_objs.items()},
        }
    finally:
        db.close()


def _sha256_sample(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def _valid_override_steps(users):
    return [
        {
            "step": 1,
            "code": "P",
            "user_id": users["exc.proposer@doa.local"]["id"],
            "body": "CFO",
            "tier_code": "C_LEVEL",
        },
        {
            "step": 2,
            "code": "R",
            "user_id": users["exc.reviewer@doa.local"]["id"],
            "body": "GCFO",
            "tier_code": "C_LEVEL",
        },
        {
            "step": 3,
            "code": "E",
            "user_id": users["exc.endorser@doa.local"]["id"],
            "body": "BRPC",
            "tier_code": "BOARD_COMMITTEE",
        },
        {
            "step": 4,
            "code": "A",
            "user_id": users["exc.approver@doa.local"]["id"],
            "body": "BoD",
            "tier_code": "BOD",
        },
        {
            "step": 5,
            "code": "N",
            "body": "Central Bank / Statutory Regulator",
            "tier_code": "BOARD_COMMITTEE",
        },
    ]


def test_full_six_stage_lifecycle_and_atomic_consumption(client, exception_env):
    """
    Verifies complete 6-stage lifecycle:
    Stage 1 Evaluate -> Intake -> Stage 2 ADMIN_TRIAGE -> Stage 3 Maker Draft ->
    Stage 4 Checker Approve (EXCEPTION_ACTIVE) -> Stage 5 Runtime Resolver + Sequential P->R->E->A ->
    Stage 6 Atomic CONSUMED + post-facto N task queued + fallback to MASTER_DOA_MATRIX.
    """
    tokens = exception_env["tokens"]
    users = exception_env["users"]

    # 1. Stage 1 Rule Evaluation detects THRESHOLD_EXCEEDED + APPROVER_UNAVAILABLE
    eval_res = client.post(
        "/api/exceptions/evaluate-case",
        json={
            "case_id": "CASE-E2E-001",
            "decision_area_id": "DOA-NONREG-N",
            "requested_amount": 900000.0,
            "monetary_limit": 500000.0,
            "currency": "USD",
        },
        headers={"Authorization": f"Bearer {tokens['exc.requester@doa.local']}"},
    )
    assert eval_res.status_code == 200
    assert eval_res.json()["breach_detected"] is True
    assert "THRESHOLD_EXCEEDED" in eval_res.json()["breach_reasons"]

    # Before exception approval, runtime resolver uses MASTER_DOA_MATRIX
    pre_resolve = client.get(
        "/api/exceptions/resolve/CASE-E2E-001?decision_area_id=DOA-NONREG-N",
        headers={"Authorization": f"Bearer {tokens['exc.requester@doa.local']}"},
    )
    assert pre_resolve.status_code == 200
    assert pre_resolve.json()["source"] == "MASTER_DOA_MATRIX"

    # 2. Intake -> Stage 2 ADMIN_TRIAGE
    intake_res = client.post(
        "/api/exceptions/intake",
        json={
            "case_id": "CASE-E2E-001",
            "decision_area_id": "DOA-NONREG-N",
            "breach_reason": "THRESHOLD_EXCEEDED",
            "requested_amount": 900000.0,
            "currency": "USD",
            "justification": "Emergency treasury facility settlement exceeding USD 500k baseline limit.",
            "sla_priority": "CRITICAL",
        },
        headers={"Authorization": f"Bearer {tokens['exc.requester@doa.local']}"},
    )
    assert intake_res.status_code == 200
    exc_id = intake_res.json()["id"]
    assert intake_res.json()["status"] == "ADMIN_TRIAGE"

    # 3. Stage 3 Maker Draft by DOA_ADMIN -> PENDING_CHECKER
    draft_res = client.post(
        f"/api/exceptions/{exc_id}/maker-draft",
        json={
            "breach_reason": "THRESHOLD_EXCEEDED",
            "justification": "Emergency treasury facility settlement exceeding USD 500k baseline limit.",
            "evidence_filename": "Treasury_Emergency_Approval.pdf",
            "evidence_sha256": _sha256_sample("evidence-e2e-001"),
            "ttl_hours": 24,
            "override_chain": _valid_override_steps(users),
        },
        headers={"Authorization": f"Bearer {tokens['exc.doaadmin@doa.local']}"},
    )
    assert draft_res.status_code == 200
    assert draft_res.json()["status"] == "PENDING_CHECKER"

    # 4. Stage 4 Checker Approve by GOVERNANCE_ADMIN -> EXCEPTION_ACTIVE
    approve_res = client.post(
        f"/api/exceptions/{exc_id}/checker-review",
        json={"decision": "APPROVE", "notes": "Validated evidence digest and hierarchy compliance."},
        headers={"Authorization": f"Bearer {tokens['exc.govadmin@doa.local']}"},
    )
    assert approve_res.status_code == 200
    assert approve_res.json()["status"] == "EXCEPTION_ACTIVE"
    assert approve_res.json()["ttl_expires_at"] is not None

    # 5. Stage 5 Runtime Resolver returns EXCEPTION_OVERRIDE
    live_resolve = client.get(
        "/api/exceptions/resolve/CASE-E2E-001?decision_area_id=DOA-NONREG-N",
        headers={"Authorization": f"Bearer {tokens['exc.requester@doa.local']}"},
    )
    assert live_resolve.status_code == 200
    assert live_resolve.json()["source"] == "EXCEPTION_OVERRIDE"
    assert live_resolve.json()["exception_active"] is True

    # Out-of-order business actor blocked
    wrong_actor = client.post(
        f"/api/exceptions/{exc_id}/execute-step",
        json={"comment": "Trying to jump queue"},
        headers={"Authorization": f"Bearer {tokens['exc.approver@doa.local']}"},
    )
    assert wrong_actor.status_code == 403

    # Sequential execution P -> R -> E -> A
    for actor_email, expected_status in [
        ("exc.proposer@doa.local", "IN_APPROVAL"),
        ("exc.reviewer@doa.local", "IN_APPROVAL"),
        ("exc.endorser@doa.local", "IN_APPROVAL"),
        ("exc.approver@doa.local", "CONSUMED"),
    ]:
        step_res = client.post(
            f"/api/exceptions/{exc_id}/execute-step",
            json={"comment": f"Signed off by {actor_email}"},
            headers={"Authorization": f"Bearer {tokens[actor_email]}"},
        )
        assert step_res.status_code == 200
        assert step_res.json()["status"] == expected_status

    # Stage 6 Post-facto N task queued & runtime resolver reverts to MASTER_DOA_MATRIX
    final_data = step_res.json()
    assert len(final_data["post_audit_tasks"]) == 1
    assert final_data["post_audit_tasks"][0]["code"] == "N"

    post_resolve = client.get(
        "/api/exceptions/resolve/CASE-E2E-001?decision_area_id=DOA-NONREG-N",
        headers={"Authorization": f"Bearer {tokens['exc.requester@doa.local']}"},
    )
    assert post_resolve.status_code == 200
    assert post_resolve.json()["source"] == "MASTER_DOA_MATRIX"


def test_a_maker_cannot_approve_own_or_other_draft(client, exception_env):
    """(a) DOA Admin (Maker) is strictly blocked from Checker approval (both API RBAC & maker_id != checker_id DB constraint)."""
    tokens = exception_env["tokens"]
    users = exception_env["users"]

    intake = client.post(
        "/api/exceptions/intake",
        json={
            "case_id": "CASE-SOD-MAKER-1",
            "decision_area_id": "DOA-NONREG-N",
            "breach_reason": "EMERGENCY_CONTINGENCY",
            "justification": "Testing strict Maker-Checker separation of duties.",
        },
        headers={"Authorization": f"Bearer {tokens['exc.requester@doa.local']}"},
    )
    exc_id = intake.json()["id"]

    client.post(
        f"/api/exceptions/{exc_id}/maker-draft",
        json={
            "breach_reason": "EMERGENCY_CONTINGENCY",
            "justification": "Testing strict Maker-Checker separation of duties.",
            "evidence_sha256": _sha256_sample("maker-checker-doc"),
            "ttl_hours": 48,
            "override_chain": _valid_override_steps(users),
        },
        headers={"Authorization": f"Bearer {tokens['exc.doaadmin@doa.local']}"},
    )

    # Same DOA Admin tries Checker review -> 403
    self_approve = client.post(
        f"/api/exceptions/{exc_id}/checker-review",
        json={"decision": "APPROVE", "notes": "Self approval attempt"},
        headers={"Authorization": f"Bearer {tokens['exc.doaadmin@doa.local']}"},
    )
    assert self_approve.status_code == 403

    # Different DOA Admin ALSO blocked from Checker review (Three-Way SoD)
    other_doa_approve = client.post(
        f"/api/exceptions/{exc_id}/checker-review",
        json={"decision": "APPROVE", "notes": "Peer DOA Admin approval attempt"},
        headers={"Authorization": f"Bearer {tokens['exc.doaadmin2@doa.local']}"},
    )
    assert other_doa_approve.status_code == 403

    # Governance Admin CANNOT draft Maker route
    gov_draft = client.post(
        f"/api/exceptions/{exc_id}/maker-draft",
        json={
            "breach_reason": "EMERGENCY_CONTINGENCY",
            "justification": "Governance Admin attempting Maker draft",
            "evidence_sha256": _sha256_sample("gov-draft"),
            "ttl_hours": 48,
            "override_chain": _valid_override_steps(users),
        },
        headers={"Authorization": f"Bearer {tokens['exc.govadmin@doa.local']}"},
    )
    assert gov_draft.status_code == 403

    # Database constraint level check: maker_id == checker_id raises IntegrityError/DatabaseError
    from tests.conftest import TestingSessionLocal

    db = TestingSessionLocal()
    try:
        maker_id = users["exc.doaadmin@doa.local"]["id"]
        with pytest.raises((IntegrityError, DatabaseError)):
            db.execute(
                text("UPDATE case_exceptions SET checker_id = :mid WHERE id = :eid"),
                {"mid": maker_id, "eid": exc_id},
            )
            db.commit()
    finally:
        db.rollback()
        db.close()


def test_b_sysadmin_blocked_from_drafting_and_approving(client, exception_env):
    """(b) Sys Admin is strictly blocked from drafting, approving, rejecting, or mutating master DOA rules."""
    tokens = exception_env["tokens"]
    users = exception_env["users"]

    intake = client.post(
        "/api/exceptions/intake",
        json={
            "case_id": "CASE-SYSADMIN-BLK",
            "decision_area_id": "DOA-NONREG-N",
            "breach_reason": "ENTITY_CARVEOUT",
            "justification": "Testing Sys Admin RBAC lock across all DOA mutations.",
        },
        headers={"Authorization": f"Bearer {tokens['exc.requester@doa.local']}"},
    )
    exc_id = intake.json()["id"]

    # Sys Admin blocked from intake
    sys_intake = client.post(
        "/api/exceptions/intake",
        json={
            "case_id": "CASE-SYSADMIN-OWN",
            "decision_area_id": "DOA-NONREG-N",
            "breach_reason": "ENTITY_CARVEOUT",
            "justification": "Sys Admin trying to raise business exception.",
        },
        headers={"Authorization": f"Bearer {tokens['exc.sysadmin@doa.local']}"},
    )
    assert sys_intake.status_code == 403

    # Sys Admin blocked from Maker draft
    sys_draft = client.post(
        f"/api/exceptions/{exc_id}/maker-draft",
        json={
            "breach_reason": "ENTITY_CARVEOUT",
            "justification": "Sys Admin drafting override",
            "evidence_sha256": _sha256_sample("sys-doc"),
            "ttl_hours": 12,
            "override_chain": _valid_override_steps(users),
        },
        headers={"Authorization": f"Bearer {tokens['exc.sysadmin@doa.local']}"},
    )
    assert sys_draft.status_code == 403

    # Sys Admin blocked from Checker review
    sys_check = client.post(
        f"/api/exceptions/{exc_id}/checker-review",
        json={"decision": "APPROVE", "notes": "Sys Admin trying to approve"},
        headers={"Authorization": f"Bearer {tokens['exc.sysadmin@doa.local']}"},
    )
    assert sys_check.status_code == 403

    # Sys Admin blocked from Master DOA creation
    sys_doa = client.post(
        "/api/doa",
        json={
            "id": "9999",
            "parent_function": "Finance",
            "function": "Finance",
            "business_line": "Bank Capital",
            "category": "Bank Capital",
            "decision_area": "Unauthorized rule",
            "composite_authority": "BoD (A)",
        },
        headers={"Authorization": f"Bearer {tokens['exc.sysadmin@doa.local']}"},
    )
    assert sys_doa.status_code == 403


def test_c_admins_excluded_and_intracase_sod_enforced(client, exception_env):
    """(c) Admins cannot be injected into approval chains (Anti-Self-Elevation), and P + E/A overlap is rejected."""
    tokens = exception_env["tokens"]
    users = exception_env["users"]

    intake = client.post(
        "/api/exceptions/intake",
        json={
            "case_id": "CASE-ANTI-ELEV",
            "decision_area_id": "DOA-NONREG-N",
            "breach_reason": "THRESHOLD_EXCEEDED",
            "justification": "Testing Anti-Self-Elevation and intra-case P vs E/A segregation.",
        },
        headers={"Authorization": f"Bearer {tokens['exc.requester@doa.local']}"},
    )
    exc_id = intake.json()["id"]

    # 1. Inject DOA Admin (Maker), Governance Admin, and Sys Admin into override chain -> all rejected with 403
    for admin_email in ["exc.doaadmin@doa.local", "exc.govadmin@doa.local", "exc.sysadmin@doa.local"]:
        bad_chain = _valid_override_steps(users)
        bad_chain[3]["user_id"] = users[admin_email]["id"]  # Inject admin as Approver (A)
        res = client.post(
            f"/api/exceptions/{exc_id}/maker-draft",
            json={
                "breach_reason": "THRESHOLD_EXCEEDED",
                "justification": "Attempting to inject admin into approval chain.",
                "evidence_sha256": _sha256_sample("bad-admin-chain"),
                "ttl_hours": 24,
                "override_chain": bad_chain,
            },
            headers={"Authorization": f"Bearer {tokens['exc.doaadmin@doa.local']}"},
        )
        assert res.status_code == 403
        assert "Anti-Self-Elevation" in res.json()["detail"]

    # 2. Intra-case SoD: Same business user holds both P and A -> rejected with 403
    p_a_chain = _valid_override_steps(users)
    p_a_chain[3]["user_id"] = users["exc.proposer@doa.local"]["id"]  # Same user holds P & A
    sod_res = client.post(
        f"/api/exceptions/{exc_id}/maker-draft",
        json={
            "breach_reason": "THRESHOLD_EXCEEDED",
            "justification": "Attempting P and A same user override.",
            "evidence_sha256": _sha256_sample("p-a-overlap"),
            "ttl_hours": 24,
            "override_chain": p_a_chain,
        },
        headers={"Authorization": f"Bearer {tokens['exc.doaadmin@doa.local']}"},
    )
    assert sod_res.status_code == 403
    assert "Intra-Case Segregation of Duties" in sod_res.json()["detail"]


def test_d_regulatory_mandated_lock_blocks_downgrades(client, exception_env):
    """
    (d) Regulatory Mandated = Y blocks downward final approval (A) tier overrides and removing E/N steps,
    while permitting peer delegation / upward escalation.
    """
    tokens = exception_env["tokens"]
    users = exception_env["users"]

    intake = client.post(
        "/api/exceptions/intake",
        json={
            "case_id": "CASE-REG-LOCK",
            "decision_area_id": "DOA-REG-Y",
            "breach_reason": "APPROVER_UNAVAILABLE",
            "justification": "Testing hard-stop Regulatory Mandated = Y authority lock.",
        },
        headers={"Authorization": f"Bearer {tokens['exc.requester@doa.local']}"},
    )
    exc_id = intake.json()["id"]

    # 1. Downgrading Final Approval (A) from BoD (rank 90) to CEO (rank 40) -> 422 HARD STOP
    downgraded = _valid_override_steps(users)
    downgraded[3]["tier_code"] = "CEO"
    downgraded[3]["body"] = "CEO"
    res_down = client.post(
        f"/api/exceptions/{exc_id}/maker-draft",
        json={
            "breach_reason": "APPROVER_UNAVAILABLE",
            "justification": "Attempting forbidden downgrade on regulatory rule.",
            "evidence_sha256": _sha256_sample("reg-down"),
            "ttl_hours": 48,
            "override_chain": downgraded,
        },
        headers={"Authorization": f"Bearer {tokens['exc.doaadmin@doa.local']}"},
    )
    assert res_down.status_code == 422
    assert "REGULATORY_MANDATE_LOCK" in res_down.json()["detail"]

    # 2. Removing mandatory BRPC Board Committee Endorsement (E) -> 422 HARD STOP
    no_endorse = [s for s in _valid_override_steps(users) if s["code"] != "E"]
    res_no_e = client.post(
        f"/api/exceptions/{exc_id}/maker-draft",
        json={
            "breach_reason": "APPROVER_UNAVAILABLE",
            "justification": "Attempting to remove Board Committee endorsement.",
            "evidence_sha256": _sha256_sample("reg-no-e"),
            "ttl_hours": 48,
            "override_chain": no_endorse,
        },
        headers={"Authorization": f"Bearer {tokens['exc.doaadmin@doa.local']}"},
    )
    assert res_no_e.status_code == 422
    assert "REGULATORY_MANDATE_LOCK" in res_no_e.json()["detail"]

    # 3. Removing statutory Central Bank Notification (N) -> 422 HARD STOP
    no_notify = [s for s in _valid_override_steps(users) if s["code"] != "N"]
    res_no_n = client.post(
        f"/api/exceptions/{exc_id}/maker-draft",
        json={
            "breach_reason": "APPROVER_UNAVAILABLE",
            "justification": "Attempting to remove statutory notification N.",
            "evidence_sha256": _sha256_sample("reg-no-n"),
            "ttl_hours": 48,
            "override_chain": no_notify,
        },
        headers={"Authorization": f"Bearer {tokens['exc.doaadmin@doa.local']}"},
    )
    assert res_no_n.status_code == 422
    assert "REGULATORY_MANDATE_LOCK" in res_no_n.json()["detail"]

    # 4. Upward Escalation to SHAREHOLDERS (rank 100 >= baseline rank 90) preserving E & N -> ALLOWED (200)
    escalated = _valid_override_steps(users)
    escalated[3]["tier_code"] = "SHAREHOLDERS"
    escalated[3]["body"] = "Shareholders"
    res_ok = client.post(
        f"/api/exceptions/{exc_id}/maker-draft",
        json={
            "breach_reason": "APPROVER_UNAVAILABLE",
            "justification": "Upward escalation to Shareholders preserving BRPC (E) and CBB (N).",
            "evidence_sha256": _sha256_sample("reg-up-ok"),
            "ttl_hours": 48,
            "override_chain": escalated,
        },
        headers={"Authorization": f"Bearer {tokens['exc.doaadmin@doa.local']}"},
    )
    assert res_ok.status_code == 200
    assert res_ok.json()["status"] == "PENDING_CHECKER"


def test_e_expired_ttl_blocks_execution_and_marks_expired(client, exception_env):
    """(e) Passing ttl_expires_at immediately transitions active exception to EXPIRED and halts execution."""
    tokens = exception_env["tokens"]
    users = exception_env["users"]

    intake = client.post(
        "/api/exceptions/intake",
        json={
            "case_id": "CASE-TTL-EXP",
            "decision_area_id": "DOA-NONREG-N",
            "breach_reason": "THRESHOLD_EXCEEDED",
            "justification": "Testing automatic TTL expiration guardrails.",
        },
        headers={"Authorization": f"Bearer {tokens['exc.requester@doa.local']}"},
    )
    exc_id = intake.json()["id"]

    client.post(
        f"/api/exceptions/{exc_id}/maker-draft",
        json={
            "breach_reason": "THRESHOLD_EXCEEDED",
            "justification": "Testing automatic TTL expiration guardrails.",
            "evidence_sha256": _sha256_sample("ttl-doc"),
            "ttl_hours": 1,
            "override_chain": _valid_override_steps(users),
        },
        headers={"Authorization": f"Bearer {tokens['exc.doaadmin@doa.local']}"},
    )
    client.post(
        f"/api/exceptions/{exc_id}/checker-review",
        json={"decision": "APPROVE", "notes": "Approved for 1h TTL test"},
        headers={"Authorization": f"Bearer {tokens['exc.govadmin@doa.local']}"},
    )

    # Simulate elapsed TTL window in database
    from tests.conftest import TestingSessionLocal

    db = TestingSessionLocal()
    try:
        exc_row = db.query(CaseException).filter(CaseException.id == exc_id).first()
        exc_row.ttl_expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        db.commit()
    finally:
        db.close()

    # Runtime execution must halt and return 410 GONE, while transitioning status to EXPIRED
    exec_res = client.post(
        f"/api/exceptions/{exc_id}/execute-step",
        json={"comment": "Late sign-off attempt"},
        headers={"Authorization": f"Bearer {tokens['exc.proposer@doa.local']}"},
    )
    assert exec_res.status_code == 410

    get_res = client.get(
        f"/api/exceptions/{exc_id}",
        headers={"Authorization": f"Bearer {tokens['exc.requester@doa.local']}"},
    )
    assert get_res.status_code == 200
    assert get_res.json()["status"] == "EXPIRED"

    # Runtime resolver must NOT return expired override; falls back to MASTER_DOA_MATRIX
    res_chain = client.get(
        "/api/exceptions/resolve/CASE-TTL-EXP?decision_area_id=DOA-NONREG-N",
        headers={"Authorization": f"Bearer {tokens['exc.requester@doa.local']}"},
    )
    assert res_chain.status_code == 200
    assert res_chain.json()["source"] == "MASTER_DOA_MATRIX"


def test_f_audit_immutability_and_tamper_detection_and_iam_dual_signoff(client, exception_env):
    """
    (f) DB triggers block UPDATE/DELETE on audit_logs for all roles, ledger verification
    passes on clean chain and flags exact tampered log_id if modified, plus Sys Admin IAM dual sign-off.
    """
    tokens = exception_env["tokens"]
    users = exception_env["users"]

    # Sys Admin submits IAM dual-control request to grant DOA_ADMIN -> PENDING_GOVERNANCE_SIGNOFF
    iam_res = client.post(
        "/api/sysadmin/iam/role-requests",
        json={
            "target_user_id": users["exc.requester@doa.local"]["id"],
            "requested_role": "DOA_ADMIN",
            "justification": "Backup DOA Admin coverage for Q4.",
        },
        headers={"Authorization": f"Bearer {tokens['exc.sysadmin@doa.local']}"},
    )
    assert iam_res.status_code == 200
    assert iam_res.json()["requires_governance_signoff"] is True
    iam_id = iam_res.json()["id"]

    # Sys Admin cannot self-sign-off privileged IAM role grant
    sys_self_sign = client.post(
        f"/api/sysadmin/iam/role-requests/{iam_id}/signoff",
        json={"decision": "APPROVE", "notes": "Attempting self sign-off"},
        headers={"Authorization": f"Bearer {tokens['exc.sysadmin@doa.local']}"},
    )
    assert sys_self_sign.status_code == 403

    # Governance Admin signs off -> IAM_ROLE_CHANGED written to cryptographic ledger
    gov_sign = client.post(
        f"/api/sysadmin/iam/role-requests/{iam_id}/signoff",
        json={"decision": "APPROVE", "notes": "Dual-control co-signature approved."},
        headers={"Authorization": f"Bearer {tokens['exc.govadmin@doa.local']}"},
    )
    assert gov_sign.status_code == 200
    assert gov_sign.json()["status"] == "APPROVED"

    # Ledger verification passes before tampering
    verify_ok = client.get(
        "/api/exceptions/ledger/verify",
        headers={"Authorization": f"Bearer {tokens['exc.govadmin@doa.local']}"},
    )
    assert verify_ok.status_code == 200
    assert verify_ok.json()["valid"] is True
    assert verify_ok.json()["total_records"] > 0

    from tests.conftest import TestingSessionLocal

    db = TestingSessionLocal()
    try:
        latest_log = db.query(AuditLog).order_by(AuditLog.id.desc()).first()
        target_log_id = latest_log.id

        # 1. Verify DB trigger strictly blocks UPDATE and DELETE on audit_logs
        with pytest.raises(DatabaseError):
            db.execute(
                text("UPDATE audit_logs SET comment = 'Tampered!' WHERE id = :lid"),
                {"lid": target_log_id},
            )
            db.commit()
        db.rollback()

        with pytest.raises(DatabaseError):
            db.execute(text("DELETE FROM audit_logs WHERE id = :lid"), {"lid": target_log_id})
            db.commit()
        db.rollback()

        # 2. Simulate rogue raw storage tampering by temporarily dropping trigger, mutating row, and restoring trigger
        db.execute(text("DROP TRIGGER IF EXISTS trg_audit_logs_block_update"))
        db.execute(
            text("UPDATE audit_logs SET comment = 'Rogue Tampered Payload' WHERE id = :lid"),
            {"lid": target_log_id},
        )
        db.execute(
            text(
                """
                CREATE TRIGGER IF NOT EXISTS trg_audit_logs_block_update
                BEFORE UPDATE ON audit_logs
                BEGIN
                    SELECT RAISE(ABORT, 'IMMUTABLE_AUDIT_LEDGER: UPDATE forbidden on audit_logs');
                END;
                """
            )
        )
        db.commit()
    finally:
        db.close()

    # Ledger verification MUST detect tampering and flag exact log_id
    verify_bad = client.get(
        "/api/exceptions/ledger/verify",
        headers={"Authorization": f"Bearer {tokens['exc.sysadmin@doa.local']}"},
    )
    assert verify_bad.status_code == 200
    assert verify_bad.json()["valid"] is False
    assert verify_bad.json()["tampered_log_id"] == target_log_id
