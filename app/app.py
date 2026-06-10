"""SSC CGL Tier-I PYQ Practice Platform — Flask Application."""

from __future__ import annotations

import json
import os
from pathlib import Path

from flask import Flask, jsonify, render_template, request

from app.database import (
    get_all_candidates_summary,
    get_completed_papers,
    get_export_data,
    get_performance,
    init_db,
    restore_from_backup_files,
    save_attempt,
)
from app.evaluation import evaluate_exam
from app.keepalive import ping_on_activity, start_keepalive

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data" / "papers"
MANIFEST_PATH = ROOT / "data" / "papers_manifest.json"

app = Flask(
    __name__,
    template_folder=str(ROOT / "templates"),
    static_folder=str(ROOT / "static"),
)
app.config["SECRET_KEY"] = "ssc-cgl-pyq-practice-2024"


def load_papers_catalog() -> list[dict]:
    catalog = []
    if MANIFEST_PATH.exists():
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        for p in manifest.get("papers", []):
            json_path = DATA_DIR / f"{p['id']}.json"
            if not json_path.exists():
                continue
            data = json.loads(json_path.read_text(encoding="utf-8"))
            q_count = len(data.get("questions", []))
            if q_count < 50:
                continue
            label = data.get("label", p.get("label", f"SSC CGL {p['year']} Shift {p['shift']}"))
            catalog.append({
                "id": p["id"],
                "year": p["year"],
                "date": p.get("date", "unknown"),
                "shift": p["shift"],
                "language": p.get("language", "english"),
                "label": label,
                "available": True,
                "question_count": q_count,
            })
    else:
        for f in sorted(DATA_DIR.glob("*.json")):
            data = json.loads(f.read_text(encoding="utf-8"))
            catalog.append({
                "id": data["id"],
                "year": data["year"],
                "date": data.get("date", "unknown"),
                "shift": data["shift"],
                "language": data.get("language", "english"),
                "label": data.get("label", data["id"]),
                "available": True,
                "parsed": True,
            })
    return sorted(catalog, key=lambda x: (x["year"], x["date"], x["shift"]), reverse=True)


def load_paper(paper_id: str) -> dict | None:
    path = DATA_DIR / f"{paper_id}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


@app.before_request
def setup():
    if request.path in ("/health", "/ping"):
        return None
    ping_on_activity()
    init_db()


# Also start keep-alive when Flask dev server loads app module directly
start_keepalive()


@app.route("/health")
@app.route("/ping")
def health_check():
    """Lightweight endpoint for uptime monitors (keeps Render free tier awake)."""
    import os
    from app.keepalive import _base_url, _started
    return jsonify({
        "status": "ok",
        "service": "ssc-cgl-pyq",
        "keepalive": _started,
        "url": _base_url() or None,
    }), 200


@app.route("/")
def index():
    papers = load_papers_catalog()
    years = sorted({p["year"] for p in papers if p["available"]}, reverse=True)
    return render_template("index.html", papers=papers, years=years)


@app.route("/instructions")
def instructions():
    name = request.args.get("name", "").strip()
    paper_id = request.args.get("paper_id", "")
    paper = load_paper(paper_id)
    if not name or not paper:
        return render_template("index.html", papers=load_papers_catalog(), years=[], error="Invalid selection.")
    previously_attempted = paper_id in get_completed_papers(name)
    return render_template(
        "instructions.html",
        name=name,
        paper=paper,
        previously_attempted=previously_attempted,
    )


@app.route("/exam")
def exam():
    name = request.args.get("name", "").strip()
    paper_id = request.args.get("paper_id", "")
    paper = load_paper(paper_id)
    if not name or not paper:
        return render_template("index.html", papers=load_papers_catalog(), years=[], error="Invalid selection.")
    exam_paper = {
        "id": paper["id"],
        "label": paper["label"],
        "duration_minutes": paper.get("duration_minutes", 60),
        "total_marks": paper.get("total_marks", 200),
        "cutoff": paper.get("cutoff", 160),
        "sections": paper["sections"],
        "questions": [
            {
                "id": q["id"],
                "section": q["section"],
                "text": q["text"],
                "text_html": q.get("text_html", ""),
                "question_image": q.get("question_image", ""),
                "option_images": q.get("option_images", {}),
                "options": q["options"],
                "marks": q.get("marks", 2),
                "negative": q.get("negative", 0.5),
            }
            for q in paper["questions"]
        ],
    }
    return render_template("exam.html", name=name, paper=exam_paper)


@app.route("/api/papers")
def api_papers():
    return jsonify(load_papers_catalog())


@app.route("/api/paper/<paper_id>")
def api_paper(paper_id: str):
    paper = load_paper(paper_id)
    if not paper:
        return jsonify({"error": "Paper not found"}), 404
    safe = {
        "id": paper["id"],
        "label": paper["label"],
        "duration_minutes": paper.get("duration_minutes", 60),
        "sections": paper["sections"],
        "questions": [
            {
                "id": q["id"],
                "section": q["section"],
                "text": q["text"],
                "text_html": q.get("text_html", ""),
                "question_image": q.get("question_image", ""),
                "option_images": q.get("option_images", {}),
                "options": q["options"],
                "marks": q.get("marks", 2),
                "negative": q.get("negative", 0.5),
            }
            for q in paper["questions"]
        ],
    }
    return jsonify(safe)


@app.route("/api/submit", methods=["POST"])
def api_submit():
    data = request.get_json(force=True)
    name = (data.get("name") or "").strip()
    paper_id = data.get("paper_id", "")
    responses = data.get("responses", {})
    time_taken = int(data.get("time_taken_seconds", 0))

    if not name or not paper_id:
        return jsonify({"error": "Name and paper_id required"}), 400

    paper = load_paper(paper_id)
    if not paper:
        return jsonify({"error": "Paper not found"}), 404

    result = evaluate_exam(paper, responses)
    save_attempt(name, paper_id, paper.get("label", paper_id), result, time_taken)
    result["paper_id"] = paper_id
    result["paper_label"] = paper.get("label", paper_id)
    result["candidate_name"] = name
    return jsonify(result)


@app.route("/result")
def result_page():
    return render_template("result.html")


@app.route("/performance")
def performance_page():
    return render_template("performance.html")


@app.route("/api/performance/<name>")
def api_performance(name: str):
    perf = get_performance(name)
    if not perf:
        return jsonify({"error": "No records found for this name.", "found": False}), 404
    perf["found"] = True
    perf["completed_papers"] = list(get_completed_papers(name))
    return jsonify(perf)


@app.route("/api/completed/<name>")
def api_completed(name: str):
    return jsonify({"completed": list(get_completed_papers(name))})


def _check_admin() -> bool:
    key = request.headers.get("X-Admin-Key") or request.args.get("key", "")
    secret = os.environ.get("ADMIN_SECRET", "ssc-pyq-admin-2024")
    return key == secret


@app.route("/api/admin/export")
def api_admin_export():
    """Export all performance records (for local backup sync)."""
    if not _check_admin():
        return jsonify({"error": "Unauthorized"}), 401
    return jsonify(get_export_data())


@app.route("/api/admin/candidates")
def api_admin_candidates():
    if not _check_admin():
        return jsonify({"error": "Unauthorized"}), 401
    return jsonify({"candidates": get_all_candidates_summary()})


@app.route("/api/admin/restore", methods=["POST"])
def api_admin_restore():
    if not _check_admin():
        return jsonify({"error": "Unauthorized"}), 401
    n = restore_from_backup_files()
    return jsonify({"restored": n})


if __name__ == "__main__":
    init_db()
    app.run(debug=True, host="0.0.0.0", port=5000)
