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

ENGLISH_HIGHLIGHT_PATTERNS = [
    re.compile(r"ANTONYM of the (?:underlined word|given word|word)", re.I),
    re.compile(r"SYNONYM of the (?:underlined word|given word|bold word|bracketed word)", re.I),
    re.compile(r"(?:ANTONYM|SYNONYM) of the given word", re.I),
    re.compile(r"substitute the underlined", re.I),
    re.compile(r"replace the underlined", re.I),
    re.compile(r"underlined word segment", re.I),
    re.compile(r"underlined word in the", re.I),
    re.compile(r"meaning of the underlined", re.I),
    re.compile(r"spelling of the underlined", re.I),
    re.compile(r"appropriate adverb for the underlined", re.I),
    re.compile(r"one-word substitute", re.I),
]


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


def needs_formula_image(question: dict) -> bool:
    return bool(re.search(r"=\s*,|=\s*$|secθ|cosθ|tanθ|sinθ\s*=", question.get("text", ""), re.I))


def needs_option_extraction(question: dict) -> bool:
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
    Handles questions spanning two pages. Skips answer-key duplicate question numbers.
    """
    events: list[tuple[int, float, int]] = []
    seen_q: set[int] = set()
    for pno in range(pdf.page_count):
        page = pdf[pno]
        starts = parse_question_starts(get_page_blocks(page))
        for qnum, y, _ in starts:
            if qnum in seen_q:
                continue
            seen_q.add(qnum)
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


def extract_option_clips(
    page: fitz.Page,
    anchors: dict[str, float],
    y_end: float,
    qnum: int,
    paper_id: str,
    out_dir: Path,
    rel_base: str,
) -> dict[str, str]:
    """Render option areas as images (for math fractions / formula options)."""
    if not anchors:
        return {}

    paths: dict[str, str] = {}
    page_w = page.rect.width
    left = max(40, page_w * 0.08)
    right = page_w - 40
    letters = sorted(anchors.keys())

    for i, letter in enumerate(letters):
        ay = anchors[letter]
        if i + 1 < len(letters):
            next_y = anchors[letters[i + 1]] - 4
        else:
            next_y = min(ay + 42, y_end - 4)

        height = next_y - ay
        if height < 12:
            next_y = min(ay + 38, y_end - 4)

        clip = fitz.Rect(left, ay - 1, right, next_y - 2)
        try:
            pix = page.get_pixmap(clip=clip, dpi=150)
        except Exception:
            continue
        if pix.width < 25 or pix.height < 10:
            continue
        # Skip mostly-blank clips
        if pix.width * pix.height > 0 and pix.height < 14:
            continue

        fname = f"q{qnum}_opt_{letter}.png"
        save_pix(pix, out_dir / fname)
        paths[letter] = f"{rel_base}/{fname}"

    return paths


def extract_paper_images(pdf_path: Path, paper_id: str, questions: list[dict]) -> int:
    pdf = fitz.open(pdf_path)
    out_dir = IMG_DIR / paper_id
    q_regions = build_question_regions(pdf)
    updated = 0

    target_qs = [
        q for q in questions
        if needs_images(q)
        or needs_option_extraction(q)
        or needs_formula_image(q)
    ]

    for q in target_qs:
        qnum = q["id"]
        regions = q_regions.get(qnum, [])
        if not regions:
            continue

        all_imgs: list[dict] = []
        all_anchors: dict[str, float] = {}

        anchor_pages: dict[str, tuple[int, float, float]] = {}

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
                    anchor_pages[letter] = (pno, y_start, y_end)

        has_image_options = needs_option_extraction(q)
        if not all_imgs and not (has_image_options and all_anchors) and not needs_formula_image(q):
            continue

        q_img = None
        opt_imgs: dict[str, dict] = {}

        if all_imgs:
            all_imgs.sort(key=lambda x: x["y"])
            q_img, opt_imgs = assign_images_to_question(
                qnum, regions[0][1], regions[-1][2], all_imgs,
                {"blocks": []},
            )

        if all_anchors:
            if has_image_options:
                letters = sorted(all_anchors.keys())
                opt_imgs = {}
                for i, letter in enumerate(letters):
                    ay = all_anchors[letter]
                    next_y = all_anchors[letters[i + 1]] if i + 1 < len(letters) else regions[-1][2] + 500
                    matched = [im for im in all_imgs if ay - 20 <= im["y"] < next_y - 8]
                    if matched:
                        opt_imgs[letter] = min(matched, key=lambda x: abs(x["y"] - ay))
            elif all_imgs:
                opt_imgs = {}
                q_candidates = [im for im in all_imgs if im["y"] < min(all_anchors.values()) - 8]
                if q_candidates:
                    q_img = max(q_candidates, key=lambda x: (x["pix"].width * x["pix"].height))
                elif needs_images(q):
                    q_img = max(all_imgs, key=lambda x: (x["pix"].width * x["pix"].height))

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

        # Clip-render options (math/fraction formulas not stored as image blocks)
        if has_image_options and all_anchors:
            main_pno, y0, y1 = regions[0]
            page = pdf[main_pno]
            page_anchors = {k: v for k, v in all_anchors.items() if k in anchor_pages and anchor_pages[k][0] == main_pno}
            if not page_anchors:
                for pno, ys, ye in regions:
                    pd = get_page_blocks(pdf[pno])
                    pa = get_option_anchors(pd, ys, ye)
                    if len(pa) >= 2:
                        page = pdf[pno]
                        page_anchors = pa
                        y1 = ye
                        break
            clip_paths = extract_option_clips(page, page_anchors or all_anchors, y1, qnum, paper_id, out_dir, rel_base)
            for letter, path in clip_paths.items():
                if letter not in opt_paths:
                    opt_paths[letter] = path

        if opt_paths and has_image_options:
            q["option_images"] = {**q.get("option_images", {}), **opt_paths}
            for letter, path in opt_paths.items():
                q["options"][letter] = path
            updated += 1
        elif not has_image_options and q.get("option_images"):
            q.pop("option_images", None)

        if not q.get("question_image") and needs_images(q) and all_imgs:
            candidates = sorted(all_imgs, key=lambda x: x["pix"].width * x["pix"].height, reverse=True)
            if candidates:
                best = candidates[0]
                fname = f"q{qnum}_question.png"
                save_pix(best["pix"], out_dir / fname)
                q["question_image"] = f"{rel_base}/{fname}"
                updated += 1

        # Incomplete math (e.g. secθ = ,) — clip formula line from PDF
        if needs_formula_image(q) and not q.get("question_image"):
            pno, ys, ye = regions[0]
            page = pdf[pno]
            pd = get_page_blocks(page)
            clip_rect = None
            for block in pd.get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    line_text = "".join(s["text"] for s in line.get("spans", []))
                    if ys - 5 <= line["bbox"][1] < (min(all_anchors.values()) if all_anchors else ye):
                        if re.search(r"sec|cos|tan|sin|θ|=", line_text, re.I):
                            bbox = line["bbox"]
                            clip_rect = fitz.Rect(
                                max(30, bbox[0] - 5),
                                bbox[1] - 2,
                                min(page.rect.width - 30, bbox[2] + 80),
                                bbox[3] + 8,
                            )
            if clip_rect and clip_rect.height > 8:
                try:
                    pix = page.get_pixmap(clip=clip_rect, dpi=180)
                    if pix.height > 10:
                        fname = f"q{qnum}_question.png"
                        save_pix(pix, out_dir / fname)
                        q["question_image"] = f"{rel_base}/{fname}"
                        updated += 1
                except Exception:
                    pass

    pdf.close()
    return updated


def parse_table_headers(header_text: str, ncols: int) -> list[str]:
    hdr = header_text.strip()
    if "gm/day" in hdr:
        parts = re.findall(r"Year|[A-Za-z]+ gm/day", hdr)
        if len(parts) == ncols:
            return parts
    if re.search(r"College|School|Store|Subject|Marks", hdr, re.I):
        tokens = hdr.split()
        if tokens and tokens[0].lower() in ("year", "years", "store", "school", "subject", "marks"):
            if ncols == 2:
                return [tokens[0], " ".join(tokens[1:])]
            mid = max(1, len(tokens) // ncols)
            return [" ".join(tokens[i : i + mid]) for i in range(0, len(tokens), mid)][:ncols]
    words = hdr.split()
    if words and words[0].lower() in ("year", "years"):
        rest = " ".join(words[1:])
        chunks = re.split(r"\s{2,}|\t", rest)
        if len(chunks) + 1 == ncols:
            return [words[0]] + [c.strip() for c in chunks if c.strip()]
    return ["Col " + str(i + 1) for i in range(ncols)]


def extract_year_table_rows(text: str) -> tuple[list[list[str]], int, int]:
    """Parse year-keyed table rows; returns (rows, first_year_pos, data_end_pos)."""
    year_matches = list(re.finditer(r"\b((?:19|20)\d{2})\b", text))
    if len(year_matches) < 2:
        return [], 0, 0

    rows: list[list[str]] = []
    data_end = 0
    for i, ym in enumerate(year_matches):
        year = ym.group(1)
        chunk_start = ym.end()
        chunk_end = year_matches[i + 1].start() if i + 1 < len(year_matches) else len(text)
        chunk = text[chunk_start:chunk_end]
        nums = re.findall(r"[\d,]+(?:\.[\d]+)?%?", chunk)
        if nums:
            rows.append([year] + nums)
            data_end = chunk_start + len(" ".join(nums))

    if len(rows) < 2:
        return [], 0, 0

    lengths = [len(r) for r in rows]
    target = max(set(lengths), key=lengths.count)
    rows = [r[:target] + [""] * (target - len(r)) for r in rows if len(r) >= target - 1]
    rows = [r for r in rows if len(r) == target]

    return rows, year_matches[0].start(), data_end


def format_table_html(text: str) -> str | None:
    """Convert inline table data to an HTML table."""
    import html as hm

    if "table" not in text.lower() and not re.search(r"\b(19|20)\d{2}\s+[\d,]", text):
        return None

    rows, first_pos, last_end = extract_year_table_rows(text)
    if len(rows) < 2:
        return None

    preamble = text[:first_pos].strip()
    tail = text[last_end:].strip()
    tail = re.sub(r"^[\d\s]+", "", tail).strip()

    ncols = len(rows[0])
    hdr_m = re.search(
        r"(Year\s+(?:[A-Za-z]+(?:\s+gm/day)?\s*)+|Years\s+.+|Store\s+.+|Subject\s+.+|Marks\s+.+)",
        preamble,
        re.I,
    )
    if hdr_m:
        headers = parse_table_headers(hdr_m.group(1), ncols)
        preamble = preamble[: hdr_m.start()].strip()
    else:
        header_zone = text[max(0, first_pos - 180):first_pos]
        hdr_m2 = re.search(
            r"((?:Year|Years|Store|School|Subject|Marks|College)\s+.+)",
            header_zone,
            re.I,
        )
        headers = parse_table_headers(hdr_m2.group(1) if hdr_m2 else "Year", ncols)
    while len(headers) < ncols:
        headers.append(f"Col {len(headers) + 1}")
    headers = headers[:ncols]

    out = hm.escape(preamble).replace("\n", "<br>")
    out += '<table class="question-table"><thead><tr>'
    for h in headers:
        out += f"<th>{hm.escape(h)}</th>"
    out += "</tr></thead><tbody>"
    for row in rows:
        out += "<tr>"
        for cell in row[:ncols]:
            out += f"<td>{hm.escape(cell)}</td>"
        out += "</tr>"
    out += "</tbody></table>"
    if tail:
        out += "<br>" + hm.escape(tail)
    return out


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

    if "jumbled order" in t.lower():
        t = re.sub(r"\s+([A-D])\.\s+", r"\n\1. ", t)
        t = re.sub(r"(paragraph\.)\s*([A-D]\.)", r"\1\n\n\2", t, flags=re.I)
        t = re.sub(r"\s+([P-S])\)\s+", r"\n\1) ", t)

    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def strip_answer_key_leak(text: str) -> str:
    """Remove answer-key text accidentally merged into question body."""
    if not text:
        return text
    text = re.sub(r"\s+Answer:\s*[a-d]\s+Explanation:.*", "", text, flags=re.I | re.DOTALL)
    text = re.sub(r"\s+Explanation:.*", "", text, flags=re.I | re.DOTALL)
    return text.strip()


def target_word_from_explanation(explanation: str, text: str) -> str | None:
    if not explanation:
        return None
    for pat in (
        r'underlined word ["\']([^"\']+)["\']',
        r'underlined (?:word|segment) ["\']([^"\']+)["\']',
        r'given word ["\']([^"\']+)["\']',
        r'word ["\']([^"\']+)["\'] means',
    ):
        m = re.search(pat, explanation, re.I)
        if m:
            return m.group(1)
    m = re.search(r"meaning of (\w+)", explanation, re.I)
    if m and m.group(1).lower() in text.lower():
        return m.group(1)
    return None


def apply_vocabulary_highlights(text: str, explanation: str = "") -> str:
    """Bold+underline target words in English vocabulary questions."""
    import html as html_mod

    text = strip_answer_key_leak(text)
    if not text or not any(p.search(text) for p in ENGLISH_HIGHLIGHT_PATTERNS):
        return text

    highlighted = text
    target = target_word_from_explanation(explanation, text)

    if target and target in highlighted:
        highlighted = re.sub(
            re.escape(target),
            f"<strong><u>{html_mod.escape(target)}</u></strong>",
            highlighted,
            count=1,
            flags=re.I,
        )

    m = re.search(r'\b([A-Z][a-zA-Z]+)\s+["\u201c]', text)
    if m and "<u>" not in highlighted:
        w = m.group(1)
        highlighted = highlighted.replace(w, f"<strong><u>{html_mod.escape(w)}</u></strong>", 1)

    if "underlined word" in text.lower() and "<u>" not in highlighted:
        sent_m = re.search(
            r"(?:following sentence\.?|given sentence\.?|in the (?:following|given) sentence\.?)\s*(.+)",
            text,
            re.I,
        )
        if sent_m:
            sentence = sent_m.group(1).strip()
            skip = {"the", "a", "an", "was", "were", "is", "are", "in", "of", "to", "and", "it", "he", "she", "they", "clear", "example"}
            words = re.findall(r"\b[A-Za-z]{4,}\b", sentence)
            for w in sorted(words, key=len, reverse=True):
                if w.lower() not in skip:
                    highlighted = highlighted.replace(
                        w,
                        f"<strong><u>{html_mod.escape(w)}</u></strong>",
                        1,
                    )
                    break

    for gm in re.finditer(
        r"(?:ANTONYM|SYNONYM) of the (?:given|bold) word\.?\s+([A-Za-z]+)",
        text,
        re.I,
    ):
        if "<u>" not in highlighted:
            w = gm.group(1)
            highlighted = highlighted.replace(
                w,
                f"<strong><u>{html_mod.escape(w)}</u></strong>",
                1,
            )
            break

    gm = re.search(r"given word\.?\s+([A-Z][a-zA-Z]+)\s", text, re.I)
    if gm and "<u>" not in highlighted:
        w = gm.group(1)
        highlighted = highlighted.replace(
            w,
            f"<strong><u>{html_mod.escape(w)}</u></strong>",
            1,
        )

    # Standalone target word before quoted sentence: Barren "Can you..."
    if "given word from the following sentence" in text.lower() and "<u>" not in highlighted:
        bm = re.search(
            r"following sentence\.?\s+([A-Z][a-zA-Z]+)\s+[\"']",
            text,
            re.I,
        )
        if bm:
            w = bm.group(1)
            highlighted = highlighted.replace(
                w,
                f"<strong><u>{html_mod.escape(w)}</u></strong>",
                1,
            )

    # Quoted target word: 'SINKS' or "fertile" or bracketed (word)
    if "<u>" not in highlighted:
        for qm in re.finditer(r"[\u2018\u2019'\"]([A-Za-z]+)[\u2018\u2019'\"]", text):
            w = qm.group(1)
            if len(w) >= 4:
                highlighted = highlighted.replace(
                    qm.group(0),
                    f"<strong><u>{html_mod.escape(w)}</u></strong>",
                    1,
                )
                break
        bm = re.search(r"\(([^)]+)\)", text)
        if bm and "<u>" not in highlighted and "bracketed" in text.lower():
            w = bm.group(1).strip()
            highlighted = highlighted.replace(
                f"({w})",
                f"(<strong><u>{html_mod.escape(w)}</u></strong>)",
                1,
            )

    return highlighted


def apply_formatting(questions: list[dict]) -> None:
    for q in questions:
        q["text"] = strip_answer_key_leak(format_question_text(q.get("text", "")))
        # Strip option garbage merged into question text
        q["text"] = re.sub(r"\s+a\.\s+b\.\s+c\.\s+d\.\s+.*$", "", q["text"], flags=re.I)
        q["text"] = re.sub(r"\s+a\.\s+%.*$", "", q["text"], flags=re.I)
        q["text"] = re.sub(r"\s+English Comprehension\s*$", "", q["text"], flags=re.I)
        q["text"] = re.sub(r"\s+b\.\s*[\d\u200b\s]+$", "", q["text"])
        q["text"] = re.sub(
            r"(Study the given table.*?)(Year\s+.+?)(\d{4})",
            r"\1\2\n\3",
            q["text"],
            count=1,
            flags=re.I,
        )

        table_html = format_table_html(q["text"])
        highlighted = apply_vocabulary_highlights(q["text"], q.get("explanation", ""))
        if table_html:
            q["text_html"] = table_html
        elif "<u>" in highlighted or "<strong>" in highlighted:
            q["text_html"] = highlighted.replace("\n", "<br>")
        else:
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
