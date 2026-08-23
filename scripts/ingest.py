from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.data.ingest import ingest  # noqa: E402


if __name__ == "__main__":
    print(f"Loaded dataset snapshot: {ingest()}")

