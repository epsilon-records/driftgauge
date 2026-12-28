"""Container start-up: wait for the database, migrate, then serve.

Two separate containers use this. `migrate` holds the schema owner's credentials and
exits when the schema is current. `serve` holds only the low-privilege API role.

The demo has no built-in passwords or keys. `secrets` creates random ones on first start
and keeps them in a volume; production passes its own from a secret manager instead.
"""

import os
import secrets
import subprocess
import sys
import time
from pathlib import Path

from sqlalchemy import URL, create_engine, text

from .crypto import generate_master_key


def _psycopg(url: str) -> str:
    return url.replace("postgresql://", "postgresql+psycopg://", 1)


def wait_for(url: str, probe: str, seconds: int = 120) -> None:
    deadline, last = time.monotonic() + seconds, None
    while time.monotonic() < deadline:
        try:
            engine = create_engine(_psycopg(url), hide_parameters=True)
            with engine.connect() as conn:
                conn.execute(text(probe))
            engine.dispose()
            return
        except Exception as exc:  # noqa: BLE001 - retry on anything until the deadline
            last = type(exc).__name__
            time.sleep(2)
    sys.exit(f"database not ready after {seconds}s ({last})")


def master_key_from_file() -> None:
    """Use a key file when no key is given in the environment.

    The demo creates the key on first start and keeps it in a volume, so no key is ever
    committed to the repository. Production supplies the key from a secret manager.
    """
    path = os.environ.get("DRIFTGAUGE_MASTER_KEY_FILE")
    if os.environ.get("DRIFTGAUGE_MASTER_KEY") or not path:
        return
    file = Path(path)
    if not file.exists():
        if os.environ.get("DRIFTGAUGE_CREATE_MASTER_KEY") != "true":
            sys.exit("master key file is missing")
        file.parent.mkdir(parents=True, exist_ok=True)
        file.touch(mode=0o600)
        file.write_text(generate_master_key())
    os.environ["DRIFTGAUGE_MASTER_KEY"] = file.read_text().strip()


GENERATED = ("owner_db", "app_db")


def _secret_dir() -> Path | None:
    path = os.environ.get("DRIFTGAUGE_SECRETS_DIR")
    return Path(path) if path else None


def create_secrets() -> None:
    """Demo only: make random database credentials and the encryption key, once."""
    folder = _secret_dir()
    if folder is None:
        sys.exit("DRIFTGAUGE_SECRETS_DIR is not set")
    folder.mkdir(parents=True, exist_ok=True)
    for name in GENERATED:
        file = folder / name
        if not file.exists():
            file.touch(mode=0o600)
            file.write_text(secrets.token_urlsafe(32))
    key = folder / "master.key"
    if not key.exists():
        key.touch(mode=0o600)
        key.write_text(generate_master_key())


def settings_from_secret_files(role: str) -> None:
    """Build the database address from the generated files when none is given directly."""
    folder = _secret_dir()
    if folder is None:
        return
    deadline = time.monotonic() + 120
    wanted = [folder / name for name in (*GENERATED, "master.key")]
    while not all(f.exists() and f.stat().st_size for f in wanted):
        if time.monotonic() > deadline:
            sys.exit("generated secrets are missing")
        time.sleep(1)

    def address(user: str, name: str) -> str:
        return URL.create(
            "postgresql", username=user, password=(folder / name).read_text().strip(),
            host=os.environ.get("DRIFTGAUGE_DB_HOST", "db"), port=5432,
            database=os.environ.get("DRIFTGAUGE_DB_NAME", "driftgauge"),
        ).render_as_string(hide_password=False)

    os.environ.setdefault("DRIFTGAUGE_MASTER_KEY_FILE", str(folder / "master.key"))
    if role == "migrate":
        os.environ.setdefault("DRIFTGAUGE_MIGRATION_DATABASE_URL",
                              address("driftgauge_owner", "owner_db"))
        os.environ.setdefault("DRIFTGAUGE_APP_DB_PASSWORD", (folder / "app_db").read_text().strip())
    os.environ.setdefault("DRIFTGAUGE_DATABASE_URL", address("driftgauge_app", "app_db"))


def main() -> None:
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "secrets":
        create_secrets()
    elif command == "migrate":
        settings_from_secret_files("migrate")
        master_key_from_file()
        wait_for(os.environ["DRIFTGAUGE_MIGRATION_DATABASE_URL"], "SELECT 1")
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    elif command == "serve":
        settings_from_secret_files("serve")
        deadline = time.monotonic() + 120
        while (os.environ.get("DRIFTGAUGE_MASTER_KEY_FILE")
               and not os.environ.get("DRIFTGAUGE_MASTER_KEY")
               and not Path(os.environ["DRIFTGAUGE_MASTER_KEY_FILE"]).exists()
               and time.monotonic() < deadline):
            time.sleep(1)
        master_key_from_file()
        # The schema exists once the API role can read a table the migration granted.
        wait_for(os.environ["DRIFTGAUGE_DATABASE_URL"], "SELECT 1 FROM users LIMIT 1")
        os.execvp(sys.executable, [  # noqa: S606 - fixed argument list
            sys.executable, "-m", "uvicorn", "driftgauge.main:app", "--host", "0.0.0.0",  # noqa: S104
            "--port", "8000", "--no-access-log", "--proxy-headers",
        ])
    else:
        sys.exit("usage: python -m driftgauge.bootstrap secrets|migrate|serve")


if __name__ == "__main__":
    main()
