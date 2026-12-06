"""Reset and restore the synthetic OFI-AIP demo."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.db.session import Base, engine, SessionLocal
from app.main import seed_demo_data


def main() -> None:
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_demo_data(db)
        print("Synthetic demo reset complete.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
