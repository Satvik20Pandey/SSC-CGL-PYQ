"""
Re-enrich all question JSON from source PDFs:
- Fix jumbled paragraph sentences (A/B/C/D not swallowed as options)
- Bold/underline target words in English vocabulary questions
- Fill missing figure images

Run: python scripts/enrich_from_pdf.py [--download] [--paper-id ID]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.extract_images import (
    apply_formatting,
    apply_vocabulary_highlights,
    build_question_regions,
    strip_answer_key_leak,
    download_pdf,
    extract_block_images,
    extract_paper_images,
    format_question_text,
    get_page_blocks,
    get_option_anchors,
    is_footer_image,
    is_header_logo,
    is_image_option,
    needs_images,
    save_pix,
)
DATA_DIR = ROOT / "data" / "papers"
MANIFEST_PATH = ROOT / "data" / "papers_manifest.json"
IMG_DIR = ROOT / "static" / "img" / "papers"

FIGURE_HINTS = (
    "figure below", "figure above", "shown in the figure", "shown below",
    "following figure", "given figure", "in the figure", "following series",
    "folded and cut", "mirror is placed", "how will it appear",
    "positions of this dice", "positions of the dice", "dice are shown",
    "graph", "chart", "table given", "pie-chart", "bar graph",
    "question mark (?) in the following",
)

def extract_region_lines(pdf: fitz.Document, regions: list[tuple[int, float, float]]) -> list[str]:
    lines: list[str] = []
    for pno, y0, y1 in regions:
        page = pdf[pno]
        pd = get_page_blocks(page)
        for block in pd["blocks"]:
            if block.get("type") != 0:
                continue
            for line in block["lines"]:
                if not (y0 - 5 <= line["bbox"][1] < y1 - 3):
                    continue
                text = "".join(s["text"] for s in line["spans"]).strip()
                if text and text != "(+2, -0.5)":
                    lines.append(text)
    return lines


def parse_question_from_lines(lines: list[str], qnum: int) -> tuple[str, dict[str, str], str | None]:
    """Parse question body, options, and standalone target word from PDF lines."""
    body_parts: list[str] = []
    options: dict[str, str] = {}
    target_word: str | None = None
    started = False

    for line in lines:
        m = re.match(rf"^{qnum}\.\s*(.*)", line)
        if m:
            started = True
            if m.group(1).strip():
                body_parts.append(m.group(1).strip())
            continue
        if not started:
            continue

        if re.match(r"^Answer:\s*[a-d]", line, re.I):
            break

        if re.match(r"^([a-d])\.\s", line):  # lowercase only = MCQ option
            om = re.match(r"^([a-d])\.\s*(.*)", line, re.I)
            if om and om.group(1).islower():
                letter = om.group(1).lower()
                opt = om.group(2).strip()
                options[letter] = opt or "[Image/Figure option]"
            continue

        if re.match(r"^[A-D]\.\s+\S", line):  # jumbled sentence label
            body_parts.append(line)
            continue

        if re.match(r"^[a-d]\.\s", line):
            continue

        if re.match(r"^\([\+\-]", line):
            continue

        # Standalone target word (often on its own line for antonym-from-sentence)
        if (
            len(line.split()) <= 3
            and line[0].isupper()
            and not line.endswith("?")
            and not line.endswith(".")
            and "Select" not in line
            and "Arrange" not in line
            and "Parts" not in line
            and "Sentences" not in line
            and body_parts
            and ("ANTONYM" in " ".join(body_parts) or "SYNONYM" in " ".join(body_parts))
        ):
            target_word = line.strip().strip('"').strip("'")
            body_parts.append(line)
            continue

        body_parts.append(line)

    text = "\n".join(body_parts)
    text = strip_answer_key_leak(text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text, options, target_word


def question_needs_figure(text: str, options: dict) -> bool:
    t = text.lower()
    if any(h in t for h in FIGURE_HINTS):
        return True
    if any(is_image_option(v) for v in options.values()):
        return True
    return needs_images({"text": text, "options": options})


def force_extract_question_image(
    pdf: fitz.Document,
    paper_id: str,
    qnum: int,
    regions: list,
    q: dict,
) -> bool:
    """Extract question figure even when options are plain text."""
    if not question_needs_figure(q.get("text", ""), q.get("options", {})):
        return False
    if q.get("question_image"):
        path = ROOT / "static" / q["question_image"]
        if path.exists() and path.stat().st_size > 2000:
            return False

    all_imgs = []
    anchors = {}
    for pno, y0, y1 in regions:
        page = pdf[pno]
        pd = get_page_blocks(page)
        for im in extract_block_images(page, pd):
            bbox = im["bbox"]
            if is_header_logo(bbox) or is_footer_image(bbox, page.rect.height):
                continue
            if y0 - 15 <= im["y"] < y1 - 5:
                h = bbox[3] - bbox[1]
                w = bbox[2] - bbox[0]
                if h >= 25 and w >= 40:  # skip tiny icons
                    all_imgs.append(im)
        for letter, y in get_option_anchors(pd, y0, y1).items():
            anchors[letter] = y

    if not all_imgs:
        return False

    if anchors:
        cutoff = min(anchors.values()) - 8
        candidates = [im for im in all_imgs if im["y"] < cutoff]
    else:
        candidates = all_imgs

    if not candidates:
        # largest image in region that's not assigned to text-option
        candidates = sorted(all_imgs, key=lambda x: x["pix"].width * x["pix"].height, reverse=True)

    best = max(candidates, key=lambda x: x["pix"].width * x["pix"].height)
    out_dir = IMG_DIR / paper_id
    fname = f"q{qnum}_question.png"
    save_pix(best["pix"], out_dir / fname)
    q["question_image"] = f"img/papers/{paper_id}/{fname}"
    return True


def enrich_paper(data: dict, pdf_path: Path) -> dict:
    paper_id = data["id"]
    pdf = fitz.open(pdf_path)
    regions_map = build_question_regions(pdf)
    stats = {"text": 0, "images": 0, "english": 0}

    for q in data.get("questions", []):
        qnum = q["id"]
        regions = regions_map.get(qnum, [])
        if not regions:
            continue

        lines = extract_region_lines(pdf, regions)
        new_text, new_opts, target_word = parse_question_from_lines(lines, qnum)

        if new_text and len(new_text) > len(q.get("text", "")) * 0.7:
            q["text"] = new_text
            stats["text"] += 1

        # Merge options from PDF if we got all 4
        if len(new_opts) >= 4:
            for k, v in new_opts.items():
                if not is_image_option(q["options"].get(k, "")):
                    q["options"][k] = v

        q["text"] = strip_answer_key_leak(format_question_text(format_jumbled_text(q["text"])))
        html_body = apply_vocabulary_highlights(q["text"], q.get("explanation", ""))
        if target_word and target_word in q["text"] and "<u>" not in html_body:
            import html as html_mod
            html_body = html_body.replace(
                target_word,
                f"<strong><u>{html_mod.escape(target_word)}</u></strong>",
                1,
            )
        if "<u>" in html_body or "<strong>" in html_body:
            q["text_html"] = html_body.replace("\n", "<br>")
            stats["english"] += 1
        else:
            apply_formatting([q])

        if force_extract_question_image(pdf, paper_id, qnum, regions, q):
            stats["images"] += 1

    pdf.close()

    # Full image pass for option images
    extract_paper_images(pdf_path, paper_id, data["questions"])

    # Second pass: any still missing figures
    pdf2 = fitz.open(pdf_path)
    for q in data["questions"]:
        if question_needs_figure(q.get("text", ""), q.get("options", {})):
            if not q.get("question_image"):
                regs = regions_map.get(q["id"], [])
                if force_extract_question_image(pdf2, paper_id, q["id"], regs, q):
                    stats["images"] += 1
    pdf2.close()

    return stats


def format_jumbled_text(text: str) -> str:
    if "jumbled order" not in text.lower():
        return text

    # Ensure A. B. C. D. sentences are on separate lines
    text = re.sub(r"\s+([A-D])\.\s+", r"\n\1. ", text)
    text = re.sub(
        r"(paragraph\.)\s*([A-D]\.)",
        r"\1\n\n\2",
        text,
        flags=re.I,
    )
    # Sentence-order jumbled: P) Q) R) S)
    text = re.sub(r"\s+([P-S])\)\s+", r"\n\1) ", text)
    return text.strip()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--paper-id", default="")
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest_map = {p["id"]: p for p in manifest["papers"]}

    files = sorted(DATA_DIR.glob("*.json"))
    if args.paper_id:
        files = [DATA_DIR / f"{args.paper_id}.json"]

    for jpath in files:
        data = json.loads(jpath.read_text(encoding="utf-8"))
        if len(data.get("questions", [])) < 50:
            continue

        entry = manifest_map.get(data["id"], {})
        pdf_path = download_pdf(entry) if args.download else None
        if not pdf_path or not pdf_path.exists():
            local = ROOT / entry.get("local_path", "").replace("/", "\\")
            if local.exists():
                pdf_path = local
            else:
                print(f"Skip {data['id']}: no PDF")
                continue

        print(f"Enriching {data['id']}...")
        stats = enrich_paper(data, pdf_path)
        jpath.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"  text={stats['text']} english={stats['english']} images={stats['images']}")
        time.sleep(0.15)


if __name__ == "__main__":
    main()
