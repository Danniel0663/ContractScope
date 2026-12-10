"""Read-only API for reported SECOP II contract amounts."""
from contextlib import closing
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Path, Query
from psycopg2 import Error
from pydantic import BaseModel

from .database import connect

app = FastAPI(title="ContractScope", version="1.0.0",
              description="Signed SECOP II contracts in the active snapshot. Amounts are reported COP.")

FILTER = """ WHERE (%s::date IS NULL OR signed_on >= %s)
              AND (%s::date IS NULL OR signed_on < %s)
              AND (%s::text IS NULL OR lower(department) = lower(%s)) """
TOTALS = """count(*) AS contracts, count(contracted_cop) AS contracts_with_amount,
    count(reported_paid_cop) AS contracts_with_reported_payment,
    sum(contracted_cop) AS contracted_cop, sum(reported_paid_cop) AS reported_paid_cop"""
DIMENSIONS = {"department": "department", "modality": "modality", "entity": "entity", "status": "status"}


class Totals(BaseModel):
    contracts: int
    contracts_with_amount: int
    contracts_with_reported_payment: int
    contracted_cop: Decimal | None
    reported_paid_cop: Decimal | None


class Breakdown(Totals):
    label: str


class Month(Totals):
    month: date


class Snapshot(BaseModel):
    start_on: date
    end_before: date
    source_revision: int
    source_rows: int
    loaded_rows: int
    snapshot_sha256: str
    invalid_amount_fields: int
    loaded_at: datetime


class Contract(BaseModel):
    contract_id: str
    signed_on: date
    entity: str
    department: str
    modality: str
    contract_type: str
    status: str
    contracted_cop: Decimal | None
    reported_paid_cop: Decimal | None


def query(statement, parameters=(), *, one=False):
    try:
        with closing(connect(read_only=True)) as conn, conn.cursor() as cursor:
            cursor.execute("SET LOCAL statement_timeout = '8000ms'")
            cursor.execute(statement, parameters)
            return cursor.fetchone() if one else cursor.fetchall()
    except (Error, KeyError) as error:
        raise HTTPException(503, "No hay una instantánea SECOP II disponible.") from error


def filters(
    start: Annotated[date | None, Query(description="Inclusive signature date")] = None,
    end: Annotated[date | None, Query(description="Exclusive signature date")] = None,
    department: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
):
    if start and end and end <= start:
        raise HTTPException(422, "end debe ser posterior a start.")
    if department is not None and not department.strip():
        raise HTTPException(422, "department debe contener texto.")
    value = department.strip() if department else None
    return start, start, end, end, value, value


Filters = Annotated[tuple, Depends(filters)]


@app.get("/health", tags=["Status"])
def health():
    return {"status": "ok"}


@app.get("/v1/snapshot", response_model=Snapshot, tags=["Status"])
def snapshot():
    result = query("SELECT * FROM warehouse.snapshot", one=True)
    if not result:
        raise HTTPException(503, "Todavía no se ha cargado una instantánea.")
    return result


@app.get("/ready", tags=["Status"])
def readiness():
    snapshot()
    return {"status": "ready"}


@app.get("/v1/summary", response_model=Totals, tags=["Analytics"])
def summary(bounds: Filters):
    return query(f"SELECT {TOTALS} FROM warehouse.contract {FILTER}", bounds, one=True)


@app.get("/v1/monthly", response_model=list[Month], tags=["Analytics"])
def monthly(bounds: Filters):
    return query(
        f"SELECT date_trunc('month',signed_on)::date AS month, {TOTALS} "
        f"FROM warehouse.contract {FILTER} GROUP BY 1 ORDER BY 1", bounds,
    )


@app.get("/v1/breakdown/{dimension}", response_model=list[Breakdown], tags=["Analytics"])
def breakdown(
    dimension: Literal["department", "modality", "entity", "status"],
    bounds: Filters,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
):
    field = DIMENSIONS[dimension]
    return query(
        f"SELECT {field} AS label, {TOTALS} FROM warehouse.contract {FILTER} "
        "GROUP BY 1 ORDER BY contracted_cop DESC NULLS LAST, label LIMIT %s", (*bounds, limit),
    )


@app.get("/v1/contracts/{contract_id}", response_model=Contract, tags=["Contracts"])
def contract(contract_id: Annotated[str, Path(pattern=r"^[A-Za-z0-9_.-]{1,100}$")]):
    result = query("SELECT * FROM warehouse.contract WHERE contract_id = %s", (contract_id,), one=True)
    if not result:
        raise HTTPException(404, "El contrato no está en la instantánea.")
    return result
