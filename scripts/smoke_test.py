"""End-to-end smoke test: boots the real server on a temp data dir and walks the whole API."""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
LONG_MINUTES = "3"
SHORT_MINUTES = "0.03"
RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append((name, bool(ok), "" if ok else detail))
    return bool(ok)


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def run_script(name: str, *args: str) -> None:
    proc = subprocess.run([sys.executable, str(ROOT / "scripts" / name), *args], capture_output=True, text=True, cwd=ROOT)
    check(f"{name} {' '.join(args)}".strip(), proc.returncode == 0, (proc.stdout + proc.stderr)[-300:])


class Server:
    def __init__(self, data_dir: str, minutes: str) -> None:
        self.port = free_port()
        env = {**os.environ, "CCATPREP_DATA_DIR": data_dir, "CCATPREP_PORT": str(self.port),
               "CCATPREP_SECTION_MINUTES": minutes, "CCATPREP_NO_BROWSER": "1"}
        self.proc = subprocess.Popen([sys.executable, "-m", "ccatprep"], cwd=ROOT, env=env,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.client = httpx.Client(base_url=f"http://127.0.0.1:{self.port}", timeout=30)
        deadline = time.time() + 90
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError("server exited during startup")
            try:
                if self.client.get("/api/health").status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(0.3)
        raise RuntimeError("server did not become healthy in 90s")

    def stop(self) -> None:
        self.client.close()
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()


def answer_keys() -> dict[str, int]:
    keys: dict[str, int] = {}
    for path in (ROOT / "content" / "questions").glob("*.json"):
        for q in json.loads(path.read_text(encoding="utf-8")):
            keys[q["id"]] = q["answer"]
    return keys


def has_forbidden_keys(node: object) -> bool:
    if isinstance(node, dict):
        return any(k in ("answer", "explanation", "correct") or has_forbidden_keys(v) for k, v in node.items())
    if isinstance(node, list):
        return any(has_forbidden_keys(v) for v in node)
    return False


def mock_sections(mock_id: str) -> dict[str, list[str]]:
    return json.loads((ROOT / "content" / "mocks" / f"{mock_id}.json").read_text(encoding="utf-8"))["sections"]


def expected_score(qids: list[str], keys: dict[str, int], picks: dict[str, int]) -> tuple[int, int, int]:
    correct = sum(1 for q, s in picks.items() if q in qids and s == keys[q])
    wrong = sum(1 for q, s in picks.items() if q in qids and s != keys[q])
    return 3 * correct - wrong, correct, wrong


def pick_plan(qids: list[str], keys: dict[str, int], right: int, wrong: int) -> dict[str, int]:
    picks = {q: keys[q] for q in qids[:right]}
    picks.update({q: (keys[q] + 1) % 4 for q in qids[right:right + wrong]})
    return picks


def put_answers(c: httpx.Client, attempt_id: int, picks: dict[str, int]) -> bool:
    return all(c.put(f"/api/attempts/{attempt_id}/answers", json={"question_id": q, "selected": s, "time_spent_delta": 5}).status_code == 200
               for q, s in picks.items())


def core_checks(c: httpx.Client) -> list[dict]:
    check("health", c.get("/api/health").json().get("ok") is True)
    put = c.put("/api/profile", json={"name": "Smoke", "max_violations": 3, "daily_goal_min": 90})
    got = c.get("/api/profile").json()
    check("profile PUT/GET", put.status_code == 200 and got.get("name") == "Smoke" and got.get("daily_goal_min") == 90, str(got))
    syl = c.get("/api/syllabus").json()
    topics = [t for s in syl["sections"] for g in s["groups"] for t in g["topics"]]
    check("syllabus has topics", len(topics) >= 40, f"{len(topics)} topics")
    topic_id = topics[0]["id"]
    topic = c.get(f"/api/topics/{topic_id}").json()
    quiz = topic.get("quiz") or []
    check("topic GET (notes + quiz, no answers)", bool(quiz) and not has_forbidden_keys(quiz), topic_id)
    keys = answer_keys()
    graded = c.post(f"/api/topics/{topic_id}/quiz", json={"answers": {q["id"]: keys[q["id"]] for q in quiz}}).json()
    check("topic quiz scores all correct", graded.get("score") == graded.get("total") == len(quiz), str(graded)[:200])
    check("topic progress", c.post(f"/api/topics/{topic_id}/progress", json={"status": "completed"}).status_code == 200)
    prac = c.get("/api/practice", params={"n": 5}).json()
    pq = prac["questions"]
    chk = c.post("/api/practice/check", json={"answers": {q["id"]: keys[q["id"]] for q in pq}}).json()
    check("practice + check", len(pq) == 5 and chk.get("score") == 5, str(chk)[:200])
    plan = c.get("/api/plan").json()
    check("plan has 20 days", len(plan["days"]) == 20, str(len(plan["days"])))
    day = plan["days"][0]
    task_key = day["tasks"][0]["key"]
    done = c.post(f"/api/plan/{day['day']}/tasks/{task_key}", json={"done": True})
    check("plan task toggle", done.status_code == 200 and done.json().get("done") is True)
    dash = c.get("/api/dashboard")
    check("dashboard", dash.status_code == 200 and "streak" in dash.json(), dash.text[:200])
    mocks = c.get("/api/mocks").json()
    check("mocks list is 20", len(mocks) == 20, str(len(mocks)))
    return mocks


def exam_checks(c: httpx.Client, mocks: list[dict], keys: dict[str, int]) -> None:
    mock_ids = [m["id"] for m in mocks]
    detail = c.get(f"/api/mocks/{mock_ids[0]}")
    check("mock detail has no answers", detail.status_code == 200 and not has_forbidden_keys(detail.json().get("blueprint", {})), detail.text[:200])

    # Violation path: attempt on the first mock auto-submits at the limit.
    created = c.post(f"/api/mocks/{mock_ids[0]}/attempts").json()
    aid = created["attempt_id"]
    resumed = c.post(f"/api/mocks/{mock_ids[0]}/attempts").json()
    check("attempt create then resume", resumed["attempt_id"] == aid and resumed.get("resumed") is True, str(resumed))
    state = c.get(f"/api/attempts/{aid}").json()
    qids_a = [q["id"] for q in state["questions"]]
    check("in-progress payload: section A, 50 questions, no answer fields",
          state["section"] == "A" and len(qids_a) == 50 and not has_forbidden_keys(state["questions"]) and state["seconds_left"] > 0, str(state)[:200])
    first = qids_a[0]
    c.put(f"/api/attempts/{aid}/answers", json={"question_id": first, "selected": 2, "marked": True, "visited": True, "time_spent_delta": 4})
    mid = c.get(f"/api/attempts/{aid}").json()["answers"].get(first, {})
    check("answer saved and marked", mid.get("selected") == 2 and mid.get("marked") is True, str(mid))
    c.put(f"/api/attempts/{aid}/answers", json={"question_id": first, "selected": None, "marked": False})
    cleared = c.get(f"/api/attempts/{aid}").json()["answers"].get(first, {})
    check("clear response and unmark", cleared.get("selected") is None and cleared.get("marked") is False, str(cleared))
    wrong_section = c.put(f"/api/attempts/{aid}/answers", json={"question_id": mock_sections(mock_ids[0])["B"][0], "selected": 1})
    check("answer for closed section rejected (409)", wrong_section.status_code == 409, str(wrong_section.status_code))
    last = {}
    for _ in range(3):
        last = c.post(f"/api/attempts/{aid}/violations", json={"kind": "tab_hidden", "detail": "smoke"}).json()
    check("violations to the limit auto-submit", last.get("count") == 3 and last.get("auto_submitted") is True, str(last))
    done = c.get(f"/api/attempts/{aid}").json()
    check("attempt status auto_submitted", done["status"] == "auto_submitted" and done["section"] is None, str(done)[:200])
    late = c.put(f"/api/attempts/{aid}/answers", json={"question_id": first, "selected": 1})
    check("answers after auto-submit rejected (409)", late.status_code == 409, str(late.status_code))
    res = c.get(f"/api/attempts/{aid}/result").json()
    check("auto-submitted result has 2 sections and violations", set(res["scores"]) == {"A", "B"} and len(res["violations"]) == 3, str(res)[:200])

    # Scoring path on the second mock: +3 / -1 / 0 against locally computed expectation.
    mock_id = mock_ids[1]
    secs = mock_sections(mock_id)
    aid = c.post(f"/api/mocks/{mock_id}/attempts").json()["attempt_id"]
    picks_a = pick_plan(secs["A"], keys, 30, 10)
    check("section A answers saved", put_answers(c, aid, picks_a))
    sub_a = c.post(f"/api/attempts/{aid}/sections/A/submit").json()
    check("submit section A opens B", sub_a.get("next_section") == "B" and not sub_a.get("finished"), str(sub_a))
    state_b = c.get(f"/api/attempts/{aid}").json()
    check("section B payload, no answer fields", state_b["section"] == "B" and len(state_b["questions"]) == 50 and not has_forbidden_keys(state_b["questions"]), str(state_b)[:200])
    back = c.put(f"/api/attempts/{aid}/answers", json={"question_id": secs["A"][0], "selected": 0})
    check("no return to section A (409)", back.status_code == 409, str(back.status_code))
    picks_b = pick_plan(secs["B"], keys, 20, 5)
    put_answers(c, aid, picks_b)
    sub_b = c.post(f"/api/attempts/{aid}/sections/B/submit").json()
    check("submit section B finishes attempt", sub_b.get("finished") is True and sub_b.get("status") == "submitted", str(sub_b))
    result = c.get(f"/api/attempts/{aid}/result").json()
    exp_a, exp_b = expected_score(secs["A"], keys, picks_a), expected_score(secs["B"], keys, picks_b)
    got_a, got_b = result["scores"]["A"], result["scores"]["B"]
    check("section A score matches +3/-1", (got_a["score"], got_a["correct"], got_a["wrong"]) == exp_a and got_a["unattempted"] == 10, f"{got_a} vs {exp_a}")
    check("section B score matches +3/-1", (got_b["score"], got_b["correct"], got_b["wrong"]) == exp_b and got_b["unattempted"] == 25, f"{got_b} vs {exp_b}")
    check("total = A + B, max 300", result["total"]["score"] == exp_a[0] + exp_b[0] and result["total"]["max"] == 300, str(result["total"]))
    review = result.get("review") or []
    check("review lists 100 questions with answer and explanation", len(review) == 100 and all("answer" in r and r.get("explanation") for r in review[:5]), str(len(review)))
    check("repeat_info present", "repeat_info" in result)
    attempts = c.get("/api/attempts").json()
    check("attempts list has both attempts", len(attempts) >= 2, str(len(attempts)))
    analytics = c.get("/api/analytics")
    check("analytics", analytics.status_code == 200 and {"trend", "topic_accuracy"} <= set(analytics.json()), analytics.text[:200])
    mocks_after = {m["id"]: m for m in c.get("/api/mocks").json()}
    check("mock status completed with best score", mocks_after[mock_id]["status"] == "completed" and mocks_after[mock_id]["best_score"] == result["total"]["score"], str(mocks_after[mock_id]))


def expiry_checks(c: httpx.Client, mock_id: str) -> None:
    aid = c.post(f"/api/mocks/{mock_id}/attempts").json()["attempt_id"]
    q = c.get(f"/api/attempts/{aid}").json()["questions"][0]["id"]
    c.put(f"/api/attempts/{aid}/answers", json={"question_id": q, "selected": 0})
    time.sleep(2.2)
    state = c.get(f"/api/attempts/{aid}").json()
    check("section A auto-submits at the deadline and B opens", state["status"] == "in_progress" and state["section"] == "B", str(state)[:200])
    time.sleep(2.2)
    state = c.get(f"/api/attempts/{aid}").json()
    check("section B auto-submits and attempt ends", state["status"] == "auto_submitted", str(state)[:200])
    late = c.put(f"/api/attempts/{aid}/answers", json={"question_id": q, "selected": 1})
    check("late answer rejected (409)", late.status_code == 409, str(late.status_code))
    res = c.get(f"/api/attempts/{aid}/result").json()
    check("expired attempt keeps the saved answer", res["scores"]["A"]["correct"] + res["scores"]["A"]["wrong"] == 1, str(res["scores"]["A"]))


def print_table() -> None:
    width = max(len(n) for n, _, _ in RESULTS)
    print()
    for name, ok, detail in RESULTS:
        print(f"{'PASS' if ok else 'FAIL'}  {name.ljust(width)}  {detail}")
    failed = sum(1 for _, ok, _ in RESULTS if not ok)
    print(f"\n{len(RESULTS) - failed}/{len(RESULTS)} passed")


def main() -> int:
    keys = answer_keys()
    run_script("validate_content.py")
    run_script("build_mocks.py", "--check")
    server: Server | None = None
    with tempfile.TemporaryDirectory(prefix="ccatprep-smoke-") as data_dir:
        try:
            server = Server(data_dir, LONG_MINUTES)
            mocks = core_checks(server.client)
            exam_checks(server.client, mocks, keys)
            server.stop()
            server = Server(data_dir, SHORT_MINUTES)
            expiry_checks(server.client, mocks[2]["id"])
            server.stop()
            server = Server(data_dir, LONG_MINUTES)
            c = server.client
            check("persistence: profile", c.get("/api/profile").json().get("name") == "Smoke")
            check("persistence: attempts", len(c.get("/api/attempts").json()) >= 3)
            check("persistence: plan task", any(t.get("done") for t in c.get("/api/plan").json()["days"][0]["tasks"]))
            check("persistence: mocks still 20", len(c.get("/api/mocks").json()) == 20)
        except Exception as exc:  # noqa: BLE001
            check("smoke run completed", False, repr(exc))
        finally:
            if server is not None:
                server.stop()
    print_table()
    return 0 if all(ok for _, ok, _ in RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
