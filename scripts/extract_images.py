"""
Extract question/option figure images from SSC CGL PYQ PDFs.
Updates JSON files with question_image and option_images paths.

Run: python scripts/extract_images.py [--paper-id ID] [--download]
"""

from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path

import fitz
import requests

ROOT = Path(__file__).resolve().parent.parent
PAPERS_DIR = ROOT / "question_papers"
DATA_DIR = ROOT / "data" / "papers"
IMG_DIR = ROOT / "static" / "img" / "papers"
MANIFEST_PATH = ROOT / "data" / "papers_manifest.json"

HEADERS = {"User-Agent": "Mozilla/5.0 Chrome/120.0.0.0"}

IMAGE_OPTION_MARKERS = (
    "[image/figure option",
    "refer to original paper",
)


def is_image_option(text: str) -> bool:
    t = (text or "").lower()
    return any(m in t for m in IMAGE_OPTION_MARKERS) or not text.strip()


def needs_images(question: dict) -> bool:
    text = question.get("text", "").lower()
    fig_words = ("figure", "mirror", "shown below", "following series", "given below",
                 "how will it appear", "folded and cut", "dice", "visual")
    if any(w in text for w in fig_words):
        return True
    return any(is_image_option(v) for v in question.get("options", {}).values())


def download_pdf(entry: dict) -> Path | None:
    local = entry.get("local_path")
    if local:
        path = ROOT / local.replace("/", "\\")
        if path.exists() and path.stat().st_size > 5000:
            return path
    url = entry.get("pdf_url")
    if not url:
        return None
    year = entry["year"]
    fname = f"{entry['date']}_shift-{entry['shift']}_{entry.get('language','english')}.pdf"
    dest = PAPERS_DIR / year / fname
    if dest.exists() and dest.stat().st_size > 5000:
        return dest
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        resp = requests.get(url, headers=HEADERS, timeout=120)
        resp.raise_for_status()
        dest.write_bytes(resp.content)
        return dest
    except Exception as exc:
        print(f"  Download failed: {exc}")
        return None


def parse_question_starts(page_dict: dict) -> list[tuple[int, float, float]]:
    """Return [(q_num, y_top, y_bottom_of_header), ...] sorted by y."""
    starts: list[tuple[int, float, float]] = []
    for block in page_dict.get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            text = "".join(s["text"] for s in line.get("spans", [])).strip()
            m = re.match(r"^(\d{1,3})\.\s", text)
            if m:
                qnum = int(m.group(1))
                if 1 <= qnum <= 100:
                    bbox = line["bbox"]
                    starts.append((qnum, bbox[1], bbox[3]))
    starts.sort(key=lambda x: x[1])
    return starts


def get_page_blocks(page: fitz.Page) -> dict:
    return page.get_text("dict")


def extract_block_images(page: fitz.Page, page_dict: dict) -> list[dict]:
    imgs = []
    for block in page_dict.get("blocks", []):
        if block.get("type") != 1:
            continue
        bbox = block["bbox"]
        try:
            pix = page.get_pixmap(clip=fitz.Rect(bbox), dpi=150)
            if pix.width < 20 or pix.height < 15:
                continue
            imgs.append({"bbox": bbox, "pix": pix, "y": bbox[1]})
        except Exception:
            continue
    imgs.sort(key=lambda x: x["y"])
    return imgs


def get_option_anchors(page_dict: dict, y_min: float, y_max: float) -> dict[str, float]:
    anchors: dict[str, float] = {}
    for block in page_dict.get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            text = "".join(s["text"] for s in line.get("spans", [])).strip().lower()
            m = re.match(r"^([a-d])\.\s*$", text)
            if not m:
                m = re.match(r"^([a-d])\.\s", text)
            if m:
                y = line["bbox"][1]
                if y_min - 5 <= y <= y_max + 5:
                    anchors[m.group(1)] = y
    return anchors


def assign_images_to_question(
    qnum: int,
    y_start: float,
    y_end: float,
    page_imgs: list[dict],
    page_dict: dict,
) -> tuple[str | None, dict[str, str]]:
    region_imgs = [
        im for im in page_imgs
        if y_start - 10 <= im["y"] < y_end - 5
    ]
    if not region_imgs:
        return None, {}

    anchors = get_option_anchors(page_dict, y_start, y_end)
    option_imgs: dict[str, str] = {}
    question_img = None

    if anchors:
        letters = sorted(anchors.keys())
        for i, letter in enumerate(letters):
            ay = anchors[letter]
            next_y = anchors[letters[i + 1]] if i + 1 < len(letters) else y_end
            matched = [
                im for im in region_imgs
                if ay - 15 <= im["y"] < next_y - 5
            ]
            if matched:
                option_imgs[letter] = matched[0]

        q_candidates = [im for im in region_imgs if im["y"] < min(anchors.values()) - 5]
        if q_candidates:
            question_img = q_candidates[0]
        elif len(region_imgs) > len(option_imgs):
            used = set(id(v) for v in option_imgs.values())
            for im in region_imgs:
                if id(im) not in used:
                    question_img = im
                    break
    else:
        if len(region_imgs) == 1:
            question_img = region_imgs[0]
        elif len(region_imgs) >= 4:
            question_img = region_imgs[0]
            for i, letter in enumerate(["a", "b", "c", "d"]):
                if i + 1 < len(region_imgs):
                    option_imgs[letter] = region_imgs[i + 1]
        else:
            question_img = region_imgs[0]

    return question_img, option_imgs


def save_pix(pix: fitz.Pixmap, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    pix.save(str(dest))


def build_page_index(pdf: fitz.Document) -> dict[int, list[int]]:
    """Map question number -> list of page indices where it appears."""
    q_pages: dict[int, list[int]] = {}
    for pno in range(pdf.page_count):
        text = pdf[pno].get_text()
        for m in re.finditer(r"(?:^|\n)(\d{1,3})\.\s", text):
            q = int(m.group(1))
            if 1 <= q <= 100:
                q_pages.setdefault(q, []).append(pno)
    return q_pages


def build_question_regions(pdf: fitz.Document) -> dict[int, list[tuple[int, float, float]]]:
    """
    Map question number -> list of (page_no, y_start, y_end) regions.
    Handles questions spanning two pages.
    """
    events: list[tuple[int, float, int]] = []
    for pno in range(pdf.page_count):
        page = pdf[pno]
        starts = parse_question_starts(get_page_blocks(page))
        for qnum, y, _ in starts:
            events.append((qnum, y, pno))

    events.sort(key=lambda x: (x[2], x[1]))
    regions: dict[int, list[tuple[int, float, float]]] = {}

    for i, (qnum, y_start, pno) in enumerate(events):
        page_h = pdf[pno].rect.height
        if i + 1 < len(events):
            next_q, next_y, next_p = events[i + 1]
            if next_p == pno:
                y_end = next_y
                regions.setdefault(qnum, []).append((pno, y_start, y_end))
            else:
                regions.setdefault(qnum, []).append((pno, y_start, page_h - 20))
                if next_p > pno:
                    regions.setdefault(qnum, []).append((next_p, 0, next_y))
        else:
            regions.setdefault(qnum, []).append((pno, y_start, page_h - 20))

    return regions


def is_footer_image(bbox: tuple, page_height: float) -> bool:
    return bbox[1] > page_height - 90 and bbox[3] - bbox[1] > 40


def is_header_logo(bbox: tuple) -> bool:
    return bbox[1] < 50 and bbox[2] - bbox[0] < 100


def extract_paper_images(pdf_path: Path, paper_id: str, questions: list[dict]) -> int:
    pdf = fitz.open(pdf_path)
    out_dir = IMG_DIR / paper_id
    q_regions = build_question_regions(pdf)
    updated = 0

    target_qs = [q for q in questions if needs_images(q) or any(is_image_option(v) for v in q.get("options", {}).values())]

    for q in target_qs:
        qnum = q["id"]
        regions = q_regions.get(qnum, [])
        if not regions:
            continue

        all_imgs: list[dict] = []
        all_anchors: dict[str, float] = {}

        for pno, y_start, y_end in regions:
            page = pdf[pno]
            page_dict = get_page_blocks(page)
            page_imgs = extract_block_images(page, page_dict)
            for im in page_imgs:
                bbox = im["bbox"]
                if is_header_logo(bbox) or is_footer_image(bbox, page.rect.height):
                    continue
                if y_start - 15 <= im["y"] < y_end - 5:
                    all_imgs.append(im)
            anchors = get_option_anchors(page_dict, y_start, y_end)
            for letter, y in anchors.items():
                if letter not in all_anchors:
                    all_anchors[letter] = y

        if not all_imgs:
            continue

        all_imgs.sort(key=lambda x: x["y"])
        q_img, opt_imgs = assign_images_to_question(
            qnum, regions[0][1], regions[-1][2], all_imgs,
            {"blocks": []},
        )

        if all_anchors:
            letters = sorted(all_anchors.keys())
            opt_imgs = {}
            for i, letter in enumerate(letters):
                ay = all_anchors[letter]
                next_y = all_anchors[letters[i + 1]] if i + 1 < len(letters) else regions[-1][2] + 500
                matched = [im for im in all_imgs if ay - 20 <= im["y"] < next_y - 8]
                if matched:
                    opt_imgs[letter] = min(matched, key=lambda x: abs(x["y"] - ay))

            q_candidates = [im for im in all_imgs if im["y"] < min(all_anchors.values()) - 10]
            if q_candidates:
                q_img = max(q_candidates, key=lambda x: (x["pix"].width * x["pix"].height))

        rel_base = f"img/papers/{paper_id}"

        if q_img:
            fname = f"q{qnum}_question.png"
            save_pix(q_img["pix"], out_dir / fname)
            q["question_image"] = f"{rel_base}/{fname}"
            updated += 1

        opt_paths: dict[str, str] = {}
        for letter, im in opt_imgs.items():
            fname = f"q{qnum}_opt_{letter}.png"
            save_pix(im["pix"], out_dir / fname)
            opt_paths[letter] = f"{rel_base}/{fname}"

        if opt_paths:
            q["option_images"] = {**q.get("option_images", {}), **opt_paths}
            for letter, path in opt_paths.items():
                if is_image_option(q.get("options", {}).get(letter, "")):
                    q["options"][letter] = path
            updated += 1

    pdf.close()
    return updated


def format_question_text(text: str) -> str:
    """Insert line breaks for statements, conclusions, comprehension."""
    if not text:
        return text

    t = text.strip()
    t = re.sub(r"\s+", " ", t)

    t = re.sub(r"\s+(Statements:)", r"\n\n\1\n", t, flags=re.I)
    t = re.sub(r"\s+(Conclusions:)", r"\n\n\1\n", t, flags=re.I)

    if "Statements:" in t:
        pre, rest = t.split("Statements:", 1)
        if "Conclusions:" in rest:
            stmts, concls = rest.split("Conclusions:", 1)
            stmts = re.sub(r"\.\s+(Some|All|No)\s", r".\n\1 ", stmts)
            concls = re.sub(r"\s*(I{1,3}|IV)\.\s+", r"\n\1. ", concls.strip())
            t = pre + "Statements:\n" + stmts.strip() + "\n\nConclusions:\n" + concls.strip()
        else:
            rest = re.sub(r"\.\s+(Some|All|No)\s", r".\n\1 ", rest)
            t = pre + "Statements:\n" + rest.strip()

    t = re.sub(
        r"\b(Conclusion\s*\([IVX]+\))\s*:?\s*",
        r"\n\1: ",
        t,
        flags=re.I,
    )

    t = re.sub(r"\s+(Comprehension:)", r"\n\n\1\n", t, flags=re.I)
    t = re.sub(r"\s+(Passage:)", r"\n\n\1\n", t, flags=re.I)
    t = re.sub(
        r"\s+Select the most appropriate option to fill in blank number (\d+)",
        r"\n\nSelect the most appropriate option to fill in blank number \1",
        t,
        flags=re.I,
    )

    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def apply_formatting(questions: list[dict]) -> None:
    for q in questions:
        q["text"] = format_question_text(q.get("text", ""))
        q["text_html"] = text_to_html(q["text"])


def text_to_html(text: str) -> str:
    import html
    lines = text.split("\n")
    parts = []
    for line in lines:
        line = line.strip()
        if not line:
            parts.append("<br>")
            continue
        if re.match(r"^(Statements:|Conclusions:|Comprehension:|Passage:)", line, re.I):
            parts.append(f'<strong>{html.escape(line)}</strong>')
        elif re.match(r"^Conclusion\s*\(", line, re.I):
            parts.append(f'<strong>{html.escape(line)}</strong>')
        else:
            parts.append(html.escape(line))
    return "<br>".join(parts)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--paper-id", default="")
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--format-only", action="store_true")
    args = parser.parse_args()

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8")) if MANIFEST_PATH.exists() else {"papers": []}
    manifest_map = {p["id"]: p for p in manifest.get("papers", [])}

    json_files = sorted(DATA_DIR.glob("*.json"))
    if args.paper_id:
        json_files = [DATA_DIR / f"{args.paper_id}.json"]

    total = 0
    for jpath in json_files:
        if not jpath.exists():
            continue
        data = json.loads(jpath.read_text(encoding="utf-8"))
        paper_id = data["id"]
        questions = data.get("questions", [])
        if len(questions) < 50:
            continue

        apply_formatting(questions)
        print(f"{paper_id}: formatted text")

        if args.format_only:
            jpath.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
            continue

        entry = manifest_map.get(paper_id, {})
        pdf_path = None
        if args.download or entry:
            pdf_path = download_pdf(entry) if entry else None
        if not pdf_path:
            local = PAPERS_DIR / entry.get("year", "") / f"{entry.get('date','')}_shift-{entry.get('shift','')}_english.pdf"
            if local.exists():
                pdf_path = local

        if not pdf_path or not pdf_path.exists():
            print(f"  Skipping images (no PDF)")
            jpath.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
            continue

        n = extract_paper_images(pdf_path, paper_id, questions)
        print(f"  Extracted images for {n} question fields")
        data["questions"] = questions
        jpath.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        total += n
        time.sleep(0.2)

    print(f"Done. {total} image fields updated.")


if __name__ == "__main__":
    main()
