"""
Scrape SSC CGL Tier-1 PYQ PDFs from prepp.in and adda247.
Saves PDFs to question_papers/{year}/ and updates manifest.
Run: python scripts/scrape_papers.py [--years 2022,2023,2024] [--selenium]
"""

from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
PAPERS_DIR = ROOT / "question_papers"
MANIFEST_PATH = ROOT / "data" / "papers_manifest.json"

PREPP_PAGES = {
    "2024": "https://prepp.in/ssc-cgl-exam/question-paper-2024",
    "2023": "https://prepp.in/ssc-cgl-exam/question-paper-2023",
    "2022": "https://prepp.in/ssc-cgl-exam/question-paper-2022",
    "2021": "https://prepp.in/ssc-cgl-exam/question-paper-2021",
    "2020": "https://prepp.in/ssc-cgl-exam/question-paper-2020",
    "2019": "https://prepp.in/ssc-cgl-exam/question-paper-2019",
}

ADDA247_URL = "https://www.adda247.com/jobs/ssc-cgl-previous-year-question-paper/"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


def slugify(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_]+", "-", text)
    return re.sub(r"-+", "-", text).strip("-")


def parse_prepp_row(label: str, year: str) -> dict | None:
    """Extract date, shift, language from prepp.in link label."""
    if "tier 2" in label.lower() or "tier-2" in label.lower():
        return None
    if "tier 1" not in label.lower() and "tier-1" not in label.lower() and "tier-i" not in label.lower():
        if "shift" not in label.lower():
            return None

    lang = "hindi" if "hindi" in label.lower() else "english"
    shift_m = re.search(r"shift\s*(\d+)", label, re.I)
    if not shift_m:
        return None
    shift = int(shift_m.group(1))

    date_m = re.search(
        r"(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s*(\d{1,2}),?\s*(\d{4})",
        label,
        re.I,
    )
    if date_m:
        month_map = {
            "jan": "01", "feb": "02", "mar": "03", "apr": "04",
            "may": "05", "jun": "06", "jul": "07", "aug": "08",
            "sep": "09", "sept": "09", "oct": "10", "nov": "11", "dec": "12",
        }
        mon = month_map.get(date_m.group(1).lower()[:4].rstrip("."), "01")
        if mon == "01" and date_m.group(1).lower().startswith("sept"):
            mon = "09"
        day = date_m.group(2).zfill(2)
        date = f"{date_m.group(3)}-{mon}-{day}"
    else:
        date = f"{year}-unknown"

    paper_id = f"{year}_{date}_shift-{shift}_{lang}"
    return {
        "id": paper_id,
        "year": year,
        "date": date,
        "shift": shift,
        "language": lang,
        "label": label.strip(),
    }


def fetch_prepp_pdfs(session: requests.Session, year: str) -> list[dict]:
    url = PREPP_PAGES.get(year)
    if not url:
        return []

    print(f"  Fetching prepp.in {year}...")
    try:
        resp = session.get(url, headers=HEADERS, timeout=60)
        resp.raise_for_status()
    except requests.RequestException as exc:
        print(f"    Failed: {exc}")
        return []

    soup = BeautifulSoup(resp.text, "html.parser")
    entries: list[dict] = []

    for a in soup.find_all("a", href=True):
        href = a["href"]
        text = (a.get_text() or "").strip()
        parent_text = ""
        parent = a.find_parent("tr")
        if parent:
            parent_text = parent.get_text(" ", strip=True)

        label = parent_text if len(parent_text) > len(text) else text
        if "download pdf" not in text.lower() and ".pdf" not in href.lower():
            continue
        if "tier 2" in label.lower():
            continue

        meta = parse_prepp_row(label, year)
        if not meta:
            continue

        pdf_url = href if href.startswith("http") else urljoin(url, href)
        if not pdf_url.lower().endswith(".pdf") and "cdn-images.prepp.in" not in pdf_url:
            continue

        meta["pdf_url"] = pdf_url
        meta["source"] = "prepp.in"
        entries.append(meta)

    # Deduplicate by id, prefer English
    by_id: dict[str, dict] = {}
    for e in entries:
        key = f"{e['year']}_{e['date']}_shift-{e['shift']}"
        if key not in by_id or e["language"] == "english":
            by_id[key] = e

    return list(by_id.values())


def fetch_adda247_with_selenium() -> list[dict]:
    """Use Selenium for adda247 JS-rendered download links."""
    try:
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.chrome.service import Service
        from selenium.webdriver.common.by import By
        from webdriver_manager.chrome import ChromeDriverManager
    except ImportError:
        print("  Selenium not available, skipping adda247")
        return []

    print("  Fetching adda247 with Selenium...")
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument(f"user-agent={HEADERS['User-Agent']}")

    driver = webdriver.Chrome(
        service=Service(ChromeDriverManager().install()),
        options=options,
    )
    entries: list[dict] = []

    try:
        driver.get(ADDA247_URL)
        time.sleep(5)
        links = driver.find_elements(By.TAG_NAME, "a")
        for link in links:
            href = link.get_attribute("href") or ""
            text = link.text or ""
            if not href or ".pdf" not in href.lower():
                continue
            if "cgl" not in text.lower() and "cgl" not in href.lower():
                parent = link.find_element(By.XPATH, "./ancestor::tr") if True else None
            row_text = text
            try:
                row = link.find_element(By.XPATH, "./ancestor::tr")
                row_text = row.text
            except Exception:
                pass

            year_m = re.search(r"20(1[89]|2[0-5])", row_text + " " + href)
            shift_m = re.search(r"shift\s*(\d+)", row_text, re.I)
            if not year_m or not shift_m:
                continue

            year = year_m.group(0)
            shift = int(shift_m.group(1))
            date = f"{year}-unknown"
            paper_id = f"{year}_{date}_shift-{shift}_english"
            entries.append({
                "id": paper_id,
                "year": year,
                "date": date,
                "shift": shift,
                "language": "english",
                "label": row_text[:120],
                "pdf_url": href,
                "source": "adda247",
            })
    finally:
        driver.quit()

    return entries


def download_pdf(session: requests.Session, entry: dict, dest: Path) -> bool:
    if dest.exists() and dest.stat().st_size > 5000:
        print(f"    Exists: {dest.name}")
        return True

    url = entry["pdf_url"]
    try:
        resp = session.get(url, headers=HEADERS, timeout=120, stream=True)
        resp.raise_for_status()
        dest.parent.mkdir(parents=True, exist_ok=True)
        with open(dest, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)
        print(f"    Downloaded: {dest.name} ({dest.stat().st_size // 1024} KB)")
        return True
    except requests.RequestException as exc:
        print(f"    Failed {dest.name}: {exc}")
        return False


def load_manifest() -> dict:
    if MANIFEST_PATH.exists():
        return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    return {"papers": [], "last_updated": None}


def save_manifest(manifest: dict) -> None:
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    manifest["last_updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Download SSC CGL PYQ PDFs")
    parser.add_argument("--years", default="2019,2020,2021,2022,2023,2024", help="Comma-separated years")
    parser.add_argument("--selenium", action="store_true", help="Also scrape adda247 via Selenium")
    parser.add_argument("--limit", type=int, default=0, help="Max PDFs to download (0=all)")
    args = parser.parse_args()

    years = [y.strip() for y in args.years.split(",")]
    session = requests.Session()
    manifest = load_manifest()
    existing_ids = {p["id"] for p in manifest.get("papers", [])}
    all_entries: list[dict] = list(manifest.get("papers", []))

    for year in years:
        entries = fetch_prepp_pdfs(session, year)
        for e in entries:
            if e["id"] not in existing_ids:
                all_entries.append(e)
                existing_ids.add(e["id"])

    if args.selenium:
        for e in fetch_adda247_with_selenium():
            if e["id"] not in existing_ids:
                all_entries.append(e)
                existing_ids.add(e["id"])

    downloaded = 0
    for entry in all_entries:
        if args.limit and downloaded >= args.limit:
            break
        year = entry["year"]
        fname = f"{entry['date']}_shift-{entry['shift']}_{entry['language']}.pdf"
        dest = PAPERS_DIR / year / fname
        entry["local_path"] = str(dest.relative_to(ROOT)).replace("\\", "/")
        if download_pdf(session, entry, dest):
            downloaded += 1
        time.sleep(0.3)

    manifest["papers"] = all_entries
    save_manifest(manifest)
    print(f"\nDone. {len(all_entries)} papers in manifest, {downloaded} downloaded this run.")
    print(f"Manifest: {MANIFEST_PATH}")


if __name__ == "__main__":
    main()
