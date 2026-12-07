from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.database import get_db
from app.database.models import InternalEmail, User
from app.schemas.schemas import InternalEmailListResponse, InternalEmailRead

router = APIRouter(prefix="/emails", tags=["Internal Emails"])


@router.get("", response_model=InternalEmailListResponse)
def list_my_emails(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Fetch in-app company emails addressed to the currently authenticated user."""
    user_email_lower = current_user.email.strip().lower()
    base_query = db.query(InternalEmail).filter(
        func.lower(InternalEmail.recipient_email) == user_email_lower
    )

    emails = (
        base_query.order_by(InternalEmail.created_at.desc(), InternalEmail.id.desc())
        .limit(50)
        .all()
    )
    total_count = base_query.count()
    unread_count = base_query.filter(InternalEmail.is_read == False).count()  # noqa: E712

    return InternalEmailListResponse(
        emails=emails,
        unread_count=unread_count,
        total_count=total_count,
    )


@router.post("/{email_id}/read", response_model=InternalEmailRead)
def mark_email_read(
    email_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Mark a single in-app email owned by current_user as read."""
    user_email_lower = current_user.email.strip().lower()
    email_obj = (
        db.query(InternalEmail)
        .filter(
            InternalEmail.id == email_id,
            func.lower(InternalEmail.recipient_email) == user_email_lower,
        )
        .first()
    )
    if not email_obj:
        raise HTTPException(status_code=404, detail="Email notification not found")

    if not email_obj.is_read:
        email_obj.is_read = True
        db.commit()
        db.refresh(email_obj)
    return email_obj


@router.post("/read-all")
def mark_all_emails_read(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Mark all unread in-app emails for current_user as read."""
    user_email_lower = current_user.email.strip().lower()
    updated = (
        db.query(InternalEmail)
        .filter(
            func.lower(InternalEmail.recipient_email) == user_email_lower,
            InternalEmail.is_read == False,  # noqa: E712
        )
        .update({InternalEmail.is_read: True}, synchronize_session=False)
    )
    db.commit()
    return {"updated": updated}
