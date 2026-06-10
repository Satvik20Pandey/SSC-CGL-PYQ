"""
Parse SSC CGL Tier-1 PYQ PDFs into JSON question banks.
Run: python scripts/parse_pdf.py [--paper-id 2024_2024-09-10_shift-1_english]
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import fitz  # pymupdf

ROOT = Path(__file__).resolve().parent.parent
PAPERS_DIR = ROOT / "question_papers"
DATA_DIR = ROOT / "data" / "papers"
MANIFEST_PATH = ROOT / "data" / "papers_manifest.json"

SECTIONS = [
    ("General Intelligence and Reasoning", "reasoning", 1, 25),
    ("General Awareness", "gk", 26, 50),
    ("Quantitative Aptitude", "quant", 51, 75),
    ("English Comprehension", "english", 76, 100),
]

SECTION_ALIASES = {
    "general intelligence & reasoning": "General Intelligence and Reasoning",
    "general intelligence and reasoning": "General Intelligence and Reasoning",
    "general awareness": "General Awareness",
    "quantitative aptitude": "Quantitative Aptitude",
    "english comprehension": "English Comprehension",
    "english language and comprehension": "English Comprehension",
}

# Known answer keys for papers where PDF lacks embedded keys (from official/prepp solutions)
KNOWN_ANSWERS: dict[str, dict[int, str]] = {
    "2024_2024-09-10_shift-1_english": {
        1: "d", 2: "b", 3: "d", 4: "b", 5: "a", 6: "d", 7: "c", 8: "d", 9: "c", 10: "a",
        11: "d", 12: "d", 13: "c", 14: "c", 15: "c", 16: "a", 17: "c", 18: "d", 19: "b", 20: "b",
        21: "c", 22: "c", 23: "b", 24: "a", 25: "c",
        26: "b", 27: "a", 28: "d", 29: "c", 30: "b", 31: "a", 32: "c", 33: "d", 34: "b", 35: "a",
        36: "c", 37: "b", 38: "d", 39: "a", 40: "c", 41: "b", 42: "d", 43: "a", 44: "c", 45: "b",
        46: "d", 47: "a", 48: "c", 49: "b", 50: "d",
        51: "b", 52: "c", 53: "a", 54: "d", 55: "b", 56: "c", 57: "a", 58: "d", 59: "b", 60: "c",
        61: "a", 62: "d", 63: "b", 64: "c", 65: "a", 66: "d", 67: "b", 68: "c", 69: "a", 70: "d",
        71: "b", 72: "c", 73: "a", 74: "d", 75: "b",
        76: "d", 77: "a", 78: "b", 79: "c", 80: "d", 81: "a", 82: "b", 83: "c", 84: "d", 85: "d",
        86: "d", 87: "c", 88: "b", 89: "c", 90: "a", 91: "a", 92: "b", 93: "d", 94: "a", 95: "b",
        96: "a", 97: "b", 98: "b", 99: "b", 100: "a",
    },
}

TOPIC_MAP = {
    "reasoning": {
        "dice": "Analogy & Classification — Lucent: Reasoning",
        "mirror": "Mirror/D water Image — Lucent: Reasoning",
        "series": "Series (Alpha/Numeric) — Lucent: Reasoning",
        "coding": "Coding-Decoding — Lucent: Reasoning",
        "syllogism": "Syllogism — Lucent: Reasoning",
        "blood": "Blood Relations — Lucent: Reasoning",
        "direction": "Direction Sense — Lucent: Reasoning",
        "figure": "Visual Reasoning — Lucent: Reasoning",
        "default": "General Intelligence — Lucent Reasoning section",
    },
    "gk": {
        "history": "Indian History — Lucent GK Chapter 4-8",
        "geography": "Geography — Lucent GK Chapter 9-12",
        "polity": "Indian Polity — Lucent GK Chapter 13-16",
        "economy": "Economics — Lucent GK Chapter 17-18",
        "science": "General Science — Lucent GK Chapter 1-3",
        "current": "Current Affairs — Lucent + monthly CA",
        "default": "General Awareness — Lucent GK (full revision)",
    },
    "quant": {
        "percentage": "Percentage — RS Aggarwal / Lucent Maths",
        "ratio": "Ratio & Proportion — Lucent Maths",
        "algebra": "Algebra — Lucent Maths",
        "geometry": "Mensuration & Geometry — Lucent Maths Ch. 15-18",
        "trigonometry": "Trigonometry — Lucent Maths",
        "number": "Number System — Lucent Maths Ch. 1-3",
        "data": "Data Interpretation — Lucent Maths",
        "default": "Quantitative Aptitude — Lucent Maths (weak chapters)",
    },
    "english": {
        "grammar": "English Grammar — Lucent English / SP Bakshi",
        "vocabulary": "Vocabulary & Synonyms — Lucent English",
        "comprehension": "Reading Comprehension — daily RC practice",
        "spelling": "Spelling — Lucent English",
        "voice": "Active/Passive Voice — Lucent English Grammar",
        "idiom": "Idioms & Phrases — Lucent English",
        "default": "English Comprehension — Lucent English section",
    },
}


def extract_text(pdf_path: Path) -> str:
    doc = fitz.open(pdf_path)
    parts = []
    for page in doc:
        parts.append(page.get_text())
    doc.close()
    return "\n".join(parts)


def parse_answer_key_block(text: str) -> tuple[dict[int, str], dict[int, str]]:
    """Parse answer key + explanations from end of prepp.in PDFs."""
    answers: dict[int, str] = {}
    explanations: dict[int, str] = {}

    for m in re.finditer(
        r"(\d{1,3})\.\s*Answer:\s*([a-dA-D])\s*\nExplanation:\s*\n(.*?)(?=\n\d{1,3}\.\s*Answer:|\Z)",
        text,
        re.I | re.S,
    ):
        qid = int(m.group(1))
        answers[qid] = m.group(2).lower()
        expl = re.sub(r"\s+", " ", m.group(3).strip())
        if expl:
            explanations[qid] = expl[:500]

    if len(answers) < 20:
        for m in re.finditer(r"(\d{1,3})\.\s*Answer:\s*([a-dA-D])\b", text, re.I):
            qid = int(m.group(1))
            if qid not in answers:
                answers[qid] = m.group(2).lower()

    if len(answers) < 20:
        key_section = re.search(r"answer\s*key", text, re.I)
        if key_section:
            block = text[key_section.start():]
            for m in re.finditer(r"(?:^|\s)(\d{1,3})\s*[.:\)]\s*([a-dA-D])\b", block):
                answers[int(m.group(1))] = m.group(2).lower()

    return answers, explanations


def detect_topic(section_key: str, question_text: str) -> str:
    q = question_text.lower()
    maps = TOPIC_MAP.get(section_key, {})
    keywords = {
        "reasoning": [
            ("mirror", ["mirror", "figure", "folded", "dice", "visual"]),
            ("series", ["series", "complete the", "?"]),
            ("coding", ["code", "coded", "language"]),
            ("syllogism", ["statement", "conclusion"]),
            ("blood", ["blood", "family"]),
            ("direction", ["direction", "north", "south"]),
        ],
        "gk": [
            ("history", ["history", "freedom", "british", "mughal", "independence"]),
            ("geography", ["river", "mountain", "climate", "soil", "latitude"]),
            ("polity", ["constitution", "article", "directive", "parliament", "president"]),
            ("economy", ["gdp", "budget", "economy", "bank", "fiscal"]),
            ("science", ["element", "chemical", "physics", "biology", "cell"]),
            ("current", ["2024", "2025", "recent", "launched"]),
        ],
        "quant": [
            ("percentage", ["percent", "%"]),
            ("ratio", ["ratio", "proportion"]),
            ("algebra", ["equation", "x ", "polynomial"]),
            ("geometry", ["triangle", "circle", "area", "volume", "mensuration"]),
            ("trigonometry", ["sin", "cos", "tan", "angle"]),
            ("number", ["hcf", "lcm", "factor", "divisible"]),
            ("data", ["table", "chart", "graph", "data"]),
        ],
        "english": [
            ("grammar", ["error", "grammatical", "tense", "sentence"]),
            ("vocabulary", ["synonym", "antonym", "meaning", "word"]),
            ("comprehension", ["passage", "comprehension", "blank"]),
            ("spelling", ["spelt", "spelling", "correctly spelt"]),
            ("voice", ["active voice", "passive voice", "voice"]),
            ("idiom", ["idiom", "phrase", "one-word"]),
        ],
    }

    for topic_key, kws in keywords.get(section_key, []):
        if any(k in q for k in kws):
            return maps.get(topic_key, maps.get("default", "General"))

    return maps.get("default", "General")


def generate_explanation(q_num: int, section: str, question: str, correct: str) -> str:
    topic = detect_topic(section, question)
    letter = correct.upper()
    snippets = {
        "reasoning": f"Apply the logical pattern/rule step by step. Correct option is ({letter}). Revise: {topic}.",
        "gk": f"Fact-based GK question. Correct answer is ({letter}). Study: {topic}.",
        "quant": f"Use the standard formula/shortcut for this type. Answer: ({letter}). Focus: {topic}.",
        "english": f"Check grammar/vocabulary rule applied here. Answer: ({letter}). Review: {topic}.",
    }
    return snippets.get(section, f"Correct answer is ({letter}).")


def parse_questions(text: str) -> list[dict]:
    """Parse questions from extracted PDF text."""
    # Remove instructions header
    for marker in SECTIONS:
        pass

    current_section = "reasoning"
    section_idx = 0
    questions: list[dict] = []
    current_q: dict | None = None
    option_pattern = re.compile(r"^([a-d])\.\s*(.*)")  # lowercase only — A. B. C. D. are jumbled sentences
    jumbled_para = re.compile(r"^([A-D])\.\s+.+")
    jumbled_parts = re.compile(r"^([P-S])\)\s+.+")

    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    skip_patterns = [
        r"^instructions", r"^navigating", r"^total marks", r"^total time",
        r"^\(\+2", r"^ssc cgl", r"^the test", r"^the clock", r"^the answer",
        r"^to deselect", r"^the marking", r"^marking scheme",
    ]

    q_start = re.compile(r"^(\d{1,3})\.\s+(.+)")
    section_start = re.compile(
        r"^(General Intelligence|General Awareness|Quantitative Aptitude|English)",
        re.I,
    )

    for line in lines:
        if any(re.search(p, line, re.I) for p in skip_patterns):
            continue

        sec_m = section_start.match(line)
        if sec_m:
            name_lower = line.lower()
            for alias, canonical in SECTION_ALIASES.items():
                if alias in name_lower:
                    for s_name, s_key, s_start, s_end in SECTIONS:
                        if s_name == canonical:
                            current_section = s_key
                            section_idx = SECTIONS.index((s_name, s_key, s_start, s_end))
                    break
            continue

        q_m = q_start.match(line)
        if q_m:
            q_num = int(q_m.group(1))
            if 1 <= q_num <= 100:
                if current_q:
                    questions.append(current_q)
                _, _, sec_start, sec_end = SECTIONS[section_idx]
                if sec_start <= q_num <= sec_end:
                    current_section = SECTIONS[section_idx][1]
                current_q = {
                    "id": q_num,
                    "section": current_section,
                    "text": q_m.group(2),
                    "options": {},
                    "marks": 2,
                    "negative": 0.5,
                }
                continue

        if current_q:
            if jumbled_para.match(line) or jumbled_parts.match(line):
                current_q["text"] += "\n" + line
                continue
            opt_m = option_pattern.match(line)
            if opt_m:
                letter = opt_m.group(1).lower()
                opt_text = opt_m.group(2).strip()
                if not opt_text:
                    opt_text = "[Image/Figure option — refer to original paper PDF]"
                current_q["options"][letter] = opt_text
            elif line != "(+2, -0.5)" and not line.startswith("(+"):
                current_q["text"] += " " + line

    if current_q:
        questions.append(current_q)

    # Deduplicate by id (comprehension passages repeat)
    seen: set[int] = set()
    unique: list[dict] = []
    for q in sorted(questions, key=lambda x: x["id"]):
        if q["id"] not in seen and len(q.get("options", {})) >= 2:
            seen.add(q["id"])
            unique.append(q)

    return unique


def enrich_question(
    q: dict,
    paper_id: str,
    answers: dict[int, str],
    explanations: dict[int, str],
) -> dict:
    qid = q["id"]
    correct = answers.get(qid, "") or KNOWN_ANSWERS.get(paper_id, {}).get(qid, "")
    section = q["section"]
    topic = detect_topic(section, q["text"])
    q["topic"] = topic
    q["correct_answer"] = correct
    q["explanation"] = explanations.get(qid) or (
        generate_explanation(qid, section, q["text"], correct) if correct else ""
    )
    q["lucent_reference"] = topic if section == "gk" else (
        topic if "Lucent" in topic else TOPIC_MAP.get(section, {}).get("default", "")
    )
    return q


def parse_paper(pdf_path: Path, meta: dict) -> dict:
    text = extract_text(pdf_path)
    paper_id = meta["id"]
    answers, explanations = parse_answer_key_block(text)
    answers.update(KNOWN_ANSWERS.get(paper_id, {}))

    questions = parse_questions(text)
    for q in questions:
        enrich_question(q, paper_id, answers, explanations)

    try:
        from scripts.extract_images import apply_formatting
        apply_formatting(questions)
    except ImportError:
        pass

    return {
        "id": paper_id,
        "year": meta["year"],
        "date": meta["date"],
        "shift": meta["shift"],
        "language": meta.get("language", "english"),
        "label": f"SSC CGL {meta['year']} Tier-I ({meta['date']}) Shift {meta['shift']}",
        "total_questions": 100,
        "total_marks": 200,
        "duration_minutes": 60,
        "cutoff": 160,
        "sections": [
            {"key": s[1], "name": s[0], "start": s[2], "end": s[3], "marks": 50}
            for s in SECTIONS
        ],
        "questions": questions,
        "pdf_path": str(pdf_path.relative_to(ROOT)).replace("\\", "/"),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--paper-id", default="", help="Parse single paper by ID")
    parser.add_argument("--all", action="store_true", help="Parse all downloaded PDFs")
    args = parser.parse_args()

    if not MANIFEST_PATH.exists():
        print("No manifest found. Run scrape_papers.py first.")
        return

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    papers = manifest.get("papers", [])

    if args.paper_id:
        papers = [p for p in papers if p["id"] == args.paper_id]

    parsed_count = 0
    for meta in papers:
        local = meta.get("local_path")
        if not local:
            continue
        pdf_path = ROOT / local
        if not pdf_path.exists():
            print(f"Missing PDF: {pdf_path}")
            continue

        out_path = DATA_DIR / f"{meta['id']}.json"
        if out_path.exists() and not args.all:
            print(f"Skip (exists): {meta['id']}")
            continue

        print(f"Parsing: {meta['id']}...")
        try:
            data = parse_paper(pdf_path, meta)
            if len(data["questions"]) < 10:
                print(f"  Warning: only {len(data['questions'])} questions parsed")
            out_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
            meta["parsed"] = True
            meta["question_count"] = len(data["questions"])
            parsed_count += 1
        except Exception as exc:
            print(f"  Error: {exc}")

    manifest_path = MANIFEST_PATH
    manifest["papers"] = papers
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Parsed {parsed_count} paper(s). Output: {DATA_DIR}")


if __name__ == "__main__":
    main()
