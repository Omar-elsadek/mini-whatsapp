"""Run a quick account test against a temporary SQLite database."""

from pathlib import Path
from tempfile import TemporaryDirectory

from server.db import database as db


def main() -> None:
    original_path = db.DB_PATH
    with TemporaryDirectory() as folder:
        db.DB_PATH = Path(folder) / "test.sqlite3"
        try:
            db.init_db()
            checks = [
                ("Create account", db.create_user("mohamed", "test-password"), True),
                ("Reject duplicate username", db.create_user("mohamed", "test-password"), False),
                ("Verify correct password", db.verify_user("mohamed", "test-password"), True),
                ("Reject wrong password", db.verify_user("mohamed", "wrong-password"), False),
            ]
            for label, actual, expected in checks:
                if actual != expected:
                    raise AssertionError(f"{label}: expected {expected}, got {actual}")
                print(f"PASS: {label} ({actual})")
        finally:
            db.DB_PATH = original_path


if __name__ == "__main__":
    main()
