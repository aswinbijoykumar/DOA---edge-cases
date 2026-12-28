from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.database.database import engine, Base
from app.api import (
    auth, 
    doa, 
    change_requests, 
    audit, 
    dashboard, 
    taxonomy,
    normal_user,
    governance_team,
    doa_admin,
    system_admin,
    roles_workflows,
    chatbot,
    supplementary_governance,
    emails,
    case_exceptions,
    sysadmin_iam,
    policies,
)
from app.database import supplementary_models  # Ensure supplementary tables are registered
from app.database import exception_engine_models  # Ensure exception workflow tables are registered
from app.database import policy_models  # Ensure policy repository tables are registered
from app.database.migrations import ensure_exception_engine_schema
from app.services.ttl_scheduler import start_ttl_scheduler, stop_ttl_scheduler

# Create database tables & apply idempotent schema migrations + triggers
ensure_exception_engine_schema(engine)


@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.database.database import SessionLocal
    from app.database.models import User, InternalEmail
    from app.seed import seed_database, seed_exception_engine_samples
    from app.seed_supplementary import seed_supplementary_data
    from app.services.email_notification_service import seed_internal_emails

    db = SessionLocal()
    try:
        ensure_exception_engine_schema(engine)
        user_count = db.query(User).count()
        if user_count == 0:
            print("[STARTUP] Database is empty. Seeding initial users and DOA master records...")
            seed_database()
            seed_supplementary_data()
            print("[STARTUP] Seeding completed successfully.")
        seed_exception_engine_samples(db)
        from app.services.policy_service import seed_default_policies
        seed_default_policies(db)
        if db.query(InternalEmail).count() == 0:
            seeded_count = seed_internal_emails(db)
            print(f"[STARTUP] Seeded {seeded_count} synthesized internal email notifications.")
    except Exception as e:
        print(f"[STARTUP] Seeding/migration check error: {e}")
    finally:
        db.close()

    start_ttl_scheduler()
    try:
        yield
    finally:
        await stop_ttl_scheduler()


app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Backend REST API for the Delegation of Authority (DOA) Governance Workflow Tool Prototype",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:[0-9]+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include Core API Routers under /api prefix
app.include_router(auth.router, prefix=settings.API_V1_STR)
app.include_router(doa.router, prefix=settings.API_V1_STR)
app.include_router(change_requests.router, prefix=settings.API_V1_STR)
app.include_router(audit.router, prefix=settings.API_V1_STR)
app.include_router(dashboard.router, prefix=settings.API_V1_STR)
app.include_router(taxonomy.router, prefix=settings.API_V1_STR)

# Include Role-Dedicated RBAC Routers under /api prefix
app.include_router(normal_user.router, prefix=settings.API_V1_STR)
app.include_router(roles_workflows.router, prefix=settings.API_V1_STR)
app.include_router(governance_team.router, prefix=settings.API_V1_STR)
app.include_router(doa_admin.router, prefix=settings.API_V1_STR)
app.include_router(system_admin.router, prefix=settings.API_V1_STR)
app.include_router(chatbot.router, prefix=settings.API_V1_STR)
app.include_router(supplementary_governance.router, prefix=settings.API_V1_STR)
app.include_router(emails.router, prefix=settings.API_V1_STR)
app.include_router(case_exceptions.router, prefix=settings.API_V1_STR)
app.include_router(sysadmin_iam.router, prefix=settings.API_V1_STR)
app.include_router(policies.router, prefix=settings.API_V1_STR)

@app.get("/")
def root():
    return {
        "message": "DOA Workflow Tool Backend API is operational",
        "docs": "/docs",
        "version": "1.0.0"
    }

@app.get("/health")
def health():
    return {"status": "healthy"}