"""Import performance export JSON into data/performance_records/."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.performance_backup import RECORDS_DIR, REGISTRY_FILE, record_path


def import_file(export_path: Path) -> int:
    data = json.loads(export_path.read_text(encoding="utf-8"))
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    n = 0
    for attempt in data.get("attempts", []):
        name = attempt.get("candidate_name", "")
        pid = attempt.get("paper_id", "")
        if not name or not pid:
            continue
        record_path(name, pid).write_text(
            json.dumps(attempt, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        n += 1
    if data.get("candidates"):
        REGISTRY_FILE.write_text(
            json.dumps(data["candidates"], indent=2, ensure_ascii=False), encoding="utf-8"
        )
    return n


if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("export.json")
    print(f"Imported {import_file(path)} attempts")
