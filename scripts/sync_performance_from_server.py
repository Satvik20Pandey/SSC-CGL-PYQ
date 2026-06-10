"""
Pull performance data from live Render site into local SQLite + JSON backup files.

Usage:
  python scripts/sync_performance_from_server.py --url https://your-app.onrender.com --key YOUR_ADMIN_SECRET

Set ADMIN_SECRET on Render to match --key (default: ssc-pyq-admin-2024).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.database import init_db, restore_from_backup_files
from app.performance_backup import RECORDS_DIR, REGISTRY_FILE, record_path

HEADERS = {"User-Agent": "SSC-PYQ-Sync/1.0"}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True, help="Live site base URL")
    parser.add_argument("--key", default="ssc-pyq-admin-2024", help="ADMIN_SECRET value")
    args = parser.parse_args()

    base = args.url.rstrip("/")
    resp = requests.get(
        f"{base}/api/admin/export",
        headers={**HEADERS, "X-Admin-Key": args.key},
        timeout=60,
    )
    resp.raise_for_status()
    data = resp.json()

    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    for attempt in data.get("attempts", []):
        name = attempt.get("candidate_name", "")
        pid = attempt.get("paper_id", "")
        if not name or not pid:
            continue
        path = record_path(name, pid)
        path.write_text(json.dumps(attempt, indent=2, ensure_ascii=False), encoding="utf-8")

    if data.get("candidates"):
        REGISTRY_FILE.write_text(
            json.dumps(data["candidates"], indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    init_db()
    n = restore_from_backup_files()
    print(f"Synced {len(data.get('attempts', []))} attempts, restored {n} into local DB.")
    print(f"Records saved to {RECORDS_DIR}")


if __name__ == "__main__":
    main()
