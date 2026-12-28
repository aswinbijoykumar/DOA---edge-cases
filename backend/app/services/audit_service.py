from datetime import datetime, timezone
import hashlib
import json
from typing import Optional, Dict, Any, List
from sqlalchemy.orm import Session
from app.database.models import AuditLog

GENESIS_HASH = "0" * 64


def format_ts_iso(dt: Optional[datetime]) -> str:
    """Normalize any datetime into deterministic UTC ISO-8601 string for hashing."""
    if dt is None:
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _safe_json_load(raw: Optional[str]) -> Any:
    if raw is None:
        return None
    if not isinstance(raw, str):
        return raw
    try:
        return json.loads(raw)
    except Exception:
        return raw


def build_canonical_payload(
    entity: str,
    record_id: str,
    user_email: str,
    old_value: Any,
    new_value: Any,
    comment: Optional[str],
) -> str:
    payload_dict = {
        "entity": str(entity or ""),
        "record_id": str(record_id or ""),
        "actor_email": str(user_email or ""),
        "old_value": _safe_json_load(old_value) if isinstance(old_value, str) else old_value,
        "new_value": _safe_json_load(new_value) if isinstance(new_value, str) else new_value,
        "comment": comment if comment is not None else None,
    }
    return json.dumps(payload_dict, sort_keys=True, separators=(",", ":"), default=str)


def compute_audit_entry_hash(
    prev_hash: str,
    entity_id: str,
    actor_id: Optional[int],
    actor_role: str,
    action: str,
    canonical_payload: str,
    timestamp_iso: str,
) -> str:
    """
    Compute cryptographic SHA-256 hash over:
    prev_hash + entity_id + actor_id + actor_role + action + canonical_payload + timestamp
    """
    raw = "|".join([
        str(prev_hash or GENESIS_HASH),
        str(entity_id or ""),
        str(actor_id if actor_id is not None else ""),
        str(actor_role or ""),
        str(action or ""),
        str(canonical_payload or ""),
        str(timestamp_iso or ""),
    ])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def log_audit(
    db: Session,
    user_email: str,
    role: str,
    action: str,
    entity: str,
    record_id: str,
    old_value: Optional[Dict[str, Any]] = None,
    new_value: Optional[Dict[str, Any]] = None,
    comment: Optional[str] = None,
    user_id: Optional[int] = None,
) -> AuditLog:
    """
    Append-only cryptographic audit log writer.
    Links each record to the immediately preceding AuditLog entry's current_hash.
    """
    now_dt = datetime.now(timezone.utc)
    ts_iso = format_ts_iso(now_dt)

    last_entry = db.query(AuditLog).order_by(AuditLog.id.desc()).first()
    prev_hash = last_entry.current_hash if (last_entry and last_entry.current_hash) else GENESIS_HASH

    old_json = json.dumps(old_value, default=str) if old_value is not None else None
    new_json = json.dumps(new_value, default=str) if new_value is not None else None

    canonical = build_canonical_payload(
        entity=entity,
        record_id=str(record_id),
        user_email=user_email,
        old_value=old_value,
        new_value=new_value,
        comment=comment,
    )
    current_hash = compute_audit_entry_hash(
        prev_hash=prev_hash,
        entity_id=str(record_id),
        actor_id=user_id,
        actor_role=role,
        action=action,
        canonical_payload=canonical,
        timestamp_iso=ts_iso,
    )

    entry = AuditLog(
        user_id=user_id,
        user_email=user_email,
        role=role,
        action=action,
        entity=entity,
        record_id=str(record_id),
        old_value=old_json,
        new_value=new_json,
        comment=comment,
        timestamp=now_dt,
        event_ts_iso=ts_iso,
        prev_hash=prev_hash,
        current_hash=current_hash,
        canonical_payload=canonical,
    )
    db.add(entry)
    db.flush()
    return entry


def verify_audit_ledger(db: Session) -> Dict[str, Any]:
    """
    Recompute the entire SHA-256 audit hash chain from Genesis to HEAD.
    Flags the exact tampered log_id on any mismatch in prev_hash, column payload, or current_hash.
    """
    logs: List[AuditLog] = db.query(AuditLog).order_by(AuditLog.id.asc()).all()
    if not logs:
        return {
            "valid": True,
            "total_records": 0,
            "verified_records": 0,
            "tampered_log_id": None,
            "tamper_reason": None,
            "head_hash": GENESIS_HASH,
            "verified_at": format_ts_iso(datetime.now(timezone.utc)),
        }

    expected_prev = GENESIS_HASH
    verified_count = 0
    for idx, row in enumerate(logs):
        if not row.current_hash or not row.prev_hash:
            return {
                "valid": False,
                "total_records": len(logs),
                "verified_records": verified_count,
                "tampered_log_id": row.id,
                "tamper_reason": f"Log #{row.id} is missing cryptographic hash fields (prev_hash/current_hash).",
                "head_hash": expected_prev,
                "verified_at": format_ts_iso(datetime.now(timezone.utc)),
            }

        if row.prev_hash != expected_prev:
            return {
                "valid": False,
                "total_records": len(logs),
                "verified_records": verified_count,
                "tampered_log_id": row.id,
                "tamper_reason": (
                    f"Broken hash chain at Log #{row.id}: expected prev_hash={expected_prev[:12]}..., "
                    f"found={row.prev_hash[:12]}... (preceding entry modified or deleted)."
                ),
                "head_hash": expected_prev,
                "verified_at": format_ts_iso(datetime.now(timezone.utc)),
            }

        recomputed_canonical = build_canonical_payload(
            entity=row.entity,
            record_id=row.record_id,
            user_email=row.user_email,
            old_value=row.old_value,
            new_value=row.new_value,
            comment=row.comment,
        )
        if row.canonical_payload is not None and row.canonical_payload != recomputed_canonical:
            return {
                "valid": False,
                "total_records": len(logs),
                "verified_records": verified_count,
                "tampered_log_id": row.id,
                "tamper_reason": f"Payload integrity mismatch at Log #{row.id}: persisted columns do not match canonical_payload.",
                "head_hash": expected_prev,
                "verified_at": format_ts_iso(datetime.now(timezone.utc)),
            }

        ts_iso = row.event_ts_iso or format_ts_iso(row.timestamp)
        recomputed_hash = compute_audit_entry_hash(
            prev_hash=row.prev_hash,
            entity_id=str(row.record_id),
            actor_id=row.user_id,
            actor_role=row.role,
            action=row.action,
            canonical_payload=recomputed_canonical,
            timestamp_iso=ts_iso,
        )

        if row.current_hash != recomputed_hash:
            return {
                "valid": False,
                "total_records": len(logs),
                "verified_records": verified_count,
                "tampered_log_id": row.id,
                "tamper_reason": (
                    f"Hash digest mismatch at Log #{row.id}: expected {recomputed_hash[:16]}..., "
                    f"stored {row.current_hash[:16]}..."
                ),
                "head_hash": expected_prev,
                "verified_at": format_ts_iso(datetime.now(timezone.utc)),
            }

        expected_prev = row.current_hash
        verified_count += 1

    return {
        "valid": True,
        "total_records": len(logs),
        "verified_records": verified_count,
        "tampered_log_id": None,
        "tamper_reason": None,
        "head_hash": expected_prev,
        "verified_at": format_ts_iso(datetime.now(timezone.utc)),
    }
