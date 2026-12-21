"""Cross-attempt analytics built from the cached result_json of finished attempts."""
from __future__ import annotations

import json
from typing import Any

from .. import db

WEAK_ACCURACY_PCT = 60.0
WEAK_MIN_QUESTIONS = 3
WEAK_LIMIT = 8


def get_analytics() -> dict[str, Any]:
    conn = db.get_conn()
    try:
        rows = conn.execute(
            """SELECT a.id, a.mock_id, a.submitted_at, a.result_json, m.title, m.day
               FROM attempts a LEFT JOIN mocks m ON m.id = a.mock_id
               WHERE a.status != 'in_progress' AND a.result_json IS NOT NULL ORDER BY a.id"""
        ).fetchall()
        titles = {r["id"]: r["title"] for r in conn.execute("SELECT id, title FROM topics").fetchall()}
    except Exception:  # noqa: BLE001 - topics table may be empty/missing before seeding
        rows, titles = [], {}
    finally:
        conn.close()

    trend: list[dict[str, Any]] = []
    section_trend: dict[str, list[dict[str, Any]]] = {"A": [], "B": []}
    topics: dict[str, dict[str, Any]] = {}
    time_total = questions_total = 0
    time_by_section = {"A": 0, "B": 0}
    for row in rows:
        result = json.loads(row["result_json"])
        total = result["total"]
        trend.append({
            "attempt_id": row["id"], "mock_id": row["mock_id"], "title": row["title"], "day": row["day"], "date": row["submitted_at"],
            "score": total["score"], "max": total["max"], "percent": total["percent"],
        })
        for sec, data in result["scores"].items():
            section_trend.setdefault(sec, []).append({
                "attempt_id": row["id"], "mock_id": row["mock_id"], "date": row["submitted_at"],
                "score": data["score"], "max": data["max"], "accuracy": data["accuracy"],
            })
        for t in result["topic_accuracy"]:
            agg = topics.setdefault(t["topic"], {"topic": t["topic"], "section": t["section"], "correct": 0, "wrong": 0, "unattempted": 0, "time_spent": 0})
            for key in ("correct", "wrong", "unattempted", "time_spent"):
                agg[key] += t[key]
        time_total += result["time"]["total_seconds"]
        questions_total += result["repeat_info"]["total"]
        for sec, seconds in result["time"]["by_section"].items():
            time_by_section[sec] = time_by_section.get(sec, 0) + seconds

    topic_accuracy = []
    for agg in topics.values():
        total = agg["correct"] + agg["wrong"] + agg["unattempted"]
        attempted = agg["correct"] + agg["wrong"]
        topic_accuracy.append({
            **agg, "title": titles.get(agg["topic"], agg["topic"]), "total": total, "attempted": attempted,
            "accuracy": round(agg["correct"] / attempted * 100, 1) if attempted else 0.0,
            "score_pct": round(agg["correct"] / total * 100, 1) if total else 0.0,
            "avg_time": round(agg["time_spent"] / total, 1) if total else 0.0,
        })
    topic_accuracy.sort(key=lambda t: (t["section"], t["topic"]))
    weak = sorted(
        (t for t in topic_accuracy if t["total"] >= WEAK_MIN_QUESTIONS and t["score_pct"] < WEAK_ACCURACY_PCT),
        key=lambda t: t["score_pct"],
    )[:WEAK_LIMIT]

    per_section_q = max(questions_total // 2, 1)
    return {
        "attempts_count": len(rows),
        "empty": not rows,
        "message": None if rows else "Finish a mock to see your score trend and weak topics here.",
        "trend": trend,
        "section_trend": section_trend,
        "topic_accuracy": topic_accuracy,
        "time_per_question": {
            "overall": round(time_total / questions_total, 1) if questions_total else 0.0,
            "A": round(time_by_section.get("A", 0) / per_section_q, 1) if questions_total else 0.0,
            "B": round(time_by_section.get("B", 0) / per_section_q, 1) if questions_total else 0.0,
        },
        "weak_topics": weak,
        "best_score": max((t["score"] for t in trend), default=None),
        "avg_score": round(sum(t["score"] for t in trend) / len(trend), 1) if trend else None,
    }
