"""Verify Supabase PostgreSQL connectivity, create tables, and seed VVCE AIML data."""

from sqlalchemy import text

from app.config import get_settings
from app.database import SessionLocal, engine, init_db
from app.models import Subject, User
from app.seed import seed_database


def main() -> None:
    settings = get_settings()
    if settings.is_sqlite:
        raise SystemExit(
            "DATABASE_URL is still pointing to SQLite. Set DATABASE_URL in .env to your Supabase Postgres URI first."
        )

    with engine.connect() as conn:
        version = conn.execute(text("SELECT version()")).scalar_one()
        print("Connected to PostgreSQL:", version)

    init_db()
    db = SessionLocal()
    try:
        seed_database(db)
        users = db.query(User).count()
        subjects = db.query(Subject).count()
        print(f"Supabase schema & seed verified: {users} users, {subjects} subjects.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
