from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parents[1]

DB_PATH = (
    ROOT
    / "data"
    / "research"
    / "research_v1.db"
)


def connect_db(
    path: Path = DB_PATH,
    *,
    readonly: bool = False,
) -> sqlite3.Connection:

    path = Path(path).resolve()

    if not path.is_file():
        raise FileNotFoundError(path)

    mode = "ro" if readonly else "rw"

    conn = sqlite3.connect(
        f"{path.as_uri()}?mode={mode}",
        uri=True,
        timeout=15,
    )

    conn.row_factory = sqlite3.Row

    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=15000")

    if readonly:
        conn.execute("PRAGMA query_only=ON")

    return conn