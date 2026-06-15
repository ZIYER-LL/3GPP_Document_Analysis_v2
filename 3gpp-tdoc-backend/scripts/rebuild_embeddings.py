from __future__ import annotations

from app.core.database import SessionLocal
from app.models.analysis_job import AnalysisJob
from app.models.document import Document
from app.models.meeting_record import MeetingRecord
from app.services.ingestion.embedding_service import (
    index_analysis_job_report,
    index_document,
    index_meeting,
    index_meeting_summary,
)


def main():
    db = SessionLocal()
    try:
        print("=== Rebuild document embeddings ===")
        documents = db.query(Document).all()
        for doc in documents:
            try:
                count = index_document(doc.id)
                print(f"[document] id={doc.id}, indexed={count}")
            except Exception as exc:
                print(f"[document] id={doc.id}, failed={exc}")

        print("=== Rebuild meeting transcript embeddings ===")
        meetings = db.query(MeetingRecord).all()
        for meeting in meetings:
            try:
                transcript_count = index_meeting(meeting.id)
                print(f"[meeting transcript] id={meeting.id}, indexed={transcript_count}")
            except Exception as exc:
                print(f"[meeting transcript] id={meeting.id}, failed={exc}")

            try:
                summary_count = index_meeting_summary(meeting.id)
                print(f"[meeting summary] id={meeting.id}, indexed={summary_count}")
            except Exception as exc:
                print(f"[meeting summary] id={meeting.id}, failed={exc}")

        print("=== Rebuild analysis job report embeddings ===")
        jobs = db.query(AnalysisJob).all()
        for job in jobs:
            try:
                count = index_analysis_job_report(job.id)
                print(f"[analysis job report] id={job.id}, indexed={count}")
            except Exception as exc:
                print(f"[analysis job report] id={job.id}, failed={exc}")

    finally:
        db.close()


if __name__ == "__main__":
    main()