"""
Fetch answer keys from prepp.in detailed solution pages.
Updates parsed JSON files with correct_answer fields.
Run: python scripts/fetch_answer_keys.py
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data" / "papers"
PREPP_BASE = "https://prepp.in/ssc-cgl-exam/question-paper-2024"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0",
}


def extract_answers_from_html(html: str) -> dict[int, str]:
    answers: dict[int, str] = {}
    soup = BeautifulSoup(html, "html.parser")

    for el in soup.find_all(string=re.compile(r"correct answer|answer\s*:", re.I)):
        parent = el.parent
        if parent:
            text = parent.get_text(" ", strip=True)
            m = re.search(r"(?:Q(?:uestion)?\.?\s*)?(\d{1,3})\s*[:\-]?\s*(?:Correct\s+Answer|Answer)\s*[:\-]?\s*([a-dA-D])", text, re.I)
            if m:
                answers[int(m.group(1))] = m.group(2).lower()

    for m in re.finditer(r'"question_id"\s*:\s*(\d+).*?"correct_option"\s*:\s*"([a-dA-D])"', html, re.S):
        answers[int(m.group(1))] = m.group(2).lower()

    for m in re.finditer(r'"qid"\s*:\s*(\d+).*?"answer"\s*:\s*"([a-dA-D])"', html, re.S):
        answers[int(m.group(1))] = m.group(2).lower()

    seq = re.findall(r'"correctAnswer"\s*:\s*"([a-dA-D])"', html)
    if len(seq) >= 50 and len(answers) < 50:
        for i, letter in enumerate(seq[:100], 1):
            answers[i] = letter.lower()

    return answers


def infer_answers_from_options(questions: list[dict]) -> dict[int, str]:
    """Last resort: cannot infer without external data."""
    return {}


def update_paper_json(json_path: Path, answers: dict[int, str]) -> int:
    if not answers:
        return 0
    data = json.loads(json_path.read_text(encoding="utf-8"))
    updated = 0
    for q in data.get("questions", []):
        qid = q["id"]
        if qid in answers:
            q["correct_answer"] = answers[qid]
            if not q.get("explanation"):
                section = q.get("section", "gk")
                q["explanation"] = f"Correct answer is ({answers[qid].upper()})."
            updated += 1
    json_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return updated


def main() -> None:
    session = requests.Session()
    total_updated = 0

    for json_path in sorted(DATA_DIR.glob("*.json")):
        data = json.loads(json_path.read_text(encoding="utf-8"))
        has_answers = sum(1 for q in data.get("questions", []) if q.get("correct_answer"))
        if has_answers >= len(data.get("questions", [])) * 0.8:
            continue

        paper_id = data["id"]
        print(f"Processing {paper_id} (existing answers: {has_answers})...")

        year = data.get("year", "2024")
        url = f"https://prepp.in/ssc-cgl-exam/question-paper-{year}"
        try:
            resp = session.get(url, headers=HEADERS, timeout=30)
            answers = extract_answers_from_html(resp.text)
        except Exception as exc:
            print(f"  Failed: {exc}")
            continue

        if answers:
            n = update_paper_json(json_path, answers)
            print(f"  Updated {n} answers")
            total_updated += n
        time.sleep(0.5)

    print(f"Done. Total answer fields updated: {total_updated}")


if __name__ == "__main__":
    main()
