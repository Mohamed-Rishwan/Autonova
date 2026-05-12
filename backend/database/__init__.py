"""
Database package — SQLite persistence for AUTONOVA jobs.

db.py  — low-level SQLite CRUD (stdlib sqlite3, no extra dependencies)

Jobs are stored as JSON blobs so the full Pydantic model is preserved
without requiring schema migrations when the model changes.

To switch to PostgreSQL:
  1. Install psycopg2-binary
  2. Replace database/db.py with a SQLAlchemy implementation
  3. Update DATABASE_URL in .env: postgresql+psycopg2://user:pass@host/db
"""
