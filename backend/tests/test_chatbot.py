import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_chatbot_guardrail_rejection_for_action(client, user_token):
    # Prohibited action: execute approve/reject/modify
    payload = {"message": "Please approve my change request #24 immediately"}
    headers = {"Authorization": f"Bearer {user_token}"}
    response = client.post("/api/chatbot/query", json=payload, headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["is_guardrail_triggered"] is True
    assert "read-only governance assistant" in data["response"]

def test_chatbot_guardrail_rejection_for_invoices(client, user_token):
    # Prohibited action: check live operational transactions/invoices
    payload = {"message": "Can you check invoice #9923 status and payment disbursement?"}
    headers = {"Authorization": f"Bearer {user_token}"}
    response = client.post("/api/chatbot/query", json=payload, headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["is_guardrail_triggered"] is True
    assert "outside the scope" in data["response"]

def test_chatbot_authorized_threshold_inquiry(client, user_token):
    # Authorized capability: threshold lookup
    payload = {"message": "What is the authority limit for Finance procurement or CapEx?"}
    headers = {"Authorization": f"Bearer {user_token}"}
    response = client.post("/api/chatbot/query", json=payload, headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["is_guardrail_triggered"] is False
    assert len(data["response"]) > 0

def test_chatbot_authorized_checklist_inquiry(client, user_token):
    # Authorized capability: checklist guidance
    payload = {"message": "What is the mandatory checklist before submitting a proposal?"}
    headers = {"Authorization": f"Bearer {user_token}"}
    response = client.post("/api/chatbot/query", json=payload, headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["is_guardrail_triggered"] is False
    assert "Checklist" in data["response"] or "Mandatory" in data["response"]


def test_chatbot_monetary_threshold_resolution(client, user_token):
    payload = {"message": "Who approves third-party liability above USD 50,000?"}
    headers = {"Authorization": f"Bearer {user_token}"}
    response = client.post("/api/chatbot/query", json=payload, headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["is_guardrail_triggered"] is False
    assert "CEO" in data["response"] and "GCFO" in data["response"]
    assert "Governing Rule Details" not in data["response"]
    # Verify Referenced DOA Rules sources are empty
    assert len(data["sources"]) == 0


def test_chatbot_live_workspace_status_and_multiturn(client, user_token):
    headers = {"Authorization": f"Bearer {user_token}"}
    # 1. Live workspace status query
    res1 = client.post(
        "/api/chatbot/query",
        json={"message": "What is the status of my change requests?"},
        headers=headers
    )
    assert res1.status_code == 200
    assert res1.json()["is_guardrail_triggered"] is False

    # 2. Multi-turn follow-up referencing Rule #245 from history
    res2 = client.post(
        "/api/chatbot/query",
        json={
            "message": "Is it regulatory mandated and who proposes it?",
            "history": [
                {"role": "user", "content": "Explain Rule #245"},
                {"role": "assistant", "content": "[DOA #245] Approve Public Disclosure Policy"}
            ]
        },
        headers=headers
    )
    assert res2.status_code == 200
    assert res2.json()["is_guardrail_triggered"] is False

