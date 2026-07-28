"""Postgres adapter: idempotent migrations, profiles, append-only audit (AT-001).

Every query takes ``tenant_id`` explicitly — derived by the caller from
the verified JWT (ADR-047). There is no query path without it.
"""

import json
from datetime import datetime
from importlib import resources
from typing import Any

import psycopg
from pydantic import BaseModel, ConfigDict


class Profile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    user_id: str
    phone: str | None
    display_name: str | None
    created_at: datetime


def connect(database_url: str) -> psycopg.Connection[Any]:
    return psycopg.connect(database_url)


def run_migrations(conn: psycopg.Connection[Any]) -> list[str]:
    """Apply unapplied migrations in filename order. Returns those applied."""
    with conn.transaction():
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "filename text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
        )
    applied: list[str] = []
    migration_dir = resources.files("algotrader.backend.adapters") / "migrations"
    for entry in sorted(migration_dir.iterdir(), key=lambda e: e.name):
        if not entry.name.endswith(".sql"):
            continue
        with conn.transaction():
            already = conn.execute("SELECT 1 FROM schema_migrations WHERE filename = %s", (entry.name,)).fetchone()
            if already:
                continue
            conn.execute(entry.read_text(encoding="utf-8"))
            conn.execute("INSERT INTO schema_migrations (filename) VALUES (%s)", (entry.name,))
            applied.append(entry.name)
    return applied


def _row_to_profile(row: tuple[Any, ...]) -> Profile:
    return Profile(user_id=str(row[0]), phone=row[1], display_name=row[2], created_at=row[3])


def get_profile(conn: psycopg.Connection[Any], tenant_id: str) -> Profile | None:
    row = conn.execute(
        "SELECT user_id, phone, display_name, created_at FROM profiles WHERE user_id = %s",
        (tenant_id,),
    ).fetchone()
    return _row_to_profile(row) if row else None


def get_or_create_profile(conn: psycopg.Connection[Any], tenant_id: str, phone: str | None) -> Profile:
    with conn.transaction():
        row = conn.execute(
            "INSERT INTO profiles (user_id, phone) VALUES (%s, %s) "
            "ON CONFLICT (user_id) DO UPDATE SET phone = COALESCE(EXCLUDED.phone, profiles.phone) "
            "RETURNING user_id, phone, display_name, created_at",
            (tenant_id, phone),
        ).fetchone()
    assert row is not None  # RETURNING on upsert always yields a row
    return _row_to_profile(row)


def update_display_name(conn: psycopg.Connection[Any], tenant_id: str, name: str) -> Profile | None:
    with conn.transaction():
        row = conn.execute(
            "UPDATE profiles SET display_name = %s WHERE user_id = %s "
            "RETURNING user_id, phone, display_name, created_at",
            (name, tenant_id),
        ).fetchone()
    return _row_to_profile(row) if row else None


def append_audit(conn: psycopg.Connection[Any], tenant_id: str | None, action: str, detail: dict[str, Any]) -> None:
    with conn.transaction():
        conn.execute(
            "INSERT INTO audit_log (user_id, action, detail) VALUES (%s, %s, %s)",
            (tenant_id, action, json.dumps(detail)),
        )
