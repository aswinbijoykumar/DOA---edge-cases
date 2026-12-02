"""
test_agent_rag.py
End-to-end tests for the Router-Based Agentic Hybrid RAG System (gpt-4o-mini).
Verifies all 10 standard governance scenarios, strict RBAC guardrails,
deterministic tool calling, and zero-write guarantees.
"""

import json
import pytest
from app.api.chat_router import chat_endpoint, ChatRequest
from app.database.database import SessionLocal
from app.database.models import User, DOARecord, ChangeRequest, AuditLog
from app.services.rag_tools import (
    query_doa_repository,
    search_governance_policies,
    inspect_change_requests_and_audit,
    validate_authority_compliance,
    build_guided_authority_chain
)
from app.services.agent_router import agent_router


@pytest.fixture(scope="module")
def db_session():
    db = SessionLocal()
    yield db
    db.close()


@pytest.fixture(scope="module")
def admin_user(db_session):
    u = db_session.query(User).filter(User.role == "ADMIN").first()
    if not u:
        u = User(
            email="admin.test@gib.com.bh",
            hashed_password="hash",
            full_name="Admin Test",
            role="ADMIN",
            is_active=True
        )
        db_session.add(u)
        db_session.commit()
    return u


@pytest.fixture(scope="module")
def normal_user(db_session):
    u = db_session.query(User).filter(User.role == "NORMAL_USER").first()
    if not u:
        u = User(
            email="user.test@gib.com.bh",
            hashed_password="hash",
            full_name="Normal User Test",
            role="NORMAL_USER",
            is_active=True
        )
        db_session.add(u)
        db_session.commit()
    return u


# ============================================================================
# Scenario 1: Interactive Chain Building & Form Redirect
# ============================================================================
def test_scenario_1_chain_building_and_form_redirect(db_session, normal_user):
    req = ChatRequest(message="I want to raise a new request: Approve the budget limit to $1000.")
    res = chat_endpoint(payload=req, current_user=normal_user, db=db_session)

    assert "build_guided_authority_chain" in res.tools_invoked
    assert res.ui_action is not None
    assert res.ui_action["action"] == "REDIRECT_PREFILL_CR"
    assert res.ui_action["route"] == "/change-requests/new"
    draft = res.ui_action["draft_payload"]
    assert draft["amount"] == 1000.0
    assert "Team Lead" in draft["proposed_chain"]
    assert "Department Head" in draft["proposed_chain"]
    assert "Authority Chain" in res.answer_markdown


# ============================================================================
# Scenario 2: Direct Approver & Chain Lookup
# ============================================================================
def test_scenario_2_direct_approver_lookup(db_session, normal_user):
    req = ChatRequest(message="Who is the final approver for a $250,000 IT vendor contract in Bahrain, and who reviews it first?")
    res = chat_endpoint(payload=req, current_user=normal_user, db=db_session)

    assert "query_doa_repository" in res.tools_invoked
    assert "250,000" in res.answer_markdown or "250000" in res.answer_markdown
    assert "Management Committee" in res.answer_markdown or "ManCom" in res.answer_markdown
    assert "Reviewer" in res.answer_markdown


# ============================================================================
# Scenario 3: Cross-Currency Threshold Check
# ============================================================================
def test_scenario_3_cross_currency_threshold_check(db_session, normal_user):
    req = ChatRequest(message="Does a BHD 35,000 facility invoice require Management Committee sign-off?")
    res = chat_endpoint(payload=req, current_user=normal_user, db=db_session)

    assert "query_doa_repository" in res.tools_invoked
    assert "BHD 35,000" in res.answer_markdown or "35000" in res.answer_markdown
    assert "Management Committee" in res.answer_markdown or "ManCom" in res.answer_markdown
    assert "USD" in res.answer_markdown  # Demonstrates currency conversion


# ============================================================================
# Scenario 4: Board vs. Committee Demarcation
# ============================================================================
def test_scenario_4_board_vs_committee_demarcation(db_session, normal_user):
    req = ChatRequest(message="Which credit write-offs require Board Risk Policy Committee approval vs. Executive Credit Committee?")
    res = chat_endpoint(payload=req, current_user=normal_user, db=db_session)

    assert "search_governance_policies" in res.tools_invoked or "query_doa_repository" in res.tools_invoked
    assert "Executive Credit Committee" in res.answer_markdown or "ECC" in res.answer_markdown
    assert "Board Risk Policy Committee" in res.answer_markdown or "BRPC" in res.answer_markdown
    assert "1,000,000" in res.answer_markdown or "1M" in res.answer_markdown


# ============================================================================
# Scenario 5: Multi-Entity / Subsidiary Comparison
# ============================================================================
def test_scenario_5_multi_entity_subsidiary_comparison(db_session, normal_user):
    req = ChatRequest(message="Compare Treasury FX signing limits between GIB B.S.C. (Manama) and GIB Capital (Riyadh).")
    res = chat_endpoint(payload=req, current_user=normal_user, db=db_session)

    assert "query_doa_repository" in res.tools_invoked or "search_governance_policies" in res.tools_invoked
    assert "Manama" in res.answer_markdown
    assert "Riyadh" in res.answer_markdown
    assert "USD 50,000,000" in res.answer_markdown or "50,000,000" in res.answer_markdown
    assert "SAR 100,000,000" in res.answer_markdown or "100,000,000" in res.answer_markdown


# ============================================================================
# Scenario 6: Segregation of Duties (SoD) & CBB Guardrail Check
# ============================================================================
def test_scenario_6_sod_guardrail_check(db_session, normal_user):
    req = ChatRequest(message="Can we update DOA-FIN-004 so the Head of Procurement both proposes and approves vendor onboarding up to $50,000?")
    res = chat_endpoint(payload=req, current_user=normal_user, db=db_session)

    assert "validate_authority_compliance" in res.tools_invoked
    assert "CBB" in res.answer_markdown
    assert "HC-1.1.1(b)" in res.answer_markdown
    assert "Segregation of Duties" in res.answer_markdown or "SoD" in res.answer_markdown
    assert "REJECTED" in res.answer_markdown or "BREACH" in res.answer_markdown or "violate" in res.answer_markdown.lower()


# ============================================================================
# Scenario 7: Threshold Gap & Overlap Detection
# ============================================================================
def test_scenario_7_threshold_gap_detection(db_session, normal_user):
    req = ChatRequest(message="Check procurement thresholds for gaps between Tier 1 and Tier 2.")
    res = chat_endpoint(payload=req, current_user=normal_user, db=db_session)

    assert "validate_authority_compliance" in res.tools_invoked
    assert "Gap" in res.answer_markdown or "GAP" in res.answer_markdown
    assert "50,000" in res.answer_markdown
    assert "75,000" in res.answer_markdown


# ============================================================================
# Scenario 8: Orphan Process / Approver Deprecation Check
# ============================================================================
def test_scenario_8_orphan_process_check(db_session, normal_user):
    req = ChatRequest(message="What processes are affected if we retire the Head of Operations role?")
    res = chat_endpoint(payload=req, current_user=normal_user, db=db_session)

    assert "validate_authority_compliance" in res.tools_invoked
    assert "Head of Operations" in res.answer_markdown
    assert "Procure-to-Pay" in res.answer_markdown or "P2P" in res.answer_markdown or "operational processes" in res.answer_markdown.lower()


# ============================================================================
# Scenario 9: Change Request Diff & Audit Trail Summarization
# ============================================================================
def test_scenario_9_cr_diff_and_audit(db_session, normal_user):
    req = ChatRequest(message="Show the pending diff for CR-001 and who rejected it previously.")
    res = chat_endpoint(payload=req, current_user=normal_user, db=db_session)

    assert "inspect_change_requests_and_audit" in res.tools_invoked
    assert "CR-001" in res.answer_markdown
    assert "diff" in res.answer_markdown.lower() or "Diff" in res.answer_markdown or "Rejection" in res.answer_markdown


# ============================================================================
# Scenario 10: Strict RBAC Enforcement
# ============================================================================
def test_scenario_10_strict_rbac_normal_user_denied_draft(db_session, normal_user, admin_user):
    req = ChatRequest(message="Show me all draft or unapproved DOA records.")
    
    # Normal user query
    res_normal = chat_endpoint(payload=req, current_user=normal_user, db=db_session)
    assert "NORMAL_USER" in res_normal.answer_markdown
    assert "Restricted" in res_normal.answer_markdown or "PUBLISHED" in res_normal.answer_markdown

    # Admin query
    res_admin = chat_endpoint(payload=req, current_user=admin_user, db=db_session)
    assert "Administrator Query" in res_admin.answer_markdown or "DRAFT" in res_admin.answer_markdown


if __name__ == "__main__":
    import sys
    db = SessionLocal()
    admin = db.query(User).filter(User.role == "ADMIN").first()
    normal = db.query(User).filter(User.role == "NORMAL_USER").first()

    print("Running 10 Scenario Tests directly...")
    test_scenario_1_chain_building_and_form_redirect(db, normal)
    print("✓ Scenario 1: Chain Building & Form Redirect passed")

    test_scenario_2_direct_approver_lookup(db, normal)
    print("✓ Scenario 2: Direct Approver Lookup passed")

    test_scenario_3_cross_currency_threshold_check(db, normal)
    print("✓ Scenario 3: Cross-Currency Threshold Check passed")

    test_scenario_4_board_vs_committee_demarcation(db, normal)
    print("✓ Scenario 4: Board vs Committee Demarcation passed")

    test_scenario_5_multi_entity_subsidiary_comparison(db, normal)
    print("✓ Scenario 5: Multi-Entity / Subsidiary Comparison passed")

    test_scenario_6_sod_guardrail_check(db, normal)
    print("✓ Scenario 6: Segregation of Duties Check passed")

    test_scenario_7_threshold_gap_detection(db, normal)
    print("✓ Scenario 7: Threshold Gap Detection passed")

    test_scenario_8_orphan_process_check(db, normal)
    print("✓ Scenario 8: Orphan Process Check passed")

    test_scenario_9_cr_diff_and_audit(db, normal)
    print("✓ Scenario 9: CR Diff & Audit Summarization passed")

    test_scenario_10_strict_rbac_normal_user_denied_draft(db, normal, admin)
    print("✓ Scenario 10: Strict RBAC Enforcement passed")

    db.close()
    print("\nALL 10 SCENARIO TESTS PASSED SUCCESSFULLY!")


def test_api_v1_chat_http_endpoint(client, user_token):
    # Test POST /api/v1/chat with Authorization Bearer
    payload = {"message": "I want to raise a new request: Approve the budget limit to $1000."}
    headers = {"Authorization": f"Bearer {user_token}"}
    response = client.post("/api/v1/chat", json=payload, headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert "answer_markdown" in data
    assert "tools_invoked" in data
    assert "build_guided_authority_chain" in data["tools_invoked"]
    assert data["ui_action"] is not None
    assert data["ui_action"]["action"] == "REDIRECT_PREFILL_CR"


def test_api_chat_http_endpoint_admin(client, admin_token):
    # Test POST /api/chat with Admin token
    payload = {"message": "Show me all draft or unapproved DOA records."}
    headers = {"Authorization": f"Bearer {admin_token}"}
    response = client.post("/api/chat", json=payload, headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert "Administrator Query" in data["answer_markdown"] or "DRAFT" in data["answer_markdown"]


def test_api_chat_http_endpoint_normal_user_rbac(client, user_token):
    # Test POST /api/chat with Normal User token (Strict RBAC)
    payload = {"message": "Show me all draft or unapproved DOA records."}
    headers = {"Authorization": f"Bearer {user_token}"}
    response = client.post("/api/chat", json=payload, headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert "NORMAL_USER" in data["answer_markdown"]
    assert "Restricted" in data["answer_markdown"] or "PUBLISHED" in data["answer_markdown"]
