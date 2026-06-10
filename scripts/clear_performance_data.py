"""Clear all performance data (SQLite + JSON backup files)."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.database import reset_all_data

if __name__ == "__main__":
    result = reset_all_data()
    print("Cleared:", result)
