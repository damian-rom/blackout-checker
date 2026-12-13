from pathlib import Path
import sqlite3

from .detector import GridStatus


def open_state(path: Path) -> sqlite3.Connection:
    database = sqlite3.connect(path)
    database.executescript("""
        CREATE TABLE IF NOT EXISTS monitor_state (
            singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
            status TEXT NOT NULL CHECK (status IN ('outage', 'restored'))
        );
        CREATE TABLE IF NOT EXISTS pending_alerts (
            id INTEGER PRIMARY KEY,
            message TEXT NOT NULL
        );
    """)
    return database


def load_confirmed_status(database: sqlite3.Connection) -> GridStatus | None:
    row: tuple[GridStatus] | None = database.execute(
        "SELECT status FROM monitor_state WHERE singleton = 1"
    ).fetchone()
    return row[0] if row else None


def save_state(database: sqlite3.Connection, status: GridStatus, message: str | None = None) -> None:
    with database:
        database.execute(
            "INSERT INTO monitor_state VALUES (1, ?) "
            "ON CONFLICT(singleton) DO UPDATE SET status = excluded.status",
            (status,),
        )
        if message is not None:
            database.execute("INSERT INTO pending_alerts (message) VALUES (?)", (message,))


def next_alert(database: sqlite3.Connection) -> tuple[int, str] | None:
    pending: tuple[int, str] | None = database.execute(
        "SELECT id, message FROM pending_alerts ORDER BY id LIMIT 1"
    ).fetchone()
    return pending


def mark_alert_delivered(database: sqlite3.Connection, alert_id: int) -> None:
    with database:
        database.execute("DELETE FROM pending_alerts WHERE id = ?", (alert_id,))
