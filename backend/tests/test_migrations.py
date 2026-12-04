"""Migration and demo-seed smoke test without a running PostgreSQL service."""
import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[2]


def test_alembic_upgrade_seed_idempotent(tmp_path):
    database = tmp_path / "migration_test.sqlite"
    url = f"sqlite:///{database.as_posix()}"
    env = {**os.environ, "DATABASE_URL": url, "PYTHONPATH": str(ROOT / "backend")}
    for command in [
        [sys.executable, "-m", "alembic", "-c", "backend/alembic.ini", "upgrade", "head"],
        [sys.executable, "-m", "app.db.seed"],
        [sys.executable, "-m", "app.db.seed"],
    ]:
        proc = subprocess.run(command, env=env, cwd=ROOT, capture_output=True, text=True, timeout=30)
        assert proc.returncode == 0, f"Command failed: {command}\n{proc.stdout}\n{proc.stderr}"
    with create_engine(url).connect() as db:
        assert db.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0003_reviews"
        assert db.execute(text("SELECT COUNT(*) FROM properties")).scalar() == 1
        assert db.execute(text("SELECT COUNT(*) FROM rental_comparables")).scalar() == 4

        assert db.execute(text("SELECT COUNT(*) FROM investment_reviews")).scalar() == 0
