from __future__ import annotations

from typing import TYPE_CHECKING

from mimic_me import db

if TYPE_CHECKING:
    from mimic_me.config import Config


def test_schema_and_pending_flow(config: Config) -> None:
    conn = db.connect(config.db_path)
    columns = [row[1] for row in conn.execute("PRAGMA table_info(prompts)")]
    assert columns == ["id", "text", "created_at", "removed_at", "processed_at"]

    ids = [db.add_prompt(conn, f"p{i}") for i in range(4)]
    assert db.count_pending(conn) == 4

    # A soft-deleted prompt is never pending.
    with conn:
        conn.execute("UPDATE prompts SET removed_at = ? WHERE id = ?", (db.now(), ids[1]))
    assert [p.text for p in db.pending(conn, 10)] == ["p0", "p2", "p3"]
    assert [p.text for p in db.pending(conn, 2)] == ["p0", "p2"]

    db.mark_processed(conn, [ids[0], ids[2]])
    assert [p.id for p in db.pending(conn, 10)] == [ids[3]]

    db.reset_processed(conn)
    assert db.count_pending(conn) == 3
    conn.close()


def test_connect_creates_parent_dir(config: Config) -> None:
    path = config.db_path.parent / "nested" / "x.sqlite3"
    db.connect(path).close()
    assert path.exists()
