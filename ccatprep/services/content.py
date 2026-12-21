"""Content-file loaders (taxonomy, notes, research, plan) cached by mtime, plus answer stripping."""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Callable

import yaml

from .. import config

log = logging.getLogger("ccatprep.content")

_cache: dict[Path, tuple[float, Any]] = {}

PUBLIC_QUESTION_FIELDS = ("id", "section", "topic", "difficulty", "question", "options", "high_yield", "tags")


def _load_cached(path: Path, loader: Callable[[Path], Any], default: Any) -> Any:
    try:
        mtime = path.stat().st_mtime
    except OSError:
        _cache.pop(path, None)
        return default
    hit = _cache.get(path)
    if hit and hit[0] == mtime:
        return hit[1]
    try:
        value = loader(path)
    except (OSError, ValueError, yaml.YAMLError) as exc:
        log.warning("Could not read %s: %s", path, exc)
        return default
    _cache[path] = (mtime, value)
    return value


def read_yaml(path: Path) -> Any:
    return _load_cached(path, lambda p: yaml.safe_load(p.read_text(encoding="utf-8")), None)


def read_json(path: Path) -> Any:
    return _load_cached(path, lambda p: json.loads(p.read_text(encoding="utf-8")), None)


def load_taxonomy() -> dict[str, Any]:
    data = read_yaml(config.CONTENT_DIR / "taxonomy.yaml")
    return data if isinstance(data, dict) else {"sections": [], "topics": []}


def load_notes(topic_id: str) -> dict[str, Any] | None:
    data = read_yaml(config.CONTENT_DIR / "topics" / f"{topic_id}.yaml")
    return data if isinstance(data, dict) else None


def load_research() -> dict[str, Any]:
    base = config.CONTENT_DIR / "research"
    overview = read_yaml(base / "overview.yaml")
    notices = read_json(base / "notices.json")
    return {"overview": overview if overview is not None else {}, "notices": notices if notices is not None else []}


def load_plan_days() -> list[dict[str, Any]]:
    data = read_yaml(config.CONTENT_DIR / "plan.yaml")
    days = data.get("days") if isinstance(data, dict) else data
    if not isinstance(days, list):
        return []
    return [d for d in days if isinstance(d, dict) and isinstance(d.get("day"), int)]


def task_key(task: Any, index: int) -> str:
    if isinstance(task, dict) and task.get("key"):
        return str(task["key"])
    return f"t{index + 1}"


def plan_tasks(day: dict[str, Any]) -> list[dict[str, Any]]:
    tasks = day.get("tasks")
    if not isinstance(tasks, list):
        return []
    out = []
    for index, task in enumerate(tasks):
        item = dict(task) if isinstance(task, dict) else {"label": str(task)}
        item["key"] = task_key(task, index)
        out.append(item)
    return out


def strip_answers(question: dict[str, Any]) -> dict[str, Any]:
    return {k: question[k] for k in PUBLIC_QUESTION_FIELDS if k in question}


def question_from_row(row: Any, *, with_answer: bool = False) -> dict[str, Any]:
    item = {
        "id": row["id"],
        "section": row["section"],
        "topic": row["topic"],
        "difficulty": row["difficulty"],
        "question": row["question"],
        "options": json.loads(row["options_json"]),
        "high_yield": bool(row["high_yield"]),
        "tags": json.loads(row["tags_json"]),
    }
    if with_answer:
        item["answer"] = row["answer"]
        item["explanation"] = row["explanation"]
    return item
