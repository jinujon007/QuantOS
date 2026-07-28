"""Strategy CRUD routes (AT-004).

The DSL schema is the only validator: every write runs the payload
through ``StrategyDoc`` (fail-closed, ADR-049) before touching storage.
Cross-tenant access is a 404 — no existence oracle (ADR-047).
"""

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, ValidationError

from algotrader.backend.adapters import db
from algotrader.backend.app.deps import Claims, Db
from algotrader.backend.domain.dsl import StrategyDoc

router = APIRouter(prefix="/api/strategies")


class StrategyPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc: dict[str, Any]


def _validated(payload: StrategyPayload) -> StrategyDoc:
    try:
        return StrategyDoc.model_validate(payload.doc)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors(include_url=False)) from exc


def _uuid_or_404(strategy_id: str) -> str:
    try:
        return str(uuid.UUID(strategy_id))
    except ValueError:
        raise HTTPException(status_code=404, detail="strategy not found") from None


def _serialize(row: db.StrategyRow) -> dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name,
        "doc": row.doc,
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(),
    }


@router.get("")
def list_strategies(claims: Claims, conn: Db) -> list[dict[str, Any]]:
    return [_serialize(row) for row in db.list_strategies(conn, claims.tenant_id)]


@router.post("", status_code=201)
def create_strategy(payload: StrategyPayload, claims: Claims, conn: Db) -> dict[str, Any]:
    doc = _validated(payload)
    row = db.insert_strategy(conn, claims.tenant_id, doc.name, doc.model_dump(mode="json"))
    db.append_audit(conn, claims.tenant_id, "strategy.created", {"strategy_id": row.id})
    return _serialize(row)


@router.get("/{strategy_id}")
def get_strategy(strategy_id: str, claims: Claims, conn: Db) -> dict[str, Any]:
    row = db.get_strategy(conn, claims.tenant_id, _uuid_or_404(strategy_id))
    if row is None:
        raise HTTPException(status_code=404, detail="strategy not found")
    return _serialize(row)


@router.put("/{strategy_id}")
def update_strategy(strategy_id: str, payload: StrategyPayload, claims: Claims, conn: Db) -> dict[str, Any]:
    doc = _validated(payload)
    row = db.update_strategy(conn, claims.tenant_id, _uuid_or_404(strategy_id), doc.name, doc.model_dump(mode="json"))
    if row is None:
        raise HTTPException(status_code=404, detail="strategy not found")
    db.append_audit(conn, claims.tenant_id, "strategy.updated", {"strategy_id": row.id})
    return _serialize(row)


@router.delete("/{strategy_id}", status_code=204)
def delete_strategy(strategy_id: str, claims: Claims, conn: Db) -> None:
    if not db.delete_strategy(conn, claims.tenant_id, _uuid_or_404(strategy_id)):
        raise HTTPException(status_code=404, detail="strategy not found")
    db.append_audit(conn, claims.tenant_id, "strategy.deleted", {"strategy_id": strategy_id})
