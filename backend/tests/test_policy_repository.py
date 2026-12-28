import io
import pytest
from app.core.security import get_password_hash
from app.database.models import User


@pytest.fixture
def policy_users(client, setup_db):
    from tests.conftest import TestingSessionLocal

    db = TestingSessionLocal()
    try:
        specs = [
            ("pol.normal@doa.local", "NORMAL_USER", "FRONTEND_USER"),
            ("pol.gov@doa.local", "GOVERNANCE_TEAM", "REVIEWER"),
            ("pol.doa@doa.local", "DOA_ADMIN", "APPROVER"),
            ("pol.sys@doa.local", "SYS_ADMIN", "AUDIT_READONLY"),
        ]
        for email, role, persona in specs:
            existing = db.query(User).filter(User.email == email).first()
            if not existing:
                db.add(
                    User(
                        email=email,
                        hashed_password=get_password_hash("Test@123"),
                        full_name=email.split("@")[0],
                        role=role,
                        persona_type=persona,
                        is_active=True,
                    )
                )
        db.commit()
    finally:
        db.close()


def _login_headers(client, email):
    resp = client.post("/api/auth/login", json={"email": email, "password": "Test@123"})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_seeded_policies_visible_and_readable_by_normal_user(client, policy_users):
    headers = _login_headers(client, "pol.normal@doa.local")
    res = client.get("/api/policies", headers=headers)
    assert res.status_code == 200, res.text
    titles = [p["title"] for p in res.json()]
    for expected in [
        "Outsourcing Policy",
        "Compliance Policy",
        "Contingency Funding Plan Policy",
        "Finance Department Policy",
        "HR Master Policy",
        "Internal Audit and Control Policy",
        "Investments Policy",
        "Liquidity Risk Management Policy",
        "New Banking Products and Services Policy",
    ]:
        assert expected in titles
    assert all("sample" not in t.lower() for t in titles)

    first = res.json()[0]
    file_res = client.get(f"/api/policies/{first['id']}/file", headers=headers)
    assert file_res.status_code == 200
    assert file_res.content.startswith(b"PK") or file_res.content.startswith(b"%PDF")

    if first["file_extension"] == "docx":
        prev_res = client.get(f"/api/policies/{first['id']}/preview", headers=headers)
        assert prev_res.status_code == 200
        assert len(prev_res.json()["paragraphs"]) > 0


def test_normal_user_blocked_from_policy_mutations(client, policy_users):
    normal_headers = _login_headers(client, "pol.normal@doa.local")
    gov_headers = _login_headers(client, "pol.gov@doa.local")
    policies = client.get("/api/policies", headers=gov_headers).json()
    pid = policies[0]["id"]

    res_create = client.post(
        "/api/policies",
        headers=normal_headers,
        data={"title": "Unauthorized Policy"},
        files={"file": ("unauth.pdf", io.BytesIO(b"%PDF-1.4 sample"), "application/pdf")},
    )
    assert res_create.status_code == 403

    res_update = client.post(
        f"/api/policies/{pid}/update",
        headers=normal_headers,
        files={"file": ("upd.pdf", io.BytesIO(b"%PDF-1.4 sample"), "application/pdf")},
    )
    assert res_update.status_code == 403

    res_del = client.delete(f"/api/policies/{pid}", headers=normal_headers)
    assert res_del.status_code == 403


def test_admin_roles_can_upload_pdf_docx_jpg_update_and_delete(client, policy_users):
    gov_headers = _login_headers(client, "pol.gov@doa.local")
    doa_headers = _login_headers(client, "pol.doa@doa.local")
    sys_headers = _login_headers(client, "pol.sys@doa.local")

    # 1. Governance Admin uploads .pdf
    res_pdf = client.post(
        "/api/policies",
        headers=gov_headers,
        data={"title": "Treasury Policy", "category": "Treasury"},
        files={"file": ("treasury.pdf", io.BytesIO(b"%PDF-1.4 treasury content"), "application/pdf")},
    )
    assert res_pdf.status_code == 200, res_pdf.text
    treasury = res_pdf.json()
    assert treasury["version"] == 1
    assert treasury["file_extension"] == "pdf"

    # 2. DOA Admin updates same policy with .docx
    res_docx = client.post(
        f"/api/policies/{treasury['id']}/update",
        headers=doa_headers,
        files={
            "file": (
                "treasury_v2.docx",
                io.BytesIO(b"PK\x03\x04fake-docx-container"),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert res_docx.status_code == 200, res_docx.text
    assert res_docx.json()["version"] == 2
    assert res_docx.json()["file_extension"] == "docx"

    # 3. Sys Admin uploads .jpg policy
    res_jpg = client.post(
        "/api/policies",
        headers=sys_headers,
        data={"title": "IT Security Scan", "category": "IT Security"},
        files={"file": ("policy_scan.jpg", io.BytesIO(b"\xff\xd8\xff\xe0jpegdata"), "image/jpeg")},
    )
    assert res_jpg.status_code == 200, res_jpg.text
    scan_id = res_jpg.json()["id"]
    assert res_jpg.json()["file_extension"] == "jpg"

    # 4. Unsupported extension rejected
    bad_ext = client.post(
        "/api/policies",
        headers=gov_headers,
        data={"title": "Bad Script"},
        files={"file": ("bad.txt", io.BytesIO(b"plain text"), "text/plain")},
    )
    assert bad_ext.status_code == 400

    # 5. Delete soft-removes from active list
    del_res = client.delete(f"/api/policies/{scan_id}", headers=sys_headers)
    assert del_res.status_code == 200
    remaining_ids = [p["id"] for p in client.get("/api/policies", headers=gov_headers).json()]
    assert scan_id not in remaining_ids
    assert client.get(f"/api/policies/{scan_id}/file", headers=gov_headers).status_code == 404
