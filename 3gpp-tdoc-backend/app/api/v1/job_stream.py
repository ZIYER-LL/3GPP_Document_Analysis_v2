from __future__ import annotations

import json
import time

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.core.database import SessionLocal
from app.models.analysis_job import AnalysisJob

router = APIRouter(prefix="/jobs", tags=["jobs"])


def _safe_json_loads(value, default):
    if not value:
        return default
    try:
        return json.loads(value)
    except Exception:
        return default


def _jsonl_line(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False) + "\n"


@router.get("/{job_id}/stream")
def stream_job(job_id: int):
    def event_stream():
        last_log_index = 0
        last_report_snapshot = ""

        yield _jsonl_line({"type": "meta", "job_id": job_id})

        while True:
            db = SessionLocal()
            try:
                job = db.query(AnalysisJob).filter(AnalysisJob.id == job_id).first()
                if not job:
                    yield _jsonl_line({"type": "error", "error": f"任务不存在: {job_id}"})
                    break

                logs = _safe_json_loads(job.logs_json, [])
                if last_log_index < len(logs):
                    for log in logs[last_log_index:]:
                        message = (log.get("message") or "").strip()
                        if message:
                            yield _jsonl_line(
                                {
                                    "type": "log",
                                    "level": log.get("level", "info"),
                                    "delta": message,
                                }
                            )
                    last_log_index = len(logs)

                current_report = job.final_report_md or ""
                if current_report and current_report != last_report_snapshot:
                    last_report_snapshot = current_report
                    yield _jsonl_line(
                        {
                            "type": "report_snapshot",
                            "content": current_report,
                            "progress": job.progress,
                            "status": job.status,
                        }
                    )

                if job.status in {"done", "failed"}:
                    yield _jsonl_line(
                        {
                            "type": "done",
                            "job_id": job.id,
                            "status": job.status,
                            "progress": job.progress,
                            "content": job.final_report_md or "",
                            "error": job.error_message,
                        }
                    )
                    break
            finally:
                db.close()

            time.sleep(1.0)

    return StreamingResponse(
        event_stream(),
        media_type="application/x-ndjson",
    )