"""Explicit, repeatable seed entry point; run from backend with python scripts/seed.py."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.database import SessionLocal
from app.seed import seed_database

def main() -> None:
    with SessionLocal() as db:
        seed_database(db)

if __name__ == "__main__":
    main()
