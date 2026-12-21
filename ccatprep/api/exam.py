"""Exam endpoints: mocks, attempts, answers, violations, submission, results, analytics."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from ..services import analytics, exam

router = APIRouter(prefix="/api", tags=["exam"])


class AnswerBody(BaseModel):
    question_id: str
    selected: int | None = Field(default=None, ge=0, le=3)
    marked: bool | None = None
    visited: bool | None = None
    time_spent_delta: int = 0


class ViolationBody(BaseModel):
    kind: str = Field(min_length=1, max_length=60)
    detail: str | None = None


@router.get("/mocks")
def list_mocks() -> list[dict[str, Any]]:
    return exam.list_mocks()


@router.get("/mocks/{mock_id}")
def get_mock(mock_id: str) -> dict[str, Any]:
    return exam.get_mock(mock_id)


@router.post("/mocks/{mock_id}/attempts")
def start_attempt(mock_id: str) -> dict[str, Any]:
    return exam.start_attempt(mock_id)


@router.get("/attempts")
def list_attempts() -> list[dict[str, Any]]:
    return exam.list_attempts()


@router.get("/attempts/{attempt_id}")
def get_attempt(attempt_id: int) -> dict[str, Any]:
    return exam.get_attempt(attempt_id)


@router.put("/attempts/{attempt_id}/answers")
def put_answer(attempt_id: int, body: AnswerBody) -> dict[str, Any]:
    fields = {k: getattr(body, k) for k in ("selected", "marked", "visited") if k in body.model_fields_set}
    return exam.save_answer(attempt_id, body.question_id, fields, body.time_spent_delta)


@router.post("/attempts/{attempt_id}/violations")
def post_violation(attempt_id: int, body: ViolationBody) -> dict[str, Any]:
    return exam.record_violation(attempt_id, body.kind, body.detail)


@router.post("/attempts/{attempt_id}/sections/{section}/submit")
def submit_section(attempt_id: int, section: str) -> dict[str, Any]:
    return exam.submit_section(attempt_id, section.upper())


@router.post("/attempts/{attempt_id}/submit")
def submit_attempt(attempt_id: int) -> dict[str, Any]:
    return exam.submit_attempt(attempt_id)


@router.get("/attempts/{attempt_id}/result")
def get_result(attempt_id: int) -> dict[str, Any]:
    return exam.get_result(attempt_id)


@router.get("/analytics")
def get_analytics() -> dict[str, Any]:
    return analytics.get_analytics()
