"""
Audit all question JSON for common data quality issues.

Run: python scripts/audit_questions.py
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data" / "papers"
IMG_ROOT = ROOT / "static" / "img" / "papers"

FIGURE_HINTS = (
    "figure below", "figure above", "shown in the figure", "shown below",
    "following figure", "given figure", "in the figure", "following series",
    "folded and cut", "mirror is placed", "how will it appear",
    "positions of this dice", "positions of the dice", "dice are shown",
    "graph", "chart", "pie-chart", "bar graph",
)


def needs_figure(text: str) -> bool:
    t = text.lower()
    if "jumbled order" in t or "labelled sentences" in t or "labeled sentences" in t:
        return False
    if any(h in t for h in FIGURE_HINTS):
        return True
    return "figure" in t and "refer" not in t


def main() -> None:
    missing_figures = []
    missing_jumbled = []
    missing_highlights = []
    short_jumbled = []

    for jpath in sorted(DATA_DIR.glob("*.json")):
        data = json.loads(jpath.read_text(encoding="utf-8"))
        if len(data.get("questions", [])) < 50:
            continue
        pid = data["id"]

        for q in data["questions"]:
            text = q.get("text", "")
            html = q.get("text_html", "")

            if needs_figure(text):
                img = q.get("question_image", "")
                if not img or not (ROOT / "static" / img).exists():
                    missing_figures.append((pid, q["id"], text[:80]))

            tl = text.lower()
            if "jumbled order" in tl:
                if not re.search(r"[A-D]\.\s+\w", text) and not re.search(r"[P-S]\)\s+\w", text):
                    missing_jumbled.append((pid, q["id"], text[:100]))
                elif len(text) < 120:
                    short_jumbled.append((pid, q["id"], text[:100]))

            if any(k in tl for k in ("antonym", "synonym", "underlined word")):
                if "<u>" not in html and "<strong>" not in html:
                    missing_highlights.append((pid, q["id"], text[:100]))

    print(f"=== Audit Report ({len(list(DATA_DIR.glob('*.json')))} papers) ===")
    print(f"Missing figures: {len(missing_figures)}")
    for row in missing_figures[:15]:
        print(f"  {row[0]} Q{row[1]}: {row[2]}...")
    if len(missing_figures) > 15:
        print(f"  ... and {len(missing_figures) - 15} more")

    print(f"\nMissing jumbled sentences: {len(missing_jumbled)}")
    for row in missing_jumbled[:10]:
        print(f"  {row[0]} Q{row[1]}: {row[2]}...")

    print(f"\nShort/truncated jumbled: {len(short_jumbled)}")
    print(f"\nMissing English highlights: {len(missing_highlights)}")
    for row in missing_highlights[:10]:
        print(f"  {row[0]} Q{row[1]}: {row[2]}...")


if __name__ == "__main__":
    main()
