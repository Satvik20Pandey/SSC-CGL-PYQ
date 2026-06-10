"""
File-based performance backup — survives Render redeploys when pushed to GitHub.

Each exam attempt is saved as JSON under data/performance_records/.
On app startup, records are merged into SQLite.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RECORDS_DIR = ROOT / "data" / "performance_records"
REGISTRY_FILE = RECORDS_DIR / "_candidates.json"


def _slug(text: str) -> str:
    s = re.sub(r"[^\w\s-]", "", text.strip().lower())
    return re.sub(r"[\s_]+", "_", s)[:60] or "candidate"


def record_path(candidate_name: str, paper_id: str) -> Path:
    return RECORDS_DIR / f"{_slug(candidate_name)}__{paper_id}.json"


def save_record(
    candidate_name: str,
    paper_id: str,
    paper_label: str,
    result: dict,
    time_taken: int = 0,
    reattempt: bool = False,
) -> Path:
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.utcnow().isoformat()

    payload = {
        "candidate_name": candidate_name.strip(),
        "paper_id": paper_id,
        "paper_label": paper_label,
        "score": result["score"],
        "max_score": result.get("max_score", 200),
        "cutoff": result.get("cutoff", 160),
        "passed": result["passed"],
        "correct": result["correct"],
        "wrong": result["wrong"],
        "unattempted": result["unattempted"],
        "accuracy": result.get("accuracy", 0),
        "section_scores": result["section_scores"],
        "weak_areas": result["weak_areas"],
        "strong_areas": result["strong_areas"],
        "focus_topics": result["focus_topics"],
        "answers_detail": result["answers_detail"],
        "time_taken_seconds": time_taken,
        "attempted_at": now,
        "reattempt": reattempt,
    }

    path = record_path(candidate_name, paper_id)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    _update_registry(candidate_name.strip(), now)
    return path


def _update_registry(name: str, ts: str) -> None:
    registry: dict = {}
    if REGISTRY_FILE.exists():
        try:
            registry = json.loads(REGISTRY_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            registry = {}
    entry = registry.get(name.lower(), {"name": name, "first_seen": ts, "attempts": 0})
    entry["name"] = name
    entry["last_seen"] = ts
    entry["attempts"] = entry.get("attempts", 0) + 1
    if "first_seen" not in entry:
        entry["first_seen"] = ts
    registry[name.lower()] = entry
    REGISTRY_FILE.write_text(json.dumps(registry, indent=2, ensure_ascii=False), encoding="utf-8")


def list_records() -> list[dict]:
    if not RECORDS_DIR.exists():
        return []
    out = []
    for f in sorted(RECORDS_DIR.glob("*.json")):
        if f.name.startswith("_"):
            continue
        try:
            out.append(json.loads(f.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, OSError):
            continue
    return out


def clear_all_records() -> int:
    if not RECORDS_DIR.exists():
        return 0
    n = 0
    for f in RECORDS_DIR.glob("*.json"):
        f.unlink()
        n += 1
    return n


def export_all() -> dict:
    records = list_records()
    registry = {}
    if REGISTRY_FILE.exists():
        try:
            registry = json.loads(REGISTRY_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {
        "exported_at": datetime.utcnow().isoformat(),
        "total_candidates": len(registry),
        "total_attempts": len(records),
        "candidates": registry,
        "attempts": records,
    }
