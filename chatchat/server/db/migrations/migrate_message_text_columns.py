from __future__ import annotations

import argparse
import os
from pathlib import Path

from sqlalchemy import create_engine, inspect, text


TABLE_NAME = "message"
TARGET_COLUMNS = ("query", "response")


def _default_db_uri() -> str:
    env_uri = os.getenv("SQLALCHEMY_DATABASE_URI")
    if env_uri:
        return env_uri
    project_root = Path(__file__).resolve().parents[4]
    sqlite_file = project_root / "data" / "knowledge_base" / "info.db"
    return f"sqlite:///{sqlite_file.as_posix()}"


def _table_exists(conn) -> bool:
    return inspect(conn).has_table(TABLE_NAME)


def _column_types(conn) -> dict:
    columns = inspect(conn).get_columns(TABLE_NAME)
    return {col["name"]: str(col["type"]).upper() for col in columns}


def _is_text_type(type_name: str) -> bool:
    return "TEXT" in type_name or "CLOB" in type_name


def _already_migrated(conn) -> bool:
    type_map = _column_types(conn)
    return all(_is_text_type(type_map.get(name, "")) for name in TARGET_COLUMNS)


def _migrate_sqlite(conn):
    temp_table = f"{TABLE_NAME}__tmp_text_migration"
    conn.execute(text(f"DROP TABLE IF EXISTS {temp_table}"))
    conn.execute(
        text(
            f"""
            CREATE TABLE {temp_table} (
                id VARCHAR(32) NOT NULL PRIMARY KEY,
                conversation_id VARCHAR(32),
                chat_type VARCHAR(50),
                query TEXT,
                response TEXT,
                meta_data JSON,
                feedback_score INTEGER,
                feedback_reason VARCHAR(255),
                create_time DATETIME
            )
            """
        )
    )
    conn.execute(
        text(
            f"""
            INSERT INTO {temp_table} (
                id, conversation_id, chat_type, query, response,
                meta_data, feedback_score, feedback_reason, create_time
            )
            SELECT
                id, conversation_id, chat_type, query, response,
                meta_data, feedback_score, feedback_reason, create_time
            FROM {TABLE_NAME}
            """
        )
    )
    conn.execute(text(f"DROP TABLE {TABLE_NAME}"))
    conn.execute(text(f"ALTER TABLE {temp_table} RENAME TO {TABLE_NAME}"))
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_message_conversation_id "
            "ON message (conversation_id)"
        )
    )


def _migrate_mysql(conn):
    conn.execute(text(f"ALTER TABLE {TABLE_NAME} MODIFY COLUMN query TEXT"))
    conn.execute(text(f"ALTER TABLE {TABLE_NAME} MODIFY COLUMN response TEXT"))


def _migrate_postgresql(conn):
    conn.execute(text(f"ALTER TABLE {TABLE_NAME} ALTER COLUMN query TYPE TEXT"))
    conn.execute(text(f"ALTER TABLE {TABLE_NAME} ALTER COLUMN response TYPE TEXT"))


def _migrate_generic(conn):
    conn.execute(text(f"ALTER TABLE {TABLE_NAME} ALTER COLUMN query TYPE TEXT"))
    conn.execute(text(f"ALTER TABLE {TABLE_NAME} ALTER COLUMN response TYPE TEXT"))


def migrate(db_uri: str):
    engine = create_engine(db_uri)
    with engine.begin() as conn:
        if not _table_exists(conn):
            print(f"[skip] table '{TABLE_NAME}' not found")
            return
        if _already_migrated(conn):
            print("[skip] message.query/message.response are already TEXT")
            return

        dialect = conn.dialect.name.lower()
        print(f"[start] migrating '{TABLE_NAME}' on dialect={dialect}")
        if dialect == "sqlite":
            _migrate_sqlite(conn)
        elif dialect == "mysql":
            _migrate_mysql(conn)
        elif dialect in ("postgresql", "postgres"):
            _migrate_postgresql(conn)
        else:
            _migrate_generic(conn)
        print("[ok] migration finished")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Migrate message.query/response columns to TEXT"
    )
    parser.add_argument(
        "--db-uri",
        default=_default_db_uri(),
        help=(
            "SQLAlchemy database URI. "
            "Default: env SQLALCHEMY_DATABASE_URI or local sqlite info.db"
        ),
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    print(f"[info] using db_uri={args.db_uri}")
    migrate(args.db_uri)
