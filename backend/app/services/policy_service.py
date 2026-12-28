import hashlib
import os
import re
import uuid
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.database.models import User
from app.database.policy_models import PolicyDocument
from app.services.audit_service import log_audit

POLICY_STORAGE_DIR = Path(__file__).resolve().parents[2] / "storage" / "policies"
DUMMY_DOCS_DIR = Path(__file__).resolve().parents[3] / "frontend" / "src" / "dummyDocs"
MAX_POLICY_FILE_BYTES = 25 * 1024 * 1024  # 25 MB

EXTENSION_CONTENT_TYPES: Dict[str, str] = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}

LEGACY_SEED_TITLES = {
    "Finance Policy",
    "Governance Policy",
    "Risk Policy",
    "Compliance Policy",
    "HR Policy",
    "Administration Policy",
}

DEFAULT_POLICY_SEEDS: List[Dict[str, Any]] = [
    {
        "display_order": 1,
        "title": "Outsourcing Policy",
        "category": "Outsourcing",
        "source_filename": "Sample_Outsourcing_Policy.docx",
        "description": "Third-party outsourcing governance, vendor due diligence, and delegation controls.",
    },
    {
        "display_order": 2,
        "title": "Compliance Policy",
        "category": "Compliance",
        "source_filename": "Sample_Compliance_Policy.docx",
        "description": "Regulatory compliance risk management and statutory control framework.",
    },
    {
        "display_order": 3,
        "title": "Contingency Funding Plan Policy",
        "category": "Contingency Funding",
        "source_filename": "Sample_Contingency_Funding_Plan_Policy.docx",
        "description": "Contingency liquidity triggers, emergency funding escalation, and recovery governance.",
    },
    {
        "display_order": 4,
        "title": "Finance Department Policy",
        "category": "Finance",
        "source_filename": "Sample_Finance_Department_Policy.docx",
        "description": "Finance department expenditure limits, accounting controls, and capital delegation policy.",
    },
    {
        "display_order": 5,
        "title": "HR Master Policy",
        "category": "Human Resources",
        "source_filename": "Sample_HR_Master_Policy.docx",
        "description": "Human resources master governance, acting authorities, and personnel approvals.",
    },
    {
        "display_order": 6,
        "title": "Internal Audit and Control Policy",
        "category": "Internal Audit",
        "source_filename": "Sample_Internal_Audit_and_Control_Policy.docx",
        "description": "Internal audit independence, assurance reviews, and internal control governance.",
    },
    {
        "display_order": 7,
        "title": "Investments Policy",
        "category": "Investments",
        "source_filename": "Sample_Investments_Policy.docx",
        "description": "Institutional investment limits, portfolio mandates, and approval authorities.",
    },
    {
        "display_order": 8,
        "title": "Liquidity Risk Management Policy",
        "category": "Liquidity Risk",
        "source_filename": "Sample_Liquidity_Risk_Management_Policy.docx",
        "description": "Liquidity ratios, stress buffer governance, and ALCO delegation rules.",
    },
    {
        "display_order": 9,
        "title": "New Banking Products and Services Policy",
        "category": "Products & Services",
        "source_filename": "Sample_New_Banking_Products_and_Services_Policy.docx",
        "description": "Product risk assessment, regulatory sign-off, and new service launch governance.",
    },
]


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def clean_policy_title(raw_title: Optional[str]) -> str:
    """Normalize policy display title and strip any leading 'Sample' keyword."""
    text = (raw_title or "").strip()
    text = re.sub(r"^(?:sample[\s_-]*)+", "", text, flags=re.IGNORECASE).strip()
    return re.sub(r"\s+", " ", text)


def _ensure_storage_dir() -> Path:
    POLICY_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    return POLICY_STORAGE_DIR


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_sample_policy_pdf(title: str, category: str, description: str) -> bytes:
    """Build a valid, zero-dependency single-page PDF fallback document."""
    lines = [
        "PRO NEXUS DOA PORTAL - POLICY REPOSITORY",
        f"Policy Title: {title}",
        f"Category: {category}",
        "",
        description[:95],
        description[95:190] if len(description) > 95 else "",
    ]
    text_ops = ["BT", "/F1 14 Tf", "50 750 Td", "18 TL"]
    for idx, line in enumerate(lines):
        if idx == 1:
            text_ops.append("/F1 11 Tf")
        if line:
            text_ops.append(f"({_pdf_escape(line)}) Tj")
        text_ops.append("T*")
    text_ops.append("ET")
    stream_data = "\n".join(text_ops).encode("latin-1", errors="replace")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n",
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        f"5 0 obj\n<< /Length {len(stream_data)} >>\nstream\n".encode("ascii") + stream_data + b"\nendstream\nendobj\n",
    ]

    buffer = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(buffer))
        buffer.extend(obj)

    xref_pos = len(buffer)
    buffer.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    buffer.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buffer.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buffer.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(buffer)


def _sanitize_filename(filename: Optional[str]) -> Tuple[str, str]:
    raw_name = os.path.basename((filename or "policy.pdf").strip()) or "policy.pdf"
    ext = Path(raw_name).suffix.lower()
    if ext not in EXTENSION_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file format. Only .pdf, .docx, and .jpg/.jpeg files are permitted.",
        )
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(raw_name).stem).strip("._") or "policy_document"
    safe_original = f"{stem[:80]}{ext}"
    return safe_original, ext


def _validate_file_signature(ext: str, content: bytes) -> None:
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded policy document cannot be empty.")
    if len(content) > MAX_POLICY_FILE_BYTES:
        raise HTTPException(status_code=400, detail="Policy document exceeds 25 MB upload limit.")

    if ext == ".pdf" and not content.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="Invalid PDF file: missing %PDF file header.")
    if ext == ".docx" and not content.startswith(b"PK"):
        raise HTTPException(status_code=400, detail="Invalid DOCX file: expected Office Open XML container.")
    if ext in {".jpg", ".jpeg"} and not content.startswith(b"\xff\xd8\xff"):
        raise HTTPException(status_code=400, detail="Invalid JPG file: missing JPEG image signature.")


def _save_policy_bytes(safe_original: str, ext: str, content: bytes) -> Tuple[str, str]:
    _ensure_storage_dir()
    stored_name = f"{uuid.uuid4().hex}_{safe_original}"
    dest = (POLICY_STORAGE_DIR / stored_name).resolve()
    if dest.parent != POLICY_STORAGE_DIR.resolve():
        raise HTTPException(status_code=400, detail="Invalid storage destination.")
    dest.write_bytes(content)
    sha256_hex = hashlib.sha256(content).hexdigest()
    return stored_name, sha256_hex


def seed_default_policies(db: Session) -> int:
    """
    Idempotently seed the 9 Policy Repository items matching frontend/src/dummyDocs
    (without the 'Sample' prefix in Policy Name). Upgrades untouched legacy 6-row seeds cleanly.
    """
    existing_rows = db.query(PolicyDocument).all()
    if existing_rows:
        existing_titles = {r.title for r in existing_rows}
        untouched_legacy = (
            len(existing_rows) == len(LEGACY_SEED_TITLES)
            and existing_titles == LEGACY_SEED_TITLES
            and all(r.version == 1 and r.is_active and r.uploaded_by == "governance@doa.local" for r in existing_rows)
        )
        if not untouched_legacy:
            return 0
        for row in existing_rows:
            db.delete(row)
        db.flush()

    _ensure_storage_dir()
    created = 0
    for item in DEFAULT_POLICY_SEEDS:
        src_path = DUMMY_DOCS_DIR / item["source_filename"]
        if src_path.exists():
            content = src_path.read_bytes()
            ext = ".docx"
            slug = re.sub(r"[^a-z0-9]+", "_", item["title"].lower()).strip("_")
            file_name = f"{slug}.docx"
        else:
            content = build_sample_policy_pdf(item["title"], item["category"], item["description"])
            ext = ".pdf"
            slug = re.sub(r"[^a-z0-9]+", "_", item["title"].lower()).strip("_")
            file_name = f"{slug}.pdf"

        stored_name, sha256_hex = _save_policy_bytes(file_name, ext, content)

        db.add(
            PolicyDocument(
                display_order=item["display_order"],
                title=item["title"],
                category=item["category"],
                description=item["description"],
                file_name=file_name,
                file_path=stored_name,
                content_type=EXTENSION_CONTENT_TYPES[ext],
                file_size_bytes=len(content),
                sha256_hash=sha256_hex,
                version=1,
                is_active=True,
                uploaded_by="governance@doa.local",
                created_at=utcnow(),
                updated_at=utcnow(),
            )
        )
        created += 1

    db.commit()
    return created


def format_policy(doc: PolicyDocument) -> Dict[str, Any]:
    ext = Path(doc.file_name).suffix.lower().lstrip(".") or "pdf"
    return {
        "id": doc.id,
        "display_order": doc.display_order,
        "title": clean_policy_title(doc.title) or doc.title,
        "category": doc.category,
        "description": doc.description or "",
        "file_name": doc.file_name,
        "file_extension": ext,
        "content_type": doc.content_type,
        "file_size_bytes": doc.file_size_bytes,
        "sha256_hash": doc.sha256_hash,
        "version": doc.version,
        "is_active": doc.is_active,
        "uploaded_by": doc.uploaded_by,
        "created_at": doc.created_at,
        "updated_at": doc.updated_at,
    }


def list_active_policies(db: Session) -> List[Dict[str, Any]]:
    rows = (
        db.query(PolicyDocument)
        .filter(PolicyDocument.is_active == True)
        .order_by(PolicyDocument.display_order.asc(), PolicyDocument.id.asc())
        .all()
    )
    return [format_policy(r) for r in rows]


def get_active_policy_or_404(db: Session, policy_id: int) -> PolicyDocument:
    doc = (
        db.query(PolicyDocument)
        .filter(PolicyDocument.id == policy_id, PolicyDocument.is_active == True)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail=f"Policy #{policy_id} not found.")
    return doc


def resolve_policy_file_path(doc: PolicyDocument) -> Path:
    base = POLICY_STORAGE_DIR.resolve()
    target = (base / os.path.basename(doc.file_path)).resolve()
    if target.parent != base or not target.exists():
        raise HTTPException(status_code=404, detail="Policy document file is missing from storage.")
    return target


def extract_docx_preview_paragraphs(doc: PolicyDocument) -> List[str]:
    """Extract readable paragraphs from a .docx archive using stdlib zipfile + ElementTree."""
    file_path = resolve_policy_file_path(doc)
    if Path(doc.file_name).suffix.lower() != ".docx":
        return []
    try:
        with zipfile.ZipFile(file_path, "r") as zf:
            xml_bytes = zf.read("word/document.xml")
        root = ET.fromstring(xml_bytes)
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        paragraphs: List[str] = []
        for p in root.findall(".//w:p", ns):
            text = "".join(t.text or "" for t in p.findall(".//w:t", ns)).strip()
            if text:
                paragraphs.append(text)
        return paragraphs
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Unable to read .docx content: {exc}")


async def create_policy(
    db: Session,
    title: str,
    category: Optional[str],
    description: Optional[str],
    file: UploadFile,
    actor: User,
) -> Dict[str, Any]:
    clean_title = clean_policy_title(title)
    if not clean_title:
        raise HTTPException(status_code=400, detail="Policy title is required.")

    safe_original, ext = _sanitize_filename(file.filename)
    content = await file.read()
    _validate_file_signature(ext, content)
    stored_name, sha256_hex = _save_policy_bytes(safe_original, ext, content)

    max_order_row = db.query(PolicyDocument).order_by(PolicyDocument.display_order.desc()).first()
    next_order = (max_order_row.display_order + 1) if max_order_row else 1

    doc = PolicyDocument(
        display_order=next_order,
        title=clean_title,
        category=(category or clean_title).strip() or "Enterprise Policy",
        description=(description or "").strip() or f"{clean_title} uploaded via Policy Repository.",
        file_name=safe_original,
        file_path=stored_name,
        content_type=EXTENSION_CONTENT_TYPES[ext],
        file_size_bytes=len(content),
        sha256_hash=sha256_hex,
        version=1,
        is_active=True,
        uploaded_by=actor.email,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.add(doc)
    db.flush()

    log_audit(
        db=db,
        user_id=actor.id,
        user_email=actor.email,
        role=actor.role,
        action="POLICY_UPLOADED",
        entity="POLICY_DOCUMENT",
        record_id=str(doc.id),
        new_value={"title": doc.title, "file_name": doc.file_name, "version": doc.version, "sha256": doc.sha256_hash},
        comment=f"Uploaded new policy '{doc.title}' ({doc.file_name}).",
    )
    db.commit()
    db.refresh(doc)
    return format_policy(doc)


async def update_policy_document(
    db: Session,
    policy_id: int,
    file: UploadFile,
    title: Optional[str],
    category: Optional[str],
    description: Optional[str],
    actor: User,
) -> Dict[str, Any]:
    doc = get_active_policy_or_404(db, policy_id)
    safe_original, ext = _sanitize_filename(file.filename)
    content = await file.read()
    _validate_file_signature(ext, content)
    stored_name, sha256_hex = _save_policy_bytes(safe_original, ext, content)

    old_snapshot = {"title": doc.title, "file_name": doc.file_name, "version": doc.version, "sha256": doc.sha256_hash}

    cleaned = clean_policy_title(title)
    if cleaned:
        doc.title = cleaned
    if category and category.strip():
        doc.category = category.strip()
    if description is not None and description.strip():
        doc.description = description.strip()

    doc.file_name = safe_original
    doc.file_path = stored_name
    doc.content_type = EXTENSION_CONTENT_TYPES[ext]
    doc.file_size_bytes = len(content)
    doc.sha256_hash = sha256_hex
    doc.version = (doc.version or 1) + 1
    doc.uploaded_by = actor.email
    doc.updated_at = utcnow()
    db.flush()

    log_audit(
        db=db,
        user_id=actor.id,
        user_email=actor.email,
        role=actor.role,
        action="POLICY_UPDATED",
        entity="POLICY_DOCUMENT",
        record_id=str(doc.id),
        old_value=old_snapshot,
        new_value={"title": doc.title, "file_name": doc.file_name, "version": doc.version, "sha256": doc.sha256_hash},
        comment=f"Updated policy '{doc.title}' to v{doc.version} ({doc.file_name}).",
    )
    db.commit()
    db.refresh(doc)
    return format_policy(doc)


def delete_policy_document(db: Session, policy_id: int, actor: User) -> Dict[str, Any]:
    doc = get_active_policy_or_404(db, policy_id)
    old_snapshot = {"title": doc.title, "file_name": doc.file_name, "version": doc.version, "is_active": True}

    doc.is_active = False
    doc.updated_at = utcnow()
    db.flush()

    log_audit(
        db=db,
        user_id=actor.id,
        user_email=actor.email,
        role=actor.role,
        action="POLICY_DELETED",
        entity="POLICY_DOCUMENT",
        record_id=str(doc.id),
        old_value=old_snapshot,
        new_value={"is_active": False},
        comment=f"Deleted policy '{doc.title}' from Policy Repository.",
    )
    db.commit()
    return {"id": doc.id, "title": doc.title, "deleted": True}
