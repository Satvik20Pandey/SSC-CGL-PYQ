"""SQLite database for candidate performance tracking."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "performance.db"


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_connection()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS candidates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE COLLATE NOCASE,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS exam_attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            candidate_id INTEGER NOT NULL,
            paper_id TEXT NOT NULL,
            paper_label TEXT NOT NULL,
            score REAL NOT NULL,
            max_score REAL NOT NULL DEFAULT 200,
            cutoff REAL NOT NULL DEFAULT 160,
            passed INTEGER NOT NULL DEFAULT 0,
            correct INTEGER NOT NULL DEFAULT 0,
            wrong INTEGER NOT NULL DEFAULT 0,
            unattempted INTEGER NOT NULL DEFAULT 0,
            section_scores TEXT NOT NULL DEFAULT '{}',
            weak_areas TEXT NOT NULL DEFAULT '[]',
            strong_areas TEXT NOT NULL DEFAULT '[]',
            focus_topics TEXT NOT NULL DEFAULT '[]',
            answers_detail TEXT NOT NULL DEFAULT '[]',
            time_taken_seconds INTEGER DEFAULT 0,
            attempted_at TEXT NOT NULL,
            FOREIGN KEY (candidate_id) REFERENCES candidates(id),
            UNIQUE(candidate_id, paper_id)
        );

        CREATE TABLE IF NOT EXISTS daily_activity (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            candidate_id INTEGER NOT NULL,
            activity_date TEXT NOT NULL,
            exams_taken INTEGER NOT NULL DEFAULT 0,
            total_score REAL NOT NULL DEFAULT 0,
            total_questions INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY (candidate_id) REFERENCES candidates(id),
            UNIQUE(candidate_id, activity_date)
        );

        CREATE INDEX IF NOT EXISTS idx_attempts_candidate ON exam_attempts(candidate_id);
        CREATE INDEX IF NOT EXISTS idx_daily_candidate ON daily_activity(candidate_id);
    """)
    conn.commit()
    conn.close()


def get_or_create_candidate(name: str) -> int:
    name = name.strip()
    conn = get_connection()
    row = conn.execute(
        "SELECT id FROM candidates WHERE name = ? COLLATE NOCASE", (name,)
    ).fetchone()
    if row:
        conn.close()
        return row["id"]

    now = datetime.utcnow().isoformat()
    cur = conn.execute(
        "INSERT INTO candidates (name, created_at) VALUES (?, ?)", (name, now)
    )
    conn.commit()
    cid = cur.lastrowid
    conn.close()
    return cid


def save_attempt(
    candidate_name: str,
    paper_id: str,
    paper_label: str,
    result: dict,
    time_taken: int = 0,
) -> dict:
    cid = get_or_create_candidate(candidate_name)
    conn = get_connection()

    existing = conn.execute(
        """SELECT id, score, correct, wrong, unattempted
           FROM exam_attempts WHERE candidate_id = ? AND paper_id = ?""",
        (cid, paper_id),
    ).fetchone()

    now = datetime.utcnow().isoformat()
    today = datetime.utcnow().strftime("%Y-%m-%d")
    is_reattempt = existing is not None
    old_score = existing["score"] if existing else 0
    old_questions = (
        (existing["correct"] + existing["wrong"] + existing["unattempted"])
        if existing else 0
    )

    fields = (
        result["score"],
        result["correct"],
        result["wrong"],
        result["unattempted"],
        json.dumps(result["section_scores"]),
        json.dumps(result["weak_areas"]),
        json.dumps(result["strong_areas"]),
        json.dumps(result["focus_topics"]),
        json.dumps(result["answers_detail"]),
        time_taken,
        now,
        1 if result["passed"] else 0,
    )

    if existing:
        conn.execute(
            """UPDATE exam_attempts SET
                score=?, correct=?, wrong=?, unattempted=?,
                section_scores=?, weak_areas=?, strong_areas=?, focus_topics=?,
                answers_detail=?, time_taken_seconds=?, attempted_at=?, passed=?
            WHERE candidate_id=? AND paper_id=?""",
            (*fields, cid, paper_id),
        )
    else:
        conn.execute(
            """INSERT INTO exam_attempts
                (candidate_id, paper_id, paper_label, score, passed,
                 correct, wrong, unattempted, section_scores, weak_areas,
                 strong_areas, focus_topics, answers_detail, time_taken_seconds, attempted_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                cid, paper_id, paper_label, result["score"], 1 if result["passed"] else 0,
                result["correct"], result["wrong"], result["unattempted"],
                json.dumps(result["section_scores"]),
                json.dumps(result["weak_areas"]),
                json.dumps(result["strong_areas"]),
                json.dumps(result["focus_topics"]),
                json.dumps(result["answers_detail"]),
                time_taken, now,
            ),
        )

    daily = conn.execute(
        "SELECT id, exams_taken, total_score, total_questions FROM daily_activity WHERE candidate_id=? AND activity_date=?",
        (cid, today),
    ).fetchone()

    new_questions = result["correct"] + result["wrong"] + result["unattempted"]

    if daily:
        if is_reattempt:
            conn.execute(
                """UPDATE daily_activity SET
                    total_score=?, total_questions=?
                WHERE id=?""",
                (
                    daily["total_score"] - old_score + result["score"],
                    daily["total_questions"] - old_questions + new_questions,
                    daily["id"],
                ),
            )
        else:
            conn.execute(
                """UPDATE daily_activity SET
                    exams_taken=?, total_score=?, total_questions=?
                WHERE id=?""",
                (
                    daily["exams_taken"] + 1,
                    daily["total_score"] + result["score"],
                    daily["total_questions"] + new_questions,
                    daily["id"],
                ),
            )
    else:
        conn.execute(
            """INSERT INTO daily_activity (candidate_id, activity_date, exams_taken, total_score, total_questions)
            VALUES (?, ?, 1, ?, ?)""",
            (cid, today, result["score"], new_questions),
        )

    conn.commit()
    conn.close()
    return {"saved": True, "candidate_id": cid, "reattempt": is_reattempt}


def get_performance(name: str) -> dict | None:
    name = name.strip()
    conn = get_connection()
    candidate = conn.execute(
        "SELECT id, name, created_at FROM candidates WHERE name = ? COLLATE NOCASE", (name,)
    ).fetchone()
    if not candidate:
        conn.close()
        return None

    cid = candidate["id"]
    attempts = conn.execute(
        """SELECT paper_id, paper_label, score, max_score, cutoff, passed,
                  correct, wrong, unattempted, section_scores, weak_areas, strong_areas,
                  focus_topics, time_taken_seconds, attempted_at
           FROM exam_attempts WHERE candidate_id = ? ORDER BY attempted_at DESC""",
        (cid,),
    ).fetchall()

    daily = conn.execute(
        """SELECT activity_date, exams_taken, total_score, total_questions
           FROM daily_activity WHERE candidate_id = ? ORDER BY activity_date DESC LIMIT 30""",
        (cid,),
    ).fetchall()
    conn.close()

    attempt_list = []
    total_correct = total_wrong = total_passed = 0
    for a in attempts:
        attempt_list.append({
            "paper_id": a["paper_id"],
            "paper_label": a["paper_label"],
            "score": a["score"],
            "max_score": a["max_score"],
            "cutoff": a["cutoff"],
            "passed": bool(a["passed"]),
            "correct": a["correct"],
            "wrong": a["wrong"],
            "unattempted": a["unattempted"],
            "section_scores": json.loads(a["section_scores"]),
            "weak_areas": json.loads(a["weak_areas"]),
            "strong_areas": json.loads(a["strong_areas"]),
            "focus_topics": json.loads(a["focus_topics"]),
            "time_taken_seconds": a["time_taken_seconds"],
            "attempted_at": a["attempted_at"],
        })
        total_correct += a["correct"]
        total_wrong += a["wrong"]
        if a["passed"]:
            total_passed += 1

    return {
        "name": candidate["name"],
        "member_since": candidate["created_at"],
        "total_exams": len(attempt_list),
        "total_passed": total_passed,
        "total_correct": total_correct,
        "total_wrong": total_wrong,
        "cutoff": 160,
        "attempts": attempt_list,
        "daily_progress": [
            {
                "date": d["activity_date"],
                "exams_taken": d["exams_taken"],
                "total_score": d["total_score"],
                "total_questions": d["total_questions"],
            }
            for d in daily
        ],
    }


def get_completed_papers(name: str) -> set[str]:
    name = name.strip()
    conn = get_connection()
    candidate = conn.execute(
        "SELECT id FROM candidates WHERE name = ? COLLATE NOCASE", (name,)
    ).fetchone()
    if not candidate:
        conn.close()
        return set()

    rows = conn.execute(
        "SELECT paper_id FROM exam_attempts WHERE candidate_id = ?", (candidate["id"],)
    ).fetchall()
    conn.close()
    return {r["paper_id"] for r in rows}
