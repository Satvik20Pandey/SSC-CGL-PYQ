"""SQLite database for candidate performance tracking + file backup."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from app.performance_backup import (
    clear_all_records,
    export_all,
    list_records,
    save_record,
)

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
    restore_from_backup_files()


def _attempt_in_db(name: str, paper_id: str) -> bool:
    conn = get_connection()
    row = conn.execute(
        """SELECT e.id FROM exam_attempts e
           JOIN candidates c ON c.id = e.candidate_id
           WHERE c.name = ? COLLATE NOCASE AND e.paper_id = ?""",
        (name.strip(), paper_id),
    ).fetchone()
    conn.close()
    return row is not None


def restore_from_backup_files() -> int:
    """Merge JSON backup files into SQLite (runs on every startup)."""
    records = list_records()
    if not records:
        return 0

    restored = 0
    for rec in records:
        name = rec.get("candidate_name", "").strip()
        if not name:
            continue
        if _attempt_in_db(name, rec["paper_id"]):
            continue
        result = {
            "score": rec["score"],
            "max_score": rec.get("max_score", 200),
            "cutoff": rec.get("cutoff", 160),
            "passed": rec.get("passed", False),
            "correct": rec["correct"],
            "wrong": rec["wrong"],
            "unattempted": rec["unattempted"],
            "accuracy": rec.get("accuracy", 0),
            "section_scores": rec.get("section_scores", {}),
            "weak_areas": rec.get("weak_areas", []),
            "strong_areas": rec.get("strong_areas", []),
            "focus_topics": rec.get("focus_topics", []),
            "answers_detail": rec.get("answers_detail", []),
        }
        _upsert_attempt_db(
            name,
            rec["paper_id"],
            rec.get("paper_label", rec["paper_id"]),
            result,
            rec.get("time_taken_seconds", 0),
            rec.get("attempted_at", datetime.utcnow().isoformat()),
            skip_backup=True,
        )
        restored += 1
    return restored


def _upsert_attempt_db(
    candidate_name: str,
    paper_id: str,
    paper_label: str,
    result: dict,
    time_taken: int,
    attempted_at: str,
    skip_backup: bool = False,
) -> dict:
    cid = get_or_create_candidate(candidate_name)
    conn = get_connection()

    existing = conn.execute(
        """SELECT id, score, correct, wrong, unattempted
           FROM exam_attempts WHERE candidate_id = ? AND paper_id = ?""",
        (cid, paper_id),
    ).fetchone()

    today = attempted_at[:10] if len(attempted_at) >= 10 else datetime.utcnow().strftime("%Y-%m-%d")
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
        attempted_at,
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
                time_taken, attempted_at,
            ),
        )

    new_questions = result["correct"] + result["wrong"] + result["unattempted"]
    daily = conn.execute(
        "SELECT id, exams_taken, total_score, total_questions FROM daily_activity WHERE candidate_id=? AND activity_date=?",
        (cid, today),
    ).fetchone()

    if daily:
        if is_reattempt:
            conn.execute(
                """UPDATE daily_activity SET total_score=?, total_questions=? WHERE id=?""",
                (
                    daily["total_score"] - old_score + result["score"],
                    daily["total_questions"] - old_questions + new_questions,
                    daily["id"],
                ),
            )
        else:
            conn.execute(
                """UPDATE daily_activity SET exams_taken=?, total_score=?, total_questions=? WHERE id=?""",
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

    if not skip_backup:
        save_record(candidate_name, paper_id, paper_label, result, time_taken, is_reattempt)

    return {"saved": True, "candidate_id": cid, "reattempt": is_reattempt}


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
    now = datetime.utcnow().isoformat()
    return _upsert_attempt_db(
        candidate_name, paper_id, paper_label, result, time_taken, now
    )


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
    total_score = 0
    for a in attempts:
        acc = round(a["correct"] / max(a["correct"] + a["wrong"], 1) * 100, 1)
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
            "accuracy": acc,
            "section_scores": json.loads(a["section_scores"]),
            "weak_areas": json.loads(a["weak_areas"]),
            "strong_areas": json.loads(a["strong_areas"]),
            "focus_topics": json.loads(a["focus_topics"]),
            "time_taken_seconds": a["time_taken_seconds"],
            "attempted_at": a["attempted_at"],
        })
        total_correct += a["correct"]
        total_wrong += a["wrong"]
        total_score += a["score"]
        if a["passed"]:
            total_passed += 1

    avg_score = round(total_score / len(attempt_list), 1) if attempt_list else 0
    overall_acc = round(total_correct / max(total_correct + total_wrong, 1) * 100, 1)

    return {
        "name": candidate["name"],
        "member_since": candidate["created_at"],
        "total_exams": len(attempt_list),
        "total_passed": total_passed,
        "total_correct": total_correct,
        "total_wrong": total_wrong,
        "average_score": avg_score,
        "overall_accuracy": overall_acc,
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


def get_all_candidates_summary() -> list[dict]:
    conn = get_connection()
    rows = conn.execute("""
        SELECT c.name, c.created_at,
               COUNT(e.id) as exams,
               SUM(e.passed) as passed,
               SUM(e.score) as total_score,
               MAX(e.attempted_at) as last_attempt
        FROM candidates c
        LEFT JOIN exam_attempts e ON e.candidate_id = c.id
        GROUP BY c.id ORDER BY last_attempt DESC
    """).fetchall()
    conn.close()
    return [
        {
            "name": r["name"],
            "member_since": r["created_at"],
            "exams": r["exams"] or 0,
            "passed": r["passed"] or 0,
            "total_score": round(r["total_score"] or 0, 1),
            "last_attempt": r["last_attempt"],
        }
        for r in rows
    ]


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


def reset_all_data() -> dict:
    if DB_PATH.exists():
        DB_PATH.unlink()
    cleared = clear_all_records()
    init_db()
    return {"cleared_records": cleared, "db_reset": True}


def get_export_data() -> dict:
    return export_all()
