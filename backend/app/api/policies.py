from typing import Optional
from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, require_policy_manager
from app.database.database import get_db
from app.database.models import User
from app.services import policy_service

router = APIRouter(prefix="/policies", tags=["Enterprise Policy Repository"])


@router.get("")
def list_policies(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return all active enterprise policy documents ordered by display sequence."""
    return policy_service.list_active_policies(db)


@router.get("/{policy_id}/file")
def view_or_download_policy_file(
    policy_id: int,
    download: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Stream policy file (.pdf, .docx, .jpg) for authenticated viewing or download."""
    doc = policy_service.get_active_policy_or_404(db, policy_id)
    file_path = policy_service.resolve_policy_file_path(doc)
    disposition = "attachment" if download else "inline"
    return FileResponse(
        path=str(file_path),
        media_type=doc.content_type,
        filename=doc.file_name,
        headers={
            "Content-Disposition": f'{disposition}; filename="{doc.file_name}"',
            "X-Policy-Version": str(doc.version),
            "X-Policy-SHA256": doc.sha256_hash,
        },
    )


@router.get("/{policy_id}/preview")
def preview_policy_text(
    policy_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return extracted readable paragraphs for .docx policy documents."""
    doc = policy_service.get_active_policy_or_404(db, policy_id)
    paragraphs = policy_service.extract_docx_preview_paragraphs(doc)
    return {
        "id": doc.id,
        "title": policy_service.clean_policy_title(doc.title) or doc.title,
        "file_name": doc.file_name,
        "paragraphs": paragraphs,
    }


@router.post("")
async def upload_new_policy(
    title: str = Form(...),
    category: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    admin_user: User = Depends(require_policy_manager),
):
    """Upload a new policy (.pdf, .docx, .jpg/.jpeg). Restricted to Governance/DOA/Sys Admins."""
    return await policy_service.create_policy(
        db=db,
        title=title,
        category=category,
        description=description,
        file=file,
        actor=admin_user,
    )


@router.post("/{policy_id}/update")
async def upload_updated_policy(
    policy_id: int,
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    category: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    admin_user: User = Depends(require_policy_manager),
):
    """Replace an existing policy with an updated .pdf, .docx, or .jpg/.jpeg document."""
    return await policy_service.update_policy_document(
        db=db,
        policy_id=policy_id,
        file=file,
        title=title,
        category=category,
        description=description,
        actor=admin_user,
    )


@router.delete("/{policy_id}")
def delete_policy(
    policy_id: int,
    db: Session = Depends(get_db),
    admin_user: User = Depends(require_policy_manager),
):
    """Soft-delete a policy from the repository. Restricted to Governance/DOA/Sys Admins."""
    return policy_service.delete_policy_document(db=db, policy_id=policy_id, actor=admin_user)
