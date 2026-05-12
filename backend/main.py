import os
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

from api.routes.upload import router as upload_router
from api.routes.jobs import router as jobs_router

app = FastAPI(
    title="AUTONOVA API",
    description="An Autonomous AI Agent for End-to-End Software Understanding, Testing, Self-Improvement, and Deployment Readiness Evaluation",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(upload_router)
app.include_router(jobs_router)



@app.on_event("startup")
async def _startup() -> None:
    """Initialise SQLite and restore persisted jobs into the in-memory cache."""
    from database.db import init_db
    from models.job import load_jobs_from_db
    init_db()
    load_jobs_from_db()


@app.get("/")
async def root():
    return {
        "message": "AUTONOVA API is running",
        "version": "1.0.0",
        "phases": 13,
        "pipeline": [
            "Project Upload", "Code Analysis", "Intent Generation",
            "Behavior Extraction", "Intent Comparison", "Test Generation",
            "Test Execution", "Autonomous Improvement", "Security Analysis",
            "Deployment Readiness", "Documentation Generation",
            "Final Report", "Artifact Packaging",
        ],
    }


@app.get("/health")
async def health():
    groq_key_set = bool(os.getenv("GROQ_API_KEY") and os.getenv("GROQ_API_KEY") != "your-key-here")

    # Verify SQLite connection is alive
    db_ok = False
    db_path_str = ""
    db_job_count = 0
    try:
        from database.db import db_path, load_all_jobs
        db_path_str = str(db_path())
        db_job_count = len(load_all_jobs())
        db_ok = True
    except Exception as exc:
        db_path_str = str(exc)

    return {
        "status": "ok",
        "groq_configured": groq_key_set,
        "database": {
            "connected": db_ok,
            "engine": "SQLite",
            "path": db_path_str,
            "job_count": db_job_count,
        },
    }
