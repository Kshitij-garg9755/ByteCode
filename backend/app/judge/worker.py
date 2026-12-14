"""Polling worker that evaluates queued submissions with the local evaluator."""
from datetime import date, datetime
import logging
import time
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from ..database import SessionLocal
from ..models import CodingSubmission, CodingTestCase, ProblemProgress, StudentStreak, ActivityEvent
from .sandbox import run_case

logger = logging.getLogger("campusprep.judge")

def process_one(db: Session) -> bool:
    row = db.scalar(select(CodingSubmission).where(CodingSubmission.status == "queued").order_by(CodingSubmission.created_at, CodingSubmission.id).with_for_update(skip_locked=True).limit(1))
    if row is None: return False
    claim = db.execute(update(CodingSubmission).where(CodingSubmission.id == row.id, CodingSubmission.status == "queued").values(status="running"))
    if claim.rowcount != 1:
        db.rollback(); return False
    db.commit()
    submission_id = row.id
    try:
        cases = list(db.scalars(select(CodingTestCase).where(CodingTestCase.question_id == row.question_id).order_by(CodingTestCase.id)).all())
        if not cases:
            row.status = "RE"; row.result_detail = "No test cases configured for this problem."; row.score = 0
            row.results_json = "[]"
        else:
            outcomes = [run_case(row.language, row.source_code, case.input_data, case.expected_output, case.time_limit_ms) for case in cases]
            row.results_json = __import__("json").dumps([
                {
                    "case_number": index + 1,
                    "visibility": "hidden" if case.is_hidden else "sample",
                    "status": result.status,
                    "runtime_ms": result.runtime_ms,
                    "memory_kb": result.memory_kb,
                    "message": (f"{result.status} on hidden test case" if case.is_hidden and result.status != "AC" else ("Passed" if result.status == "AC" else result.output)) if not case.is_hidden else ("Passed" if result.status == "AC" else f"{result.status} on hidden test case"),
                }
                for index, (case, result) in enumerate(zip(cases, outcomes))
            ])
            passed = sum(result.status == "AC" for result in outcomes)
            failed = next((result for result in outcomes if result.status != "AC"), None)
            row.status = failed.status if failed else "AC"
            row.score = round(100 * passed / len(cases), 2)
            row.runtime_ms = max((result.runtime_ms for result in outcomes), default=0)
            row.memory_kb = max((result.memory_kb or 0 for result in outcomes), default=0) or None
            row.result_detail = "Accepted" if failed is None else failed.output
            if failed and cases[outcomes.index(failed)].is_hidden:
                row.result_detail = f"{failed.status} on a hidden test case"
            if row.status == "AC":
                progress = db.scalar(select(ProblemProgress).where(ProblemProgress.user_id == row.user_id, ProblemProgress.question_id == row.question_id))
                if progress is None:
                    progress = ProblemProgress(user_id=row.user_id, question_id=row.question_id); db.add(progress)
                progress.status = "solved"; progress.solved_at = datetime.utcnow()
                streak = db.scalar(select(StudentStreak).where(StudentStreak.college_id == row.college_id, StudentStreak.user_id == row.user_id, StudentStreak.activity_date == date.today()))
                if streak is None: db.add(StudentStreak(college_id=row.college_id,user_id=row.user_id,activity_date=date.today(),activity_count=1))
                else: streak.activity_count += 1
                db.add(ActivityEvent(college_id=row.college_id,user_id=row.user_id,event_type="submission_accepted",entity_id=row.question_id))
        row.updated_at = datetime.utcnow(); db.commit()
    except Exception as exc:
        db.rollback()
        failed = db.get(CodingSubmission, submission_id)
        if failed:
            failed.status = "RE"; failed.result_detail = str(exc)[:1000]; db.commit()
        logger.exception("Submission %s judge execution failed", submission_id)
    return True

def run_worker(poll_seconds: float = 2.0) -> None:
    logger.info("Judge worker started (local restricted Python evaluator)")
    while True:
        try:
            with SessionLocal() as db:
                if process_one(db): continue
        except Exception:
            logger.exception("Judge worker poll failed")
        time.sleep(poll_seconds)
