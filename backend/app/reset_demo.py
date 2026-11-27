r"""Reset the demo database: drop every table, recreate it and load PROJECT ALPHA.

Run from the backend/ folder (it works while the server is running, too):
    .\.venv\Scripts\python.exe -m app.reset_demo

Use it after the database structure changes, or to start the demo fresh.
All jobs, approvals, logs AND uploaded files are deleted.
"""
import shutil

from app.database import Base, SessionLocal, engine, init_db
from app.services.documents import UPLOAD_DIR
from app.seed import seed_demo_data


def main() -> None:
    from app import models  # noqa: F401  (registers tables)

    Base.metadata.drop_all(bind=engine)
    if UPLOAD_DIR.exists():  # files belong to the rows we just dropped
        shutil.rmtree(UPLOAD_DIR)
    init_db()
    with SessionLocal() as db:
        seed_demo_data(db)
    print("Demo database reset: PROJECT ALPHA loaded, no jobs.")


if __name__ == "__main__":
    main()
