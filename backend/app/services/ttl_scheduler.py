import asyncio
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from app.database.database import SessionLocal
from app.database.exception_engine_models import CaseException, SystemParameter
from app.services.case_exception_service import ACTIVE_EXCEPTION_STATUSES, expire_stale_exceptions


_scheduler_state: Dict[str, Any] = {
    "running": False,
    "started_at": None,
    "last_sweep_at": None,
    "total_sweeps": 0,
    "total_expired": 0,
    "last_error": None,
}
_scheduler_task: Optional[asyncio.Task] = None


def _read_sweep_interval() -> int:
    db = SessionLocal()
    try:
        param = db.query(SystemParameter).filter(SystemParameter.param_key == "ttl_sweep_interval_seconds").first()
        val = int(param.param_value) if param else 30
        return max(5, min(val, 3600))
    except Exception:
        return 30
    finally:
        db.close()


def run_ttl_sweep_once() -> int:
    """Execute one synchronous TTL expiration sweep across all active case exceptions."""
    db = SessionLocal()
    try:
        expired = expire_stale_exceptions(db)
        _scheduler_state["last_sweep_at"] = datetime.now(timezone.utc).isoformat()
        _scheduler_state["total_sweeps"] += 1
        _scheduler_state["total_expired"] += len(expired)
        _scheduler_state["last_error"] = None
        return len(expired)
    except Exception as exc:
        _scheduler_state["last_error"] = str(exc)
        return 0
    finally:
        db.close()


async def _ttl_worker_loop() -> None:
    _scheduler_state["running"] = True
    _scheduler_state["started_at"] = datetime.now(timezone.utc).isoformat()
    try:
        while True:
            run_ttl_sweep_once()
            interval = _read_sweep_interval()
            await asyncio.sleep(interval)
    except asyncio.CancelledError:
        _scheduler_state["running"] = False
        raise


def start_ttl_scheduler() -> None:
    global _scheduler_task
    if _scheduler_task is not None and not _scheduler_task.done():
        return
    try:
        loop = asyncio.get_running_loop()
        _scheduler_task = loop.create_task(_ttl_worker_loop())
    except RuntimeError:
        # Outside an active event loop (e.g. unit test helper invocation)
        pass


async def stop_ttl_scheduler() -> None:
    global _scheduler_task
    if _scheduler_task is not None and not _scheduler_task.done():
        _scheduler_task.cancel()
        try:
            await _scheduler_task
        except asyncio.CancelledError:
            pass
    _scheduler_state["running"] = False
    _scheduler_task = None


def get_scheduler_health(db) -> Dict[str, Any]:
    active_count = db.query(CaseException).filter(CaseException.status.in_(list(ACTIVE_EXCEPTION_STATUSES))).count()
    expired_count = db.query(CaseException).filter(CaseException.status == "EXPIRED").count()
    consumed_count = db.query(CaseException).filter(CaseException.status == "CONSUMED").count()
    pending_count = db.query(CaseException).filter(CaseException.status.in_(["ADMIN_TRIAGE", "PENDING_CHECKER"])).count()
    interval = _read_sweep_interval()

    return {
        "scheduler_running": _scheduler_state["running"],
        "started_at": _scheduler_state["started_at"],
        "last_sweep_at": _scheduler_state["last_sweep_at"],
        "sweep_interval_seconds": interval,
        "total_sweeps": _scheduler_state["total_sweeps"],
        "total_expired_by_worker": _scheduler_state["total_expired"],
        "last_error": _scheduler_state["last_error"],
        "queue_counts": {
            "pending_triage_or_checker": pending_count,
            "active_exceptions": active_count,
            "consumed_exceptions": consumed_count,
            "expired_exceptions": expired_count,
        },
    }
