"""Validate the CCAT-prep content tree (taxonomy, notes, questions, mocks). Stdlib + pyyaml only."""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import yaml

ID_RE = re.compile(r"^([ABC])-([a-z0-9_]+)-(\d{3,4})$")
DIFFICULTIES = {"easy", "medium", "hard"}
NOTES_KEYS = ["id", "title", "section", "group", "summary", "est_minutes", "concepts", "formulas",
              "shortcuts", "worked_examples", "traps", "high_yield", "quiz_ids"]
MIN_TOTAL = 1200
HAND_RANGE = (1, 499)
GEN_RANGE = (500, 999)
NEAR_DUP_JACCARD = 0.9
POSITION_WARN = 0.40
ALL_ABOVE_WARN = 0.05
HIGH_YIELD_MIN = 0.15
MIN_FOR_DISTRIBUTION = 10


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def err(self, msg: str) -> None:
        self.errors.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)


def norm_text(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", str(text).lower()))


def load_yaml(path: Path, rep: Report):
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        rep.err(f"{path.name}: unreadable YAML ({exc})")
        return None


def load_json(path: Path, rep: Report):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        rep.err(f"{path.name}: unreadable JSON ({exc})")
        return None


def load_taxonomy(root: Path, rep: Report) -> dict[str, dict]:
    data = load_yaml(root / "taxonomy.yaml", rep) if (root / "taxonomy.yaml").exists() else None
    if data is None:
        if not (root / "taxonomy.yaml").exists():
            rep.err("taxonomy.yaml: missing")
        return {}
    topics: dict[str, dict] = {}
    sections = {s.get("id") for s in data.get("sections", [])}
    required = ["id", "title", "section", "group", "owner_task", "target_questions", "min_questions",
                "est_minutes", "mock_bucket"]
    for topic in data.get("topics", []):
        tid = topic.get("id")
        miss = [k for k in required if k not in topic]
        if miss:
            rep.err(f"taxonomy: topic {tid} missing keys {miss}")
            continue
        if tid in topics:
            rep.err(f"taxonomy: duplicate topic id {tid}")
            continue
        if topic["section"] not in sections:
            rep.err(f"taxonomy: topic {tid} has unknown section {topic['section']}")
        if topic["min_questions"] > topic["target_questions"]:
            rep.err(f"taxonomy: topic {tid} min_questions exceeds target_questions")
        topics[tid] = topic
    return topics


def check_question(q, where: str, topics: dict[str, dict], file_topic: str, is_gen: bool, rep: Report) -> bool:
    if not isinstance(q, dict):
        rep.err(f"{where}: question is not an object")
        return False
    qid = q.get("id", "?")
    tag = f"{where} {qid}"
    ok = True
    m = ID_RE.match(str(qid))
    if not m:
        rep.err(f"{tag}: id does not match <S>-<topic>-<NNN>")
        ok = False
    else:
        section, id_topic, num = m.group(1), m.group(2), int(m.group(3))
        lo, hi = GEN_RANGE if is_gen else HAND_RANGE
        if not lo <= num <= hi:
            rep.err(f"{tag}: number {num} outside {lo}-{hi} for {'generated' if is_gen else 'handwritten'} file")
            ok = False
        if id_topic != file_topic:
            rep.err(f"{tag}: id topic '{id_topic}' does not match file topic '{file_topic}'")
            ok = False
        if file_topic in topics and topics[file_topic]["section"] != section:
            rep.err(f"{tag}: id section prefix {section} != topic section {topics[file_topic]['section']}")
            ok = False
    if q.get("topic") != file_topic:
        rep.err(f"{tag}: topic field '{q.get('topic')}' != file topic '{file_topic}'")
        ok = False
    if file_topic in topics and q.get("section") != topics[file_topic]["section"]:
        rep.err(f"{tag}: section field '{q.get('section')}' != topic section")
        ok = False
    if not isinstance(q.get("question"), str) or not q["question"].strip():
        rep.err(f"{tag}: empty question text")
        ok = False
    opts = q.get("options")
    if not isinstance(opts, list) or len(opts) != 4 or not all(isinstance(o, str) and o.strip() for o in opts):
        rep.err(f"{tag}: options must be exactly 4 non-empty strings")
        ok = False
    elif len({o.strip() for o in opts}) != 4:
        rep.err(f"{tag}: options must be distinct")
        ok = False
    ans = q.get("answer")
    if isinstance(ans, bool) or not isinstance(ans, int) or not 0 <= ans <= 3:
        rep.err(f"{tag}: answer must be int 0-3")
        ok = False
    if not isinstance(q.get("explanation"), str) or not q["explanation"].strip():
        rep.err(f"{tag}: empty explanation")
        ok = False
    if q.get("difficulty") not in DIFFICULTIES:
        rep.err(f"{tag}: difficulty must be one of {sorted(DIFFICULTIES)}")
        ok = False
    if not isinstance(q.get("high_yield"), bool):
        rep.err(f"{tag}: high_yield must be boolean")
        ok = False
    tags = q.get("tags")
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        rep.err(f"{tag}: tags must be a list of strings")
        ok = False
    if "source_pattern" in q and not isinstance(q["source_pattern"], str):
        rep.err(f"{tag}: source_pattern must be a string")
        ok = False
    if "set_id" in q and not (isinstance(q["set_id"], str) and re.fullmatch(r"[a-z0-9_]{2,24}", q["set_id"])):
        rep.err(f"{tag}: set_id must be a short lowercase id")
        ok = False
    return ok


def load_questions(root: Path, topics: dict[str, dict], scope: set[str] | None, rep: Report):
    by_topic: dict[str, list[dict]] = defaultdict(list)
    qdir = root / "questions"
    for path in sorted(qdir.glob("*.json")) if qdir.exists() else []:
        is_gen = path.name.endswith(".gen.json")
        topic = path.name[: -len(".gen.json")] if is_gen else path.stem
        in_scope = scope is None or topic in scope
        if topic not in topics:
            if in_scope:
                rep.err(f"{path.name}: unknown topic id '{topic}'")
            continue
        data = load_json(path, rep) if in_scope else _quiet_json(path)
        if data is None:
            continue
        if not isinstance(data, list):
            if in_scope:
                rep.err(f"{path.name}: top level must be an array")
            continue
        for q in data:
            if in_scope:
                check_question(q, path.name, topics, topic, is_gen, rep)
            if isinstance(q, dict):
                by_topic[topic].append(q)
    return by_topic


def _quiet_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def check_duplicates(by_topic: dict[str, list[dict]], scope: set[str] | None, rep: Report) -> None:
    seen_ids: dict[str, str] = {}
    seen_text: dict[str, str] = {}
    for topic, qs in by_topic.items():
        in_scope = scope is None or topic in scope
        items: list[tuple[str, str, set[str], str | None]] = []
        set_sizes = Counter(q.get("set_id") for q in qs if isinstance(q.get("set_id"), str))
        for sid, n in set_sizes.items():
            if in_scope and not 2 <= n <= 5:
                rep.err(f"{topic}: set '{sid}' has {n} questions (sets need 2-5)")
        for q in qs:
            qid = str(q.get("id"))
            if qid in seen_ids:
                if in_scope:
                    rep.err(f"{qid}: duplicate id (also in {seen_ids[qid]})")
            else:
                seen_ids[qid] = topic
            text = norm_text(q.get("question", ""))
            if not text:
                continue
            if text in seen_text and seen_text[text] != qid:
                if in_scope:
                    rep.err(f"{qid}: question text identical to {seen_text[text]}")
            else:
                seen_text[text] = qid
            toks = set(text.split())
            if in_scope:
                for other_id, other_text, other, other_set in items:
                    if other_text == text:
                        continue
                    if q.get("set_id") and q.get("set_id") == other_set:
                        continue  # set members share one passage or setup on purpose
                    union = len(toks | other)
                    if union and len(toks & other) / union >= NEAR_DUP_JACCARD:
                        rep.err(f"{qid}: near-duplicate of {other_id} (token Jaccard >= {NEAR_DUP_JACCARD})")
            items.append((qid, text, toks, q.get("set_id")))


def check_notes(root: Path, topics: dict[str, dict], by_topic, scope: set[str] | None, strict: bool, rep: Report) -> None:
    named = scope is not None
    ndir = root / "topics"
    files = {p.stem: p for p in ndir.glob("*.yaml")} if ndir.exists() else {}
    for stem, path in files.items():
        if stem not in topics and (scope is None or stem in scope):
            rep.err(f"topics/{path.name}: unknown topic id '{stem}'")
    for tid, topic in topics.items():
        if scope is not None and tid not in scope:
            continue
        path = files.get(tid)
        if path is None:
            if named or strict:
                rep.err(f"topics/{tid}.yaml: missing")
            continue
        data = load_yaml(path, rep)
        if not isinstance(data, dict):
            rep.err(f"topics/{tid}.yaml: must be a mapping")
            continue
        miss = [k for k in NOTES_KEYS if k not in data]
        if miss:
            rep.err(f"topics/{tid}.yaml: missing keys {miss}")
            continue
        _check_notes_body(tid, topic, data, by_topic.get(tid, []), rep)


def _check_notes_body(tid: str, topic: dict, data: dict, qs: list[dict], rep: Report) -> None:
    p = f"topics/{tid}.yaml"
    if data["id"] != tid:
        rep.err(f"{p}: id '{data['id']}' != filename")
    if data["section"] != topic["section"]:
        rep.err(f"{p}: section mismatch with taxonomy")
    for key in ("title", "group", "summary"):
        if not isinstance(data[key], str) or not data[key].strip():
            rep.err(f"{p}: {key} must be non-empty string")
    if not isinstance(data["est_minutes"], int) or data["est_minutes"] <= 0:
        rep.err(f"{p}: est_minutes must be positive int")
    if not isinstance(data["concepts"], list) or not data["concepts"]:
        rep.err(f"{p}: concepts must be a non-empty list")
    else:
        for c in data["concepts"]:
            if not (isinstance(c, dict) and c.get("heading") and c.get("body_md")):
                rep.err(f"{p}: each concept needs heading and body_md")
                break
    if not isinstance(data["formulas"], list) or any(
            not (isinstance(f, dict) and {"name", "formula", "note"} <= set(f)) for f in data["formulas"]):
        rep.err(f"{p}: formulas must be a list of {{name, formula, note}}")
    for key in ("shortcuts", "traps", "high_yield"):
        if not isinstance(data[key], list) or not all(isinstance(s, str) for s in data[key]):
            rep.err(f"{p}: {key} must be a list of strings")
    if not isinstance(data["worked_examples"], list) or not data["worked_examples"] or any(
            not (isinstance(w, dict) and w.get("problem") and w.get("solution_md")) for w in data["worked_examples"]):
        rep.err(f"{p}: worked_examples must be a non-empty list of {{problem, solution_md}}")
    quiz = data["quiz_ids"]
    if topic["target_questions"] == 0 and not quiz:
        return
    if not isinstance(quiz, list) or not 8 <= len(quiz) <= 15:
        rep.err(f"{p}: quiz_ids must have 8-15 entries")
        return
    if len(set(quiz)) != len(quiz):
        rep.err(f"{p}: quiz_ids contains duplicates")
    existing = {q.get("id") for q in qs}
    for qid in quiz:
        if qid not in existing:
            rep.err(f"{p}: quiz id {qid} does not exist in topic {tid}")


def check_topic_stats(topics, by_topic, scope, strict, rep: Report) -> None:
    for tid, topic in topics.items():
        if scope is not None and tid not in scope:
            continue
        qs = by_topic.get(tid, [])
        if not qs:
            if topic["target_questions"] > 0 and (scope is not None or strict):
                rep.err(f"questions/{tid}.json: no questions found")
            continue
        if strict and len(qs) < topic["min_questions"]:
            rep.err(f"{tid}: {len(qs)} questions < min_questions {topic['min_questions']}")
        hy = sum(1 for q in qs if q.get("high_yield") is True)
        if hy / len(qs) < HIGH_YIELD_MIN:
            rep.err(f"{tid}: high_yield share {hy}/{len(qs)} below {int(HIGH_YIELD_MIN * 100)}%")
        if len(qs) >= MIN_FOR_DISTRIBUTION:
            pos = Counter(q.get("answer") for q in qs if isinstance(q.get("answer"), int))
            for idx, n in sorted(pos.items()):
                if n / len(qs) > POSITION_WARN:
                    rep.warn(f"{tid}: answer position {idx} used {n}/{len(qs)} (>{int(POSITION_WARN * 100)}%)")
            aoa = sum(1 for q in qs if any("all of the above" in str(o).lower() for o in q.get("options", [])))
            if aoa / len(qs) > ALL_ABOVE_WARN:
                rep.warn(f"{tid}: 'all of the above' in {aoa}/{len(qs)} questions (>{int(ALL_ABOVE_WARN * 100)}%)")


def check_mocks(root: Path, all_questions: dict[str, dict], per_section: int, rep: Report) -> None:
    mdir = root / "mocks"
    files = sorted(p for p in mdir.glob("mock_*.json")) if mdir.exists() else []
    if not files:
        return
    for path in files:
        data = load_json(path, rep)
        if not isinstance(data, dict):
            continue
        secs = data.get("sections")
        if not isinstance(secs, dict) or set(secs) != {"A", "B"}:
            rep.err(f"{path.name}: sections must be an object with keys A and B")
            continue
        for sec in ("A", "B"):
            ids = secs[sec]
            if not isinstance(ids, list) or len(ids) != per_section:
                rep.err(f"{path.name}: section {sec} must list {per_section} question ids")
                continue
            if len(set(ids)) != len(ids):
                rep.err(f"{path.name}: section {sec} has repeated ids")
            for qid in ids:
                q = all_questions.get(qid)
                if q is None:
                    rep.err(f"{path.name}: unknown question id {qid}")
                elif q.get("section") != sec:
                    rep.err(f"{path.name}: {qid} belongs to section {q.get('section')}, placed in {sec}")


def print_summary(topics, by_topic) -> None:
    per_section: Counter = Counter()
    print(f"{'topic':<18}{'sec':<5}{'have':>6}{'min':>6}{'target':>8}{'hy%':>6}")
    for tid, topic in topics.items():
        qs = by_topic.get(tid, [])
        hy = (100 * sum(1 for q in qs if q.get("high_yield") is True) // len(qs)) if qs else 0
        per_section[topic["section"]] += len(qs)
        print(f"{tid:<18}{topic['section']:<5}{len(qs):>6}{topic['min_questions']:>6}{topic['target_questions']:>8}{hy:>6}")
    print("section totals: " + ", ".join(f"{s}={n}" for s, n in sorted(per_section.items())))
    print(f"total questions: {sum(per_section.values())}")


def main() -> int:
    default_root = Path(__file__).resolve().parent.parent / "content"
    ap = argparse.ArgumentParser(description="Validate CCAT-prep content (taxonomy, notes, questions, mocks).")
    ap.add_argument("--content-dir", type=Path, default=default_root, help="content directory (default: ./content)")
    ap.add_argument("--topics", help="comma-separated topic ids to limit checks to")
    ap.add_argument("--strict-counts", action=argparse.BooleanOptionalAction, default=None,
                    help="enforce min_questions per topic and >=1,200 total (default on without --topics)")
    ap.add_argument("--summary", action="store_true", help="print counts per topic and section")
    ap.add_argument("--check-mocks", action="store_true", help="verify content/mocks/*.json structure and ids")
    ap.add_argument("--mock-section-size", type=int, default=50, help="questions per mock section (default 50)")
    args = ap.parse_args()

    rep = Report()
    root: Path = args.content_dir
    scope = {t.strip() for t in args.topics.split(",") if t.strip()} if args.topics else None
    strict = args.strict_counts if args.strict_counts is not None else scope is None

    topics = load_taxonomy(root, rep)
    if scope is not None:
        for t in sorted(scope - set(topics)):
            rep.err(f"--topics: unknown topic id '{t}'")
        scope &= set(topics)
    by_topic = load_questions(root, topics, scope, rep)
    check_duplicates(by_topic, scope, rep)
    check_notes(root, topics, by_topic, scope, strict, rep)
    check_topic_stats(topics, by_topic, scope, strict, rep)

    total = sum(len(v) for v in by_topic.values())
    if strict and scope is None and total < MIN_TOTAL:
        rep.err(f"total questions {total} < {MIN_TOTAL}")
    if args.check_mocks:
        everything = {str(q.get("id")): q for qs in by_topic.values() for q in qs}
        check_mocks(root, everything, args.mock_section_size, rep)
    if args.summary:
        print_summary(topics, by_topic)

    for w in rep.warnings:
        print(f"WARN  {w}")
    for e in rep.errors:
        print(f"ERROR {e}")
    print(f"{len(rep.errors)} error(s), {len(rep.warnings)} warning(s), {total} question(s)")
    return 1 if rep.errors else 0


if __name__ == "__main__":
    sys.exit(main())
