from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, Integer, String, Text
from app.database.database import Base


def utcnow():
    return datetime.now(timezone.utc)


class PolicyDocument(Base):
    """
    Enterprise Policy Repository document metadata & active version pointer.
    Supports .pdf, .docx, and .jpg/.jpeg uploads managed by Governance Admin,
    DOA Admin, and Sys Admin, with read-only viewing for Normal Users.
    """
    __tablename__ = "policy_documents"

    id = Column(Integer, primary_key=True, index=True)
    display_order = Column(Integer, nullable=False, default=100, index=True)
    title = Column(String(200), nullable=False, index=True)
    category = Column(String(120), nullable=False, default="Enterprise Policy")
    description = Column(Text, nullable=True)

    file_name = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)  # Safe basename inside policy storage directory
    content_type = Column(String(120), nullable=False)
    file_size_bytes = Column(Integer, nullable=False)
    sha256_hash = Column(String(64), nullable=False)

    version = Column(Integer, nullable=False, default=1)
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    uploaded_by = Column(String(255), nullable=False, default="governance@doa.local")

    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
