from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.database import init_db
from app.core.qdrant import ensure_qdrant_collection
from app.core.redis import ping_redis

from app.api.v1.imports import router as imports_router
from app.api.v1.documents import router as documents_router
#from app.api.v1.agent import router as agent_router
from app.api.v1.chat import router as chat_router
from app.api.v1.jobs import router as jobs_router
from app.api.v1.qa import router as qa_router
from app.api.v1.job_stream import router as job_stream_router
from app.api.v1.meetings import router as meetings_router
from app.api.v1.memory import router as memory_router

# 关键：显式导入模型，确保 SQLAlchemy 注册所有表
from app.models.document import Document  # noqa: F401
from app.models.import_job import ImportJob  # noqa: F401
from app.models.analysis_job import AnalysisJob  # noqa: F401
from app.models.analysis_job_item import AnalysisJobItem  # noqa: F401
from app.models.chat_session import ChatSession  # noqa: F401
from app.models.chat_message import ChatMessage  # noqa: F401
from app.models.meeting_record import MeetingRecord  # noqa: F401
from app.models.meeting_transcript_segment import MeetingTranscriptSegment  # noqa: F401


app = FastAPI(
    title=getattr(settings, "app_name", "3GPP TDoc Intelligence Backend")
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =========================
# Routers
# =========================

app.include_router(imports_router, prefix="/api/v1")
app.include_router(documents_router, prefix="/api/v1")
#app.include_router(agent_router, prefix="/api/v1")
app.include_router(chat_router, prefix="/api/v1")
app.include_router(jobs_router, prefix="/api/v1")
app.include_router(qa_router, prefix="/api/v1")
app.include_router(job_stream_router, prefix="/api/v1")
app.include_router(meetings_router, prefix="/api/v1")
app.include_router(memory_router, prefix="/api/v1")


# =========================
# Startup
# =========================

@app.on_event("startup")
def on_startup():
    init_db()
    ensure_qdrant_collection()

    if ping_redis():
        print("[startup] Redis connected")
    else:
        print("[startup] Redis not available")


# =========================
# Health checks
# =========================

@app.get("/")
def root():
    return {
        "status": "ok",
        "service": "3GPP TDoc Intelligence Backend",
    }


@app.get("/health")
def health():
    return {
        "status": "ok",
    }