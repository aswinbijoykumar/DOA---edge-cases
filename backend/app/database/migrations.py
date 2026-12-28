import json
from datetime import datetime, timezone
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.database.database import Base, SessionLocal
from app.database.exception_engine_models import GovernanceTierRank, SystemParameter


DEFAULT_GOVERNANCE_TIERS = [
    {
        "tier_code": "PROPOSER_STAFF",
        "tier_name": "Operational Staff / Proposer",
        "rank_order": 10,
        "aliases": ["staff", "analyst", "proposer", "requester", "frontend_user", "process_owner", "dept_owner", "department owner"],
        "is_board_or_committee": False,
        "description": "Operational initiation and department/process proposal level.",
    },
    {
        "tier_code": "C_LEVEL",
        "tier_name": "C-Level Management",
        "rank_order": 20,
        "aliases": ["c_level", "c-level", "gcfo", "cfo", "gcro", "cro", "gcco", "cco", "cio", "coo", "chro", "c_level1", "c_level2", "vp", "svp"],
        "is_board_or_committee": False,
        "description": "Executive C-suite functional leadership.",
    },
    {
        "tier_code": "MGMT_COMMITTEE",
        "tier_name": "Management Committees",
        "rank_order": 30,
        "aliases": ["mgmt_committees", "mgmt committee", "management committee", "b.s.cmancom", "bscmancom", "mancom", "grc", "alco", "credit committee", "cc"],
        "is_board_or_committee": False,
        "description": "Senior management governance committees (ALCO, GRC, ManCom).",
    },
    {
        "tier_code": "CEO",
        "tier_name": "Chief Executive Officer (CEO)",
        "rank_order": 40,
        "aliases": ["ceo", "chief executive officer"],
        "is_board_or_committee": False,
        "description": "Entity Chief Executive Officer.",
    },
    {
        "tier_code": "GCEO",
        "tier_name": "Group Chief Executive Officer (GCEO)",
        "rank_order": 50,
        "aliases": ["gceo", "group ceo", "group chief executive"],
        "is_board_or_committee": False,
        "description": "Group Chief Executive Officer.",
    },
    {
        "tier_code": "EXCOM",
        "tier_name": "Executive Committee (ExCom)",
        "rank_order": 60,
        "aliases": ["excom", "executive committee"],
        "is_board_or_committee": True,
        "description": "Board-delegated Executive Committee.",
    },
    {
        "tier_code": "BOARD_COMMITTEE",
        "tier_name": "Board Committees (AC, BRPC, GNRC, NRC)",
        "rank_order": 70,
        "aliases": ["board_committees", "board committee", "ac", "audit committee", "brpc", "gnrc", "nrc", "remuneration committee", "risk committee"],
        "is_board_or_committee": True,
        "description": "Specialized Board sub-committees (Audit, Risk, Nomination & Remuneration).",
    },
    {
        "tier_code": "CHAIRMAN",
        "tier_name": "Chairman / Subsidiary Board",
        "rank_order": 80,
        "aliases": ["chairman", "subsidiary_board", "subsidiary board", "sub board"],
        "is_board_or_committee": True,
        "description": "Board Chairman or Subsidiary Board oversight.",
    },
    {
        "tier_code": "BOD",
        "tier_name": "Board of Directors (BoD)",
        "rank_order": 90,
        "aliases": ["bod", "board", "board of directors", "board_of_directors"],
        "is_board_or_committee": True,
        "description": "Full Board of Directors.",
    },
    {
        "tier_code": "SHAREHOLDERS",
        "tier_name": "Shareholders / General Assembly",
        "rank_order": 100,
        "aliases": ["shareholders", "shareholder", "agm", "egm", "general assembly"],
        "is_board_or_committee": True,
        "description": "Highest statutory institutional authority.",
    },
]

DEFAULT_SYSTEM_PARAMETERS = [
    ("default_ttl_hours", "48", "Default exception Time-to-Live window in hours (1-72)"),
    ("min_ttl_hours", "1", "Minimum configurable exception TTL in hours"),
    ("max_ttl_hours", "72", "Maximum configurable exception TTL in hours"),
    ("sla_critical_hours", "4", "SLA triage target in hours for CRITICAL exceptions"),
    ("sla_high_hours", "12", "SLA triage target in hours for HIGH exceptions"),
    ("sla_normal_hours", "24", "SLA triage target in hours for NORMAL exceptions"),
    ("ttl_sweep_interval_seconds", "30", "Background TTL expiration check frequency in seconds"),
]


def seed_governance_tiers_and_params(db: Session) -> None:
    """Idempotently seed governance hierarchy ranks and system TTL/SLA parameters."""
    for t in DEFAULT_GOVERNANCE_TIERS:
        existing = db.query(GovernanceTierRank).filter(GovernanceTierRank.tier_code == t["tier_code"]).first()
        if not existing:
            db.add(
                GovernanceTierRank(
                    tier_code=t["tier_code"],
                    tier_name=t["tier_name"],
                    rank_order=t["rank_order"],
                    aliases=json.dumps(t["aliases"]),
                    is_board_or_committee=t["is_board_or_committee"],
                    description=t["description"],
                )
            )
    for key, val, desc in DEFAULT_SYSTEM_PARAMETERS:
        existing_p = db.query(SystemParameter).filter(SystemParameter.param_key == key).first()
        if not existing_p:
            db.add(
                SystemParameter(
                    param_key=key,
                    param_value=val,
                    description=desc,
                    updated_by="system",
                )
            )
    db.commit()


def _backfill_audit_hashes(conn) -> None:
    """Backfill SHA-256 hash chain for any legacy audit_logs rows missing current_hash."""
    from app.services.audit_service import (
        GENESIS_HASH,
        build_canonical_payload,
        compute_audit_entry_hash,
        format_ts_iso,
    )

    rows = conn.execute(
        text(
            "SELECT id, user_id, user_email, role, action, entity, record_id, "
            "timestamp, event_ts_iso, old_value, new_value, comment, prev_hash, current_hash "
            "FROM audit_logs ORDER BY id ASC"
        )
    ).fetchall()

    if not rows:
        return

    needs_backfill = any(not r[13] for r in rows)
    if not needs_backfill:
        return

    # Temporarily drop update trigger if it existed prior to column migration
    conn.execute(text("DROP TRIGGER IF EXISTS trg_audit_logs_block_update"))

    prev_hash = GENESIS_HASH
    for r in rows:
        row_id, user_id, user_email, role, action, entity, record_id, ts_val, ev_iso, old_val, new_val, comment, cur_prev, cur_hash = r
        if cur_hash and cur_prev == prev_hash:
            prev_hash = cur_hash
            continue

        if not ev_iso:
            if isinstance(ts_val, str):
                try:
                    parsed = datetime.fromisoformat(ts_val.replace("Z", "+00:00"))
                    ev_iso = format_ts_iso(parsed)
                except Exception:
                    ev_iso = format_ts_iso(datetime.now(timezone.utc))
            else:
                ev_iso = format_ts_iso(ts_val)

        canonical = build_canonical_payload(
            entity=entity,
            record_id=str(record_id),
            user_email=user_email,
            old_value=old_val,
            new_value=new_val,
            comment=comment,
        )
        computed = compute_audit_entry_hash(
            prev_hash=prev_hash,
            entity_id=str(record_id),
            actor_id=user_id,
            actor_role=role,
            action=action,
            canonical_payload=canonical,
            timestamp_iso=ev_iso,
        )
        conn.execute(
            text(
                "UPDATE audit_logs "
                "SET prev_hash = :ph, current_hash = :ch, canonical_payload = :cp, event_ts_iso = :ts "
                "WHERE id = :id"
            ),
            {"ph": prev_hash, "ch": computed, "cp": canonical, "ts": ev_iso, "id": row_id},
        )
        prev_hash = computed


def ensure_exception_engine_schema(engine: Engine) -> None:
    """
    Idempotently create new tables, add missing columns on existing SQLite DBs,
    backfill cryptographic ledger hashes, install DB-level immutability/SoD triggers,
    and seed governance tier ranks and system parameters.
    """
    import app.database.models  # noqa: F401
    import app.database.supplementary_models  # noqa: F401
    import app.database.exception_engine_models  # noqa: F401
    import app.database.policy_models  # noqa: F401

    Base.metadata.create_all(bind=engine)

    is_sqlite = engine.dialect.name == "sqlite"
    if is_sqlite:
        with engine.begin() as conn:
            # 1. audit_logs new columns
            audit_cols = [row[1] for row in conn.execute(text("PRAGMA table_info(audit_logs)")).fetchall()]
            if audit_cols:
                if "event_ts_iso" not in audit_cols:
                    conn.execute(text("ALTER TABLE audit_logs ADD COLUMN event_ts_iso VARCHAR(64)"))
                if "prev_hash" not in audit_cols:
                    conn.execute(text("ALTER TABLE audit_logs ADD COLUMN prev_hash VARCHAR(64)"))
                if "current_hash" not in audit_cols:
                    conn.execute(text("ALTER TABLE audit_logs ADD COLUMN current_hash VARCHAR(64)"))
                if "canonical_payload" not in audit_cols:
                    conn.execute(text("ALTER TABLE audit_logs ADD COLUMN canonical_payload TEXT"))

                _backfill_audit_hashes(conn)

                conn.execute(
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
                conn.execute(
                    text(
                        """
                        CREATE TRIGGER IF NOT EXISTS trg_audit_logs_block_delete
                        BEFORE DELETE ON audit_logs
                        BEGIN
                            SELECT RAISE(ABORT, 'IMMUTABLE_AUDIT_LEDGER: DELETE forbidden on audit_logs');
                        END;
                        """
                    )
                )

            # 2. hr_employees OOO columns
            hr_cols = [row[1] for row in conn.execute(text("PRAGMA table_info(hr_employees)")).fetchall()]
            if hr_cols:
                if "is_ooo" not in hr_cols:
                    conn.execute(text("ALTER TABLE hr_employees ADD COLUMN is_ooo BOOLEAN DEFAULT 0"))
                if "ooo_reason" not in hr_cols:
                    conn.execute(text("ALTER TABLE hr_employees ADD COLUMN ooo_reason VARCHAR(255)"))

            # 3. case_exceptions maker != checker triggers
            ce_cols = [row[1] for row in conn.execute(text("PRAGMA table_info(case_exceptions)")).fetchall()]
            if ce_cols:
                conn.execute(
                    text(
                        """
                        CREATE TRIGGER IF NOT EXISTS trg_case_exceptions_maker_ne_checker_insert
                        BEFORE INSERT ON case_exceptions
                        FOR EACH ROW
                        WHEN NEW.maker_id IS NOT NULL AND NEW.checker_id IS NOT NULL AND NEW.maker_id = NEW.checker_id
                        BEGIN
                            SELECT RAISE(ABORT, 'SOD_VIOLATION: maker_id cannot equal checker_id');
                        END;
                        """
                    )
                )
                conn.execute(
                    text(
                        """
                        CREATE TRIGGER IF NOT EXISTS trg_case_exceptions_maker_ne_checker_update
                        BEFORE UPDATE ON case_exceptions
                        FOR EACH ROW
                        WHEN NEW.maker_id IS NOT NULL AND NEW.checker_id IS NOT NULL AND NEW.maker_id = NEW.checker_id
                        BEGIN
                            SELECT RAISE(ABORT, 'SOD_VIOLATION: maker_id cannot equal checker_id');
                        END;
                        """
                    )
                )

    db = Session(bind=engine)
    try:
        seed_governance_tiers_and_params(db)
        from app.services.policy_service import seed_default_policies
        seed_default_policies(db)
    finally:
        db.close()
